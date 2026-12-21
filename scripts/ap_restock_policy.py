"""Platform replenishment options and their adapter to the OK-AP ledger."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile


POLICIES_PATH = Path(__file__).resolve().parents[1] / ".tools" / "platform" / "ap-restock-rules.json"


@dataclass(frozen=True)
class RestockPolicy:
    trigger: str
    quantity_mode: str
    threshold: int | None
    quantity: int | None
    enabled: bool
    kiln: bool

    @classmethod
    def from_values(cls, values):
        from src.home.terminal import MAX_QUANTITY

        trigger = values.get("trigger", "below")
        quantity_mode = values.get("quantity_mode", "fixed")
        if trigger not in ("below", "always") or quantity_mode not in ("fixed", "materials"):
            raise ValueError("请选择有效的补货触发条件和下单方式。")

        def required_quantity(key, label):
            value = values.get(key)
            if type(value) is not int or not 1 <= value <= MAX_QUANTITY:
                raise ValueError(f"{label}须为 1 至 {MAX_QUANTITY} 的整数。")
            return value

        return cls(
            trigger,
            quantity_mode,
            required_quantity("threshold", "库存阈值") if trigger == "below" else None,
            required_quantity("quantity", "下单数量") if quantity_mode == "fixed" else None,
            values.get("enabled", True),
            values.get("kiln", False),
        )


def read_policies(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def rules_for_account(policies, account):
    return {
        int(key): RestockPolicy.from_values(rule)
        for key, rule in policies.get(account, {}).items()
    }


def write_policy(path, policies, account, item_id, rule):
    rows = policies.setdefault(account, {})
    if rule is None:
        del rows[str(item_id)]
        if not rows:
            del policies[account]
    else:
        rows[str(item_id)] = asdict(rule)

    path.parent.mkdir(parents=True, exist_ok=True)
    file = NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False)
    temporary = Path(file.name)
    try:
        with file:
            json.dump(policies, file, ensure_ascii=False)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def replenish_with_policies(state, issued, policies, native_replenish):
    if not policies:
        return native_replenish(state, issued)

    # Retain the native reservation order before scheduling platform rules.
    native_rules = state.rules
    state.rules = {key: rule for key, rule in native_rules.items() if key not in policies}
    try:
        native_replenish(state, issued)
    finally:
        state.rules = native_rules

    if not state.updated or state.stale or state.uncertain:
        return
    from src.data.home_orders import TERMINAL_RECIPES, stock_count

    busy = {r.item for r in state.pending} | state.running.keys()
    for item_id, rule in policies.items():
        if (
            not rule.enabled
            or item_id not in TERMINAL_RECIPES
            or item_id in issued
            or item_id in busy
            or (rule.trigger == "below" and stock_count(state.stock, item_id) >= rule.threshold)
        ):
            continue
        quantity = (
            state.max_craftable(item_id, kiln=rule.kiln)
            if rule.quantity_mode == "materials"
            else rule.quantity
        )
        issued.add(item_id)
        if quantity:
            state.request(item_id, quantity, "rule", kiln=rule.kiln)


def install_for_platform():
    if not POLICIES_PATH.is_file():
        return
    from src.home.terminal import TerminalState

    native_replenish = TerminalState.replenish

    def replenish(state, issued):
        policies = rules_for_account(read_policies(POLICIES_PATH), state.account)
        return replenish_with_policies(state, issued, policies, native_replenish)

    TerminalState.replenish = replenish
