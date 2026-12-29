# 自动化失败 → DSH 修复会话

## 触发范围

- 第一版只接 **定时触发** 的 `sp-daily` 失败 run（`status == "failed"`，`trigger` 以 `schedule:` 开头）。
- 手动 run、用户取消、其他 Flow 不触发；`auto-repair:<原 run_id>` 的自动重跑本身失败时只记录，**不会递归再修或再重跑**。
- 每个原 run 只处理一次；每个自然日最多自动修复 `2` 次（`daily_limit`）。

## 流程

1. `RunService._execute_thread` 写到终态并清掉活动 run 后，调用
   `auto_repair_service.on_run_finished(finished)`。
2. 符合条件的失败会在 `.tools/auto-repair/incidents/<run_id>/` 写：
   - `incident.json`：失败步骤、错误摘要、日志绝对路径、运行目录、原 `after_action`；
     若 `%TEMP%/mga_sp_training_failure.png` 存在则复制为同目录 `failure.png`。
   - `state.json`：调度状态（`queued` → `repairing` → ……）。
3. 在后台线程中启动一个**新的** DSH headless 会话：

   ```text
   DeepSeek Harness.exe <dsh>/lib/bin.js --profile sp-repair
     --patch scripts/dsh_repair_profile.yml --json
     --permission-mode danger-full-access --approval-policy never -
   ```

   提示词给 DSH 的边界：只读日志/截图、只修仓库、不能操作游戏或调用 twin；
   只能改 `scripts/`、`docs/`、`backend/tests/`、`AGENTS.md`；不能改
   `flows/sp-daily.json` 或领取/倍率/顺序；不能 commit/push。
   若运行目录有 `*.vision.json`，修复提示词会列出这些本地 Qwen3-VL 只读诊断及对应 `*.vision.png`；它们只是辅助线索，不能替代日志或回执，截图可能含 UID/账号信息，只可在本地查看。
4. DSH 会话必须把明确决策写到 `incidents/<run_id>/repair-decision.json`：

   ```json
   {
     "status": "fixed",
     "summary": "…",
     "root_cause": "…",
     "changed_files": ["scripts/sp_ok_worker.py"],
     "checks": [{"command": "python -m py_compile scripts/sp_ok_worker.py", "exit_code": 0}],
     "retry_recommended": true
   }
   ```

5. 只有以下全部通过才会自动重跑一次：
   - DSH 进程未超时、退出码 0、最后 `final.reason.kind == "completed"`；
   - `status == "fixed"`、`retry_recommended == true`、至少一条 `exit_code == 0` 的检查；
   - 外层 `git diff --name-only <修复前 HEAD>` 有实际改动，且改动只在允许的路径；
   - `git diff --check <修复前 HEAD>` 通过，改动过的 `.py` 文件 `py_compile` 通过。
6. 重跑调用同一个 Flow，`trigger` 为 `auto-repair:<原 run_id>`，`after_action` 沿用原 run。
   重跑完成后按 `completed` / `failed` / `cancelled` 记录 `resolved` / `escalated` / `manual`。
   重跑不会带回修复会话中的其他领取范围或倍率变更。

## 状态在哪里看

```
.tools/auto-repair/config.json                    本地配置（不入 git）
.tools/auto-repair/incidents/<run_id>/incident.json
.tools/auto-repair/incidents/<run_id>/state.json  stage / outcome / last_error / retry_run_id
.tools/auto-repair/incidents/<run_id>/prompt.txt
.tools/auto-repair/incidents/<run_id>/dsh.stdout.jsonl
.tools/auto-repair/incidents/<run_id>/dsh.stderr.log
.tools/auto-repair/incidents/<run_id>/repair-decision.json
```

常见 stage：`queued`、`repairing`、`repair_not_authorized`（没有合格决策/DSH 非零退出）、
`repair_validation_failed`（改了不该改的文件或编译失败）、`retry_started`、`resolved`、
`retry_failed`、`blocked_daily_limit`、`repair_interrupted`（后端在修复中重启，不再自动续跑）。
`last_error` 记录最后原因。服务启动会恢复 `queued` 事故；修复中断的事故**不会**自动重发，
因为 DSH 可能已产生半边改动。

## 配置

首次启动由 `auto_repair_service` 生成本地 `config.json`；当前机器的值：

- `enabled`: `true`
- `flow_ids`: `["sp-daily"]`
- `scheduled_only`: `true`
- `daily_limit`: `2`
- `dsh_profile`: `sp-repair`
- `dsh_patch`: `scripts/dsh_repair_profile.yml`
- `dsh_executable` / `dsh_install_dir` / `dsh_home`: 本机 DSH 安装位置
- `timeout_seconds`: `1800`
- `permission_mode`: `danger-full-access`

临时停用改 `.tools/auto-repair/config.json` 的 `"enabled": false`，后端无需重启（每次失败事件都会重新读配置）。
若 DSH 安装位置变了，更新三个 `dsh_*` 路径。

## DSH profile 与凭据

- `sp-repair` 是用本机 DSH 的 `headless` 模板初始化出的独立 profile（不碰 Desktop profile）；
  源码中的 overlay `scripts/dsh_repair_profile.yml` 打开桌面保存登录所用的
  `credentials` / `authorization` / `deepseek-account`，并设置 `deepseek-account / deepseek-flash / high`。
- headless 内置 profile 默认**不**读桌面已保存登录；没有这个 overlay 会无模型凭据。
- `_run_dsh` 会在 profile 目录缺失时按模板初始化；overlay 仍由仓库文件提供。
- 本机 `workspace-write` 沙箱授权因 Windows ACL 返回 Win32 error 5 而失败，所以这个 profile 的会话
  目前用 `danger-full-access` 启动。真正的防扩大范围靠提示词 + 外层改动路径白名单，
  这不是 OS 安全边界。若要更强隔离，需要先修好本机 DSH 沙箱或改到独立 worktree/容器再并入。

## 验证记录

- 2026-12-27：`sp-repair` headless 会话使用保存的账号登录成功；`--json` 给出 `sessionId` / `final.reason`。
- 2026-12-27：同 profile 用 `workspace-write` 调 `pwsh` 失败（Win32 error 5）；改用
  `danger-full-access` 后实际运行 `py_compile` 和 `git diff --check` 成功。
- `backend/tests/test_auto_repair.py` 的 9 个离线测试通过：scheduled/manual 过滤、单个 DSH 会话、
  one-retry-only、不递归、非 fixed/缺决策不重跑、daily limit、路径范围、DSH JSON 解析和 decision schema，
  另用临时 git 仓库验证了在允许范围内改动可通过、改 `flows/sp-daily.json` 会被外层拒绝。
- 2026-12-27 合成端到端（真实 DSH 会话）：在临时 git 仓库放一个故意写错的 `scripts/demo_worker.py`，
  通过 `AutoRepairService.on_run_finished` 注入一条 `schedule:` 的 `sp-daily` 失败 run；真实
  `sp-repair` 会话定位到 `a - b` 应改为 `a + b`，跑了 unittest / py_compile、写了 `fixed` decision；
  外层路径范围、白名单、`git diff --check`、py_compile 均通过，并自动调用唯一一次
  重跑回调 `auto-repair:selftest-scheduled-1`。这次自测还发现 Windows CRLF 会被
  `git diff --check` 误判，已给外层加 `core.whitespace=cr-at-eol` 并保留回归用例。
- **还没有在真实游戏的一次实际定时失败上走完“自动修 + 自动重跑并成功”**；上面覆盖了真实
  DSH 启动、实际仓库工具调用、真实 DSH 修复闭环、外层 gate 和重跑调用，但正式首演仍是下一次
  实际定时失败。
