"""Read and edit OK-AP native rules and platform replenishment options."""

import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

from src.data.home_orders import BACKPACK_ITEMS, FOOD_PRIORITIES, TERMINAL_RECIPES, stock_count  # noqa: E402
from src.home.terminal import MAX_QUANTITY, Rule, terminal_store  # noqa: E402

from ap_restock_policy import (  # noqa: E402
    POLICIES_PATH,
    RestockPolicy,
    read_policies,
    rules_for_account,
    write_policy,
)


class StaleRules(ValueError):
    pass


def item_name(item_id):
    if item_id in FOOD_PRIORITIES:
        quality = "优先高品质食材" if FOOD_PRIORITIES[item_id] == "high" else "优先低品质食材"
        return f"{TERMINAL_RECIPES[item_id].name} · {quality}（不限星级）"
    item = BACKPACK_ITEMS.get(item_id)
    if item is None:
        return f"物品 {item_id}"
    return f"{item.name} · {item.grade} 星" if item.grade else item.name


def revision(state, policies):
    native = [(key, asdict(rule)) for key, rule in state.rules.items()]
    platform = [(key, asdict(rule)) for key, rule in policies.items()]
    data = json.dumps([state.account, native, platform], ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def snapshot(state, policies):
    rules = {
        key: {**asdict(rule), "trigger": "below", "quantity_mode": "fixed", "has_native_fallback": False}
        for key, rule in state.rules.items()
        if key not in policies
    }
    rules.update({
        key: {**asdict(rule), "has_native_fallback": key in state.rules}
        for key, rule in policies.items()
    })
    return {
        "revision": revision(state, policies),
        "rules": [
            {"item_id": key, "name": item_name(key),
             "stock": stock_count(state.stock, key) if state.updated and not state.stale else None,
             **rule}
            for key, rule in rules.items()
        ],
    }


def assert_revision(state, policies, expected):
    if revision(state, policies) != expected:
        raise StaleRules("补货规则或终端账号已变更，请重新读取后再编辑。")


def run_action(payload, store=terminal_store, policy_path=POLICIES_PATH):
    action = payload["action"]
    state = store.read()
    policy_data = read_policies(policy_path)
    policies = rules_for_account(policy_data, state.account)
    if action == "read":
        return {
            **snapshot(state, policies),
            "items": [
                {"id": key, "name": item_name(key)}
                for key in sorted(TERMINAL_RECIPES, key=item_name)
            ],
            "max_quantity": MAX_QUANTITY,
        }

    item_id = payload["item_id"]
    expected = payload.get("revision")
    rule = None
    if action == "save":
        if item_id not in TERMINAL_RECIPES:
            raise ValueError("请选择可制作的物品。")
        rule = RestockPolicy.from_values(payload["rule"])
    elif action != "delete":
        raise ValueError("无效的补货规则操作。")

    if item_id in policies or (rule and (rule.trigger == "always" or rule.quantity_mode == "materials")):
        # Share OK-AP's writer lock for account changes and concurrent native edits.
        # Platform settings never require a write to the native ledger.
        with store._write_lock():
            state = store.read()
            policy_data = read_policies(policy_path)
            policies = rules_for_account(policy_data, state.account)
            assert_revision(state, policies, expected)
            write_policy(policy_path, policy_data, state.account, item_id, rule)
            return snapshot(state, rules_for_account(policy_data, state.account))

    with store.edit() as state:
        policies = rules_for_account(read_policies(policy_path), state.account)
        assert_revision(state, policies, expected)
        if rule:
            state.rules[item_id] = Rule(rule.threshold, rule.quantity, rule.enabled, rule.kiln)
        elif item_id in state.rules:
            del state.rules[item_id]
        else:
            raise StaleRules("该补货规则已删除，请重新读取。")
        return snapshot(state, policies)


def main():
    try:
        result = {"data": run_action(json.load(sys.stdin))}
    except StaleRules as exc:
        result = {"status": 409, "error": str(exc)}
    except BlockingIOError:
        result = {"status": 409, "error": "家园终端正在写入，请稍后重试。"}
    except ValueError as exc:
        result = {"status": 400, "error": str(exc)}
    except OSError:
        result = {"status": 503, "error": "无法读写 OK-AP 家园终端。"}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
