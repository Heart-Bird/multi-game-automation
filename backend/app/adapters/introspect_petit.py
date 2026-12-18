"""Reflect MaaPetit interface.json (v2) tasks, i18n labels, options, and compile pipeline overrides."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

CATALOG_SCHEMA = 1

HIDDEN_GROUPS = {"developer", "developer_zhaoxi", "developer_xinghai"}
ROUTE_TEST_ENTRY = "MaaPetit_RouteTest"

GROUP_TO_CATEGORY = {
    "game_control": "lifecycle",
    "routine": "daily",
    "daily": "daily",
    "periodic": "onetime",
    "experimental": "custom",
}

GROUP_TITLES = {
    "routine": "日常收菜",
    "daily": "日常任务",
    "periodic": "玩法与挂机",
    "game_control": "游戏启停",
    "experimental": "扩展功能",
}


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_petit_interface(base_dir: Path) -> dict[str, Any]:
    iface_path = base_dir / "interface.json"
    if not iface_path.is_file():
        return {"version": "not-installed", "tasks": [], "options": {}, "pretasks": [], "controller": []}

    data = _read_json(iface_path)
    translations: dict[str, str] = {}
    languages = data.get("languages") or {}
    for lang_key in ("zh_cn", "en_us"):
        rel = languages.get(lang_key)
        if rel and (base_dir / rel).is_file():
            try:
                translations = _read_json(base_dir / rel)
                break
            except Exception:
                continue

    def resolve_str(value: Any) -> Any:
        if isinstance(value, str) and value.startswith("$"):
            return translations.get(value[1:], value[1:])
        return value

    def resolve_tree(obj: Any) -> Any:
        if isinstance(obj, list):
            return [resolve_tree(item) for item in obj]
        if isinstance(obj, dict):
            return {
                k: (
                    resolve_str(v)
                    if k in ("label", "description", "pattern_msg", "min_filled_msg")
                    else resolve_tree(v)
                )
                for k, v in obj.items()
            }
        return obj

    tasks: list[dict[str, Any]] = list(data.get("task") or [])
    options: dict[str, Any] = dict(data.get("option") or {})
    pretasks: list[dict[str, Any]] = list(data.get("pretask") or [])

    for rel in data.get("import") or []:
        part_path = base_dir / rel
        if not part_path.is_file():
            continue
        try:
            part = _read_json(part_path)
        except Exception:
            continue
        tasks.extend(part.get("task") or [])
        options.update(part.get("option") or {})
        pretasks.extend(part.get("pretask") or [])

    return {
        "version": str(data.get("version") or "unknown"),
        "controller": data.get("controller") or [],
        "tasks": resolve_tree(tasks),
        "options": resolve_tree(options),
        "pretasks": resolve_tree(pretasks),
    }


def _is_visible_task(task: dict[str, Any]) -> bool:
    if task.get("developer_only") is True or task.get("entry") == ROUTE_TEST_ENTRY:
        return False
    groups = set(task.get("group") or [])
    return not HIDDEN_GROUPS.intersection(groups)


def _coerce_input_default(inp: dict[str, Any]) -> Any:
    raw = inp.get("default", "")
    ptype = str(inp.get("pipeline_type") or "").lower()
    if ptype == "int":
        try:
            return int(str(raw).strip())
        except Exception:
            return 0
    if ptype == "float":
        try:
            return float(str(raw).strip())
        except Exception:
            return 0.0
    if ptype == "bool":
        return str(raw).strip().lower() in ("true", "1", "yes")
    return "" if raw is None else str(raw)


def _case_label(case: dict[str, Any]) -> str:
    return str(case.get("label") or case.get("name") or "")


def _is_truthy_switch_case(case: dict[str, Any]) -> bool:
    name = str(case.get("name") or "").strip().lower()
    return name in ("yes", "true", "on", "1", "enable", "enabled")


def _build_task_schema(
    task: dict[str, Any],
    all_options: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, str], dict[str, str]]:
    default_config: dict[str, Any] = {}
    config_type: dict[str, Any] = {}
    config_description: dict[str, str] = {}
    config_labels: dict[str, str] = {}
    visited: set[str] = set()

    def register_option(opt_name: str) -> list[str]:
        if opt_name in visited:
            return []
        opt = all_options.get(opt_name)
        if not isinstance(opt, dict):
            return []
        visited.add(opt_name)

        otype = str(opt.get("type") or "select").lower()
        label = str(opt.get("label") or opt_name)
        desc = str(opt.get("description") or "")
        created_keys: list[str] = []

        if otype == "switch":
            cases = opt.get("cases") or []
            default_case = str(opt.get("default_case") or "")
            yes_case = next((c for c in cases if _is_truthy_switch_case(c)), cases[0] if cases else None)
            no_case = next((c for c in cases if c is not yes_case), None)
            default_bool = bool(yes_case and default_case == str(yes_case.get("name")))
            default_config[opt_name] = default_bool
            config_labels[opt_name] = label
            if desc:
                config_description[opt_name] = desc
            created_keys.append(opt_name)

            sub_map: dict[str, list[str]] = {}
            for is_yes, c in ((True, yes_case), (False, no_case)):
                if not c:
                    continue
                child_keys: list[str] = []
                for child_opt in c.get("option") or []:
                    child_keys.extend(register_option(child_opt))
                if child_keys:
                    sub_map["true" if is_yes else "false"] = child_keys
            if sub_map:
                config_type[opt_name] = {"sub_configs": sub_map}

        elif otype == "select":
            cases = opt.get("cases") or []
            opt_labels = [_case_label(c) for c in cases]
            default_name = str(opt.get("default_case") or "")
            default_label = next(
                (_case_label(c) for c in cases if str(c.get("name")) == default_name),
                opt_labels[0] if opt_labels else "",
            )
            default_config[opt_name] = default_label
            config_labels[opt_name] = label
            if desc:
                config_description[opt_name] = desc
            ct: dict[str, Any] = {"type": "drop_down", "options": opt_labels}
            created_keys.append(opt_name)

            sub_map = {}
            for c in cases:
                c_label = _case_label(c)
                child_keys = []
                for child_opt in c.get("option") or []:
                    child_keys.extend(register_option(child_opt))
                if child_keys:
                    sub_map[c_label] = child_keys
            if sub_map:
                ct["sub_configs"] = sub_map
            config_type[opt_name] = ct

        elif otype == "checkbox":
            cases = opt.get("cases") or []
            opt_labels = [_case_label(c) for c in cases]
            default_names = set(str(x) for x in (opt.get("default_case") or []))
            default_labels = [_case_label(c) for c in cases if str(c.get("name")) in default_names]
            default_config[opt_name] = default_labels
            config_labels[opt_name] = label
            if desc:
                config_description[opt_name] = desc
            config_type[opt_name] = {"type": "multi_selection", "options": opt_labels}
            created_keys.append(opt_name)
            for c in cases:
                for child_opt in c.get("option") or []:
                    register_option(child_opt)

        elif otype == "input":
            inputs = opt.get("inputs") or []
            if len(inputs) == 1:
                inp = inputs[0]
                default_config[opt_name] = _coerce_input_default(inp)
                config_labels[opt_name] = label
                inp_desc = str(inp.get("description") or desc)
                if inp_desc:
                    config_description[opt_name] = inp_desc
                created_keys.append(opt_name)
            else:
                for inp in inputs:
                    iname = str(inp.get("name") or "value")
                    fkey = f"{opt_name}.{iname}"
                    default_config[fkey] = _coerce_input_default(inp)
                    ilabel = str(inp.get("label") or iname)
                    config_labels[fkey] = f"{label} · {ilabel}" if ilabel != label else label
                    inp_desc = str(inp.get("description") or desc)
                    if inp_desc:
                        config_description[fkey] = inp_desc
                    created_keys.append(fkey)

        return created_keys

    for opt_name in task.get("option") or []:
        register_option(opt_name)

    return default_config, config_type, config_description, config_labels


def introspect_petit(base_dir: Path, node_configs_dir: Path) -> dict[str, Any]:
    iface = load_petit_interface(base_dir)
    if iface["version"] == "not-installed":
        return {"schema": CATALOG_SCHEMA, "version": "not-installed", "tasks": [], "errors": []}

    all_options = iface["options"]
    tasks_out: list[dict[str, Any]] = []

    for task in iface["tasks"]:
        tname = str(task.get("name") or "").strip()
        if not tname or tname == "close_game":
            # close_game is represented cleanly by the petit.close lifecycle node
            continue
        visible = _is_visible_task(task)
        groups = task.get("group") or []
        first_group = str(groups[0]) if groups else ""
        category = "debug" if not visible else GROUP_TO_CATEGORY.get(first_group, "onetime")
        default_cfg, cfg_type, cfg_desc, cfg_labels = _build_task_schema(task, all_options)

        tasks_out.append(
            {
                "class_name": tname,
                "module": str(task.get("entry") or ""),
                "title": str(task.get("label") or tname),
                "description": str(task.get("description") or ""),
                "group_name": GROUP_TITLES.get(first_group, "星布谷地"),
                "category": category,
                "config_file": str(node_configs_dir / f"{tname}.json") if default_cfg else None,
                "default_config": default_cfg,
                "config_type": cfg_type,
                "config_description": cfg_desc,
                "config_labels": cfg_labels,
            }
        )

    return {
        "schema": CATALOG_SCHEMA,
        "version": iface["version"],
        "tasks": tasks_out,
        "errors": [],
    }


def _substitute_placeholders(obj: Any, values: dict[str, Any], input_types: dict[str, str]) -> Any:
    if isinstance(obj, list):
        return [_substitute_placeholders(x, values, input_types) for x in obj]
    if isinstance(obj, dict):
        return {k: _substitute_placeholders(v, values, input_types) for k, v in obj.items()}
    if isinstance(obj, str):
        m = re.fullmatch(r"\{([^{}]+)\}", obj)
        if m:
            var = m.group(1)
            if var in values:
                val = values[var]
                ptype = input_types.get(var, "")
                if ptype == "int":
                    try:
                        return int(str(val).strip())
                    except Exception:
                        return val
                if ptype == "float":
                    try:
                        return float(str(val).strip())
                    except Exception:
                        return val
                if ptype == "bool":
                    if isinstance(val, bool):
                        return val
                    return str(val).strip().lower() in ("true", "1", "yes")
                return val
        def repl(match: re.Match[str]) -> str:
            var = match.group(1)
            return str(values[var]) if var in values else match.group(0)
        return re.sub(r"\{([^{}]+)\}", repl, obj)
    return obj


def compile_petit_pipeline_override(
    iface: dict[str, Any],
    task_name: str,
    effective_values: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Compile a MaaPetit task + effective option values into (entry, pipeline_override)."""
    task = next((t for t in iface.get("tasks", []) if t.get("name") == task_name), None)
    if not task:
        raise ValueError(f"MaaPetit 中未找到任务：{task_name}")

    entry = str(task.get("entry") or "")
    override: dict[str, Any] = copy.deepcopy(task.get("pipeline_override") or {})
    all_options = iface.get("options") or {}
    applied: set[str] = set()

    def apply_option(opt_name: str) -> None:
        nonlocal override
        if opt_name in applied:
            return
        opt = all_options.get(opt_name)
        if not isinstance(opt, dict):
            return
        applied.add(opt_name)

        otype = str(opt.get("type") or "select").lower()
        cases = opt.get("cases") or []

        if otype == "switch":
            yes_case = next((c for c in cases if _is_truthy_switch_case(c)), cases[0] if cases else None)
            no_case = next((c for c in cases if c is not yes_case), None)
            raw_val = effective_values.get(opt_name)
            if isinstance(raw_val, bool):
                chosen = yes_case if raw_val else no_case
            elif isinstance(raw_val, str):
                chosen = next(
                    (c for c in cases if raw_val in (str(c.get("name")), _case_label(c))),
                    yes_case if raw_val.lower() in ("true", "yes", "1") else no_case,
                )
            else:
                default_name = str(opt.get("default_case") or "")
                chosen = next((c for c in cases if str(c.get("name")) == default_name), yes_case)
            if chosen:
                if chosen.get("pipeline_override"):
                    override = _deep_merge(override, chosen["pipeline_override"])
                for child_opt in chosen.get("option") or []:
                    apply_option(child_opt)

        elif otype == "select":
            raw_val = effective_values.get(opt_name)
            chosen = None
            if raw_val is not None:
                sval = str(raw_val)
                chosen = next((c for c in cases if sval in (str(c.get("name")), _case_label(c))), None)
            if chosen is None:
                default_name = str(opt.get("default_case") or "")
                chosen = next((c for c in cases if str(c.get("name")) == default_name), cases[0] if cases else None)
            if chosen:
                if chosen.get("pipeline_override"):
                    override = _deep_merge(override, chosen["pipeline_override"])
                for child_opt in chosen.get("option") or []:
                    apply_option(child_opt)

        elif otype == "checkbox":
            raw_val = effective_values.get(opt_name)
            if isinstance(raw_val, list):
                wanted = {str(x) for x in raw_val}
            else:
                wanted = {str(x) for x in (opt.get("default_case") or [])}
            for c in cases:
                if str(c.get("name")) in wanted or _case_label(c) in wanted:
                    if c.get("pipeline_override"):
                        override = _deep_merge(override, c["pipeline_override"])
                    for child_opt in c.get("option") or []:
                        apply_option(child_opt)

        elif otype == "input":
            inputs = opt.get("inputs") or []
            var_vals: dict[str, Any] = {}
            var_types: dict[str, str] = {}
            for inp in inputs:
                iname = str(inp.get("name") or "value")
                var_types[iname] = str(inp.get("pipeline_type") or "").lower()
                if len(inputs) == 1 and opt_name in effective_values:
                    var_vals[iname] = effective_values[opt_name]
                elif f"{opt_name}.{iname}" in effective_values:
                    var_vals[iname] = effective_values[f"{opt_name}.{iname}"]
                else:
                    var_vals[iname] = _coerce_input_default(inp)
            po = opt.get("pipeline_override")
            if isinstance(po, dict):
                override = _deep_merge(override, _substitute_placeholders(po, var_vals, var_types))

    for opt_name in task.get("option") or []:
        apply_option(opt_name)

    return entry, override
