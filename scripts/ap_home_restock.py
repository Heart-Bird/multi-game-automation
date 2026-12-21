"""Read and edit the installed OK-AP terminal's replenishment rules."""

import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

from src.data.home_orders import BACKPACK_ITEMS, FOOD_PRIORITIES, TERMINAL_RECIPES, stock_count  # noqa: E402
from src.home.terminal import MAX_QUANTITY, Rule, terminal_store  # noqa: E402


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


def snapshot(state):
    rules = {key: asdict(rule) for key, rule in state.rules.items()}
    revision_data = json.dumps([state.account, rules], sort_keys=True, ensure_ascii=False)
    return {
        "revision": hashlib.sha256(revision_data.encode("utf-8")).hexdigest(),
        "rules": [
            {"item_id": key, "name": item_name(key),
             "stock": stock_count(state.stock, key) if state.updated and not state.stale else None,
             **rule}
            for key, rule in rules.items()
        ],
    }


def run_action(payload, store=terminal_store):
    action = payload["action"]
    if action == "read":
        return {
            **snapshot(store.read()),
            "items": [
                {"id": key, "name": item_name(key)}
                for key in sorted(TERMINAL_RECIPES, key=item_name)
            ],
            "max_quantity": MAX_QUANTITY,
        }

    item_id = payload["item_id"]
    if action == "save":
        if item_id not in TERMINAL_RECIPES:
            raise ValueError("请选择可制作的物品。")
        values = payload["rule"]
        for key in ("threshold", "quantity"):
            number = values.get(key)
            if type(number) is not int or not 1 <= number <= MAX_QUANTITY:
                raise ValueError(f"库存阈值和下单数量须为 1 至 {MAX_QUANTITY} 的整数。")
        rule = Rule(**values)
    elif action != "delete":
        raise ValueError("无效的补货规则操作。")

    with store.edit() as state:
        if snapshot(state)["revision"] != payload.get("revision"):
            raise StaleRules("补货规则或终端账号已变更，请重新读取后再编辑。")
        if action == "save":
            state.rules[item_id] = rule
        elif item_id in state.rules:
            del state.rules[item_id]
        else:
            raise StaleRules("该补货规则已删除，请重新读取。")
        result = snapshot(state)
    return result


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
