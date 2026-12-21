"""Expose OK-AP and platform replenishment rules to the console."""

import json
import os
import subprocess
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.paths import OK_AP_PYTHON, OK_AP_WORKING_DIR, SCRIPTS_DIR

router = APIRouter(prefix="/api/v1/tools/ok-ap/home-restock")


class RuleUpdate(BaseModel):
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    trigger: Literal["below", "always"] = "below"
    quantity_mode: Literal["fixed", "materials"] = "fixed"
    threshold: int | None = Field(default=None, gt=0, strict=True)
    quantity: int | None = Field(default=None, gt=0, strict=True)
    enabled: bool = True
    kiln: bool = False


def _terminal(payload: dict) -> dict:
    if not OK_AP_PYTHON.is_file() or not OK_AP_WORKING_DIR.is_dir():
        raise HTTPException(503, "当前找不到 OK-AP 运行环境。")
    try:
        completed = subprocess.run(
            [str(OK_AP_PYTHON), "-B", str(SCRIPTS_DIR / "ap_home_restock.py")],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8", "OK_DISABLE_PYAPPIFY": "1"},
            cwd=OK_AP_WORKING_DIR,
            timeout=18,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise HTTPException(503, "家园终端暂时无法访问，请稍后重试。") from exc

    try:
        if completed.returncode != 0:
            raise ValueError()
        result = json.loads(completed.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError) as exc:
        raise HTTPException(503, "无法加载 OK-AP 家园终端，当前版本可能缺少补货接口。") from exc

    if "error" in result:
        raise HTTPException(result.get("status", 503), result["error"])
    return result["data"]


@router.get("")
def list_restock():
    return _terminal({"action": "read"})


@router.put("/{item_id}")
def save_restock(item_id: int, update: RuleUpdate):
    return _terminal({
        "action": "save",
        "item_id": item_id,
        "revision": update.revision,
        "rule": update.model_dump(exclude={"revision"}),
    })


@router.delete("/{item_id}")
def delete_restock(item_id: int, revision: str):
    return _terminal({"action": "delete", "item_id": item_id, "revision": revision})
