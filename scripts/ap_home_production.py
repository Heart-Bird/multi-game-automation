"""Refill available home workshops between confirmed OK-AP backpack scans."""

import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import replace

from src.data.home_buildings import HomeBuilding
from src.data.home_orders import output_ids
from src.home.planner import PARTICLES, Batch
from src.home.production import QUEUE_CAPACITY
from src.home.reading import HomeReadError
from src.home.scheduler import TerminalRunner, Visit


def _spendable_stock(state):
    """Only spend the pre-existing part of a stack with an open production request."""
    available = state.stock - state.delivery
    owners = {}
    for request in state.pending:
        for item in output_ids(request.item):
            owners.setdefault(item, []).append(request)
    for item, requests in owners.items():
        request = requests[0]
        if len(requests) != 1 or request.baseline is None or request.source != "rule":
            available[item] = 0
        else:
            available[item] = min(available[item], request.baseline, state.request_base.get(item, 0))
    return available


def _ready_jobs(state, plan, busy, available):
    locked = {key for item in busy for key in output_ids(item)}
    pending = []
    for job in plan.jobs:
        if locked.intersection(output_ids(job.item)) or any(key == PARTICLES for key, _ in job.inputs):
            continue
        if len(job.recipe.products) > 1:
            # A quality preference can select a different stack at the workshop.
            options = {o.item.item_id for slot in job.recipe.ingredients for o in slot.options}
            if options.intersection(state.request_base) or options.intersection(locked):
                continue
        if job.available(available):
            pending.append(job)
    return pending


def _top_ups(state, plan, locked, occupied):
    """A full scan forgets slot quantities. Reserve the maximum possible in every occupied slot."""
    for job in plan.jobs:
        limit = job.recipe.batch_limit
        if job.item not in locked or not limit or len(job.recipe.products) != 1:
            continue
        requests = [r for r in state.pending if r.item == job.item]
        if len(requests) != 1 or requests[0].source != "rule":
            continue
        if any(key == PARTICLES for key, _ in job.inputs):
            continue
        reserved = limit * sum(occupied[b] for b in state.running_buildings[job.item])
        shortage = min(requests[0].remaining, job.quantity) - reserved
        if shortage > 0:
            yield replace(job, quantity=shortage)


class _ConfirmedStarts:
    """Account for known input costs in the same transaction as a confirmed slot."""

    def __init__(self, store, snapshot, jobs):
        self.store = store
        self.expected = snapshot
        self.inputs = {job.item: job.inputs for job in jobs}

    @contextmanager
    def edit(self, *, account=None):
        with self.store.edit(account=self.expected.account) as current:
            if current != self.expected:
                raise HomeReadError("排产期间家园账目已变化，请重新核对。")
            previous = len(current.slots)
            yield current
            for slot in current.slots[previous:]:
                for key, cost in self.inputs[slot.item]:
                    for request in current.pending:
                        if request.item == key:
                            spent = cost * slot.quantity
                            # The next backpack scan sees net growth. Move the starting
                            # point by the confirmed spend, never by an attempted click.
                            request.baseline -= spent
                            current.request_base[key] -= spent
            self.expected = current


def _dispatch_ready(runner, state, jobs, top_ups, available, visible):
    # Reuse the native dispatcher, including the pre-click uncertainty mark,
    # actual batch size, per-slot confirmation, material selection and limits.
    store = runner.store
    runner.store = _ConfirmedStarts(store, state, jobs + top_ups)
    try:
        # Reserve workshop slots for an accepted order before filling the rest
        # with long replenishment jobs. Both passes spend the same stock budget.
        orders = [job for job in jobs if job.item in state.delivery]
        restock = [job for job in jobs if job.item not in state.delivery]
        if orders:
            runner._dispatch(orders, available, visible)
        if restock:
            runner._dispatch(restock, available, visible)
        if top_ups:
            runner._dispatch(top_ups, available, visible)
    finally:
        runner.store = store


class ParallelTerminalRunner(TerminalRunner):
    """Use the normal production loop, with extra work allowed after each full scan."""

    _refill = False

    def _can_replan(self, state):
        if not self._refill or state.stale or state.uncertain or state.slots:
            return super()._can_replan(state)
        if not all(state.running_buildings.get(item) for item in state.running):
            return super()._can_replan(state)

        plan = state.schedule()
        available = _spendable_stock(state)
        previous = [Batch(item, count, ()) for item, count in state.running.items()]
        candidates = _ready_jobs(state, plan, set(), available)
        visible = self._index(previous + candidates, exhaustive=True)
        try:
            required = state.running_buildings
            if any(visible[b] < n for item in state.running for b, n in required[item].items()):
                return False

            # Check each previously used building once, even if several recipes use it.
            buildings = {HomeBuilding(b) for item in state.running for b in required[item]}
            occupied = Counter()
            for building in buildings:
                locations = self.locations[building]
                if not locations:
                    return False
                free = []
                for location in locations:
                    worker = self._open(building, location=location)
                    _, slots = worker.panel.read_queue("parallel production queue")
                    occupied[building] += QUEUE_CAPACITY - slots
                    if slots:
                        free.append(location)
                locations[:] = free

            busy = {b for b, count in occupied.items() if count}
            if not busy:
                return True
            locked = {item for item in state.running if busy.intersection(required[item])}
            # Materials for in-flight products have already been spent, whereas the
            # backpack still lacks the outputs. Only plan inputs for unlocked requests.
            waiting = [request for request in state.pending if request.item not in locked]
            unlocked_plan = replace(state, requests=waiting).schedule()
            jobs = _ready_jobs(state, unlocked_plan, locked, available)
            jobs = [j for j in jobs if any(self.locations.get(b) for b in j.recipe.buildings)]
            top_ups = [job for job in _top_ups(state, plan, locked, occupied)
                       if any(self.locations.get(b) for b in job.recipe.buildings)]
            if jobs or top_ups:
                self._close()
                _dispatch_ready(self, state, jobs, top_ups, available, visible)
            return False
        finally:
            self._finish_visit()

    def _finish_wave(self, state, *, started=False, threshold=float("inf"), should_yield=None):
        # The native queue already has its own wake-up and retry policy.
        if should_yield is not None or threshold != float("inf") or state.equip_requests:
            return super()._finish_wave(
                state, started=started, threshold=threshold, should_yield=should_yield
            )

        # Request one native visit at a time so a newly confirmed batch is read
        # back from disk before the next scan. Its new demand resets the stall count.
        best = None
        stalls = 0
        self._refill = True
        try:
            for _ in self.task.loop(86400, yield_frame=False, raise_if_time_out=False):
                visit = super()._finish_wave(state, started=started, should_yield=lambda: False)
                if visit.progressed or not visit.remaining:
                    return visit
                state = self.store.read()
                started = False
                if state.slots:
                    best, stalls = None, 0
                elif best is None or visit.remaining < best:
                    best, stalls = visit.remaining, 0
                else:
                    stalls += 1
                    if stalls >= 6:
                        break
                self.task.sleep(max(0, visit.check_at - time.time()))
        finally:
            self._refill = False
        self.task.log_info("生产连续六次未见进展，保留已开工批次供下次核对。")
        return Visit(remaining=state.running.total())


def install_parallel_production():
    from src.tasks.onetime import home_inventory_task, home_order_task

    home_inventory_task.TerminalRunner = ParallelTerminalRunner
    home_order_task.TerminalRunner = ParallelTerminalRunner
