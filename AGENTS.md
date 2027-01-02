# AGENTS.md

本仓库是 Windows 上的多游戏自动化平台。与用户沟通默认用中文；用户要求直接推 `main`，不要另开 fork/PR。

## 先读哪里

- **白银之城（Silver Palace）玩法、入口、资源消耗和自动化映射**：先读
  [`docs/silver-palace/README.md`](docs/silver-palace/README.md)，机器可读副本是
  [`docs/silver-palace/gameplay.json`](docs/silver-palace/gameplay.json)。这两份是当前平台的白银之城知识入口。
- 白银之城当前 Flow：[`flows/sp-daily.json`](flows/sp-daily.json)、[`flows/sp-cardgame.json`](flows/sp-cardgame.json)、
  [`flows/sp-hotel.json`](flows/sp-hotel.json)；说明见 [`flows/README.md`](flows/README.md) 与 [`docs/silver-palace/hotel.md`](docs/silver-palace/hotel.md)。
- 更早的外部工具/大世界调研：[`research/`](research/)（快照，不能代替上面的当前状态）。
- 平台运行时主要入口：`backend/app/services/flow_runner_worker.py`、`flow_service.py`、`twin_controller.py`；
  节点/旧别名映射在 `catalog_service.py`。

## 白银之城工作规则

- 当前本机 OK-SPA 是 **v0.15.8**，未修改过的上游源码在 `.tools/OK-SPA/working`（`.tools/` 被忽略，工具更新会覆盖）。
  不要把 `.tools` 里的临时改动当成长期修复；长期兼容逻辑放在本仓库的 `scripts/sp_ok_worker.py` 等版本化文件里。
- 上游升级后先复核我们的包装器/补丁：目前已知 v0.15.8 更换了 `quick_launch` API，必须由
  `scripts/sp_quick_launch.py` 导入 `scripts/sp_quick_launch_legacy.py` 才能保持子会话直接启动。
- 不确定游戏界面时，以实际截图/日志为准；每次实跑后的触发条件、入口、限制和失败点都要写回
  `docs/silver-palace/` 两份文件（更新 `updated_at`，用 `live` / `upstream-doc` / `external-doc` 标注证据）。
  教程页/菜单模板等易变内容尤其要注明观察时的客户端版本。
- **上下文/资源敏感**：
  - 每日流程当前保存顺序（2026-12-21 22:11 用户界面重排；2026-12-24 23:25–23:37 连续 3 次全流程 completed）：`sp.start → sp.target_training（按培养目标清体力）→ AutoDailyTask（城市地产 + 城中漫游 + 侦探行令纪事/行录免费奖励）→ sp.close`。`sp.target_training` 是 `on_error=stop`，它失败时后面的 `AutoDailyTask` 不会执行；不要擅自改回顺序。
    `sp.target_training` 会读取培养目标，选第一个可见的普通历练副本；当前页及上下滚动都找不到受支持的普通来源时，改为选择「资金筹集」（日常筹备）继续刷钱，不再跳过。随后交给 `AutoTrainingTask` 以 `Until Stamina Runs Out`、`2x` 真实消耗剩余体力（不做时段判断；2026-12-22 用户从 1x 改为 2x，12-24 23:25 已按 2x 实扣 60 并核验成功）。这是用户明确要求加入的；不要擅自改回关闭、改倍率或改变选本规则。
    侦探行令已按用户要求打开（`Claim Pass Rewards=true`；OK-SPA 同一开关管理纪事和行录，有红点才一键收取，不买等级），不要擅自关掉；阶段计划、咖啡、红藤仍不在每日流程里，不要擅自加回去。
  - **2027-01-02 调整：没有普通历练来源时改为刷钱（用户明确要求，不要改回跳过）。** 先用 `_search_cultivation_choice` 检查当前页、上滚 3 次、下滚 6 次并选最靠上的受支持普通来源；仅当结果为空时才由 `_cultivation_choice_or_money` 选「资金筹集」（日常筹备），沿用 `Until Stamina Runs Out` + `2x`，不改顺序、领奖开关、倍率，也不买体力；若训练选项映射里没有「资金筹集」，显式失败且不进副本。实跑：`20270102-165909-cb33da01` 17:01:45 已触发兜底并实际进入资金筹集，17:05:55 领取 2x 成功，但旧 `training_double` 只探测 599 槽位，漏掉此页 x=747/894 的徽章，报 `Training settlement was not confirmed`；已改为逐槽探测 `_TRAINING_DOUBLE_BADGE_V2_ROIS`（599/747/894）。`20270102-172433-86e6934a` 17:30:13 实跑确认 `receipt verified: 1 run(s), 60 stamina (2x)`（65→5），但退出结算后停在入口 `F 开启历练`，旧逻辑只接受 world 而报 partial；现由 `TrainingFlow.exit_result` 包装只把退出后的 `open_prompt`/`gate_walk` 归一化为世界 HUD（真实帧+venv 模拟通过，**尚未实跑复测**）。`20270102-170949-71cbafa1` 曾再次触发兜底，但战斗结束后未到达领奖页并触发 120 步搜索失败；下一轮读到体力 65，表明该轮未扣（原因未确认，不计作领奖回执）。最终 `20270102-174529-7d0fe3e2`（17:45:29–17:51:42）全流程 **completed**：`sp.start` completed；无普通来源→资金筹集→体力不足 0 场、0 消耗；`AutoDailyTask` completed；`sp.close` completed（当时体力不足，未覆盖领奖/退出分支）。全套 102 个 unittest 通过；不要放宽 2x 回执、页面确认或重复领奖。
  - **2027-01-02 战斗操作模式（用户明确要求）：会使用简化战斗的脚本进入前切简化，退出后切经典，不能把简化模式留到用户接手。** 平台在 `backend/app/services/flow_runner_worker.py` 的 `SpSessionRuntime.run_step` 隐藏包装：`sp.target_training`、`AutoTrainingTask` 运行前后分别切简化/经典；`sp.hotel` 由 Els 工具进入时切简化，平台结束后切经典；`AutoDailyTask` 只在其 `Run Auto Training` 生效为 true 且非只读时同样前后切换（当前保存 false）。恢复失败会把 completed 步骤降为 failed；用户停止时清理用独立 stop 标志尽量执行。游戏 UI：世界/菜单/训练面板 Esc 与主菜单齿轮(1562,327) → 设置战斗页(1212,64) → 操作模式下拉 → 关闭设置右上 X(1846,62) → Esc 回世界；设置页本机 Esc 不关，必须点 X；训练 0 场可能停在 待办事项→历练，需先 Esc 回主菜单。模式任务失败不跑 180s 视觉兜底。实跑：单节点 `20270102-181027-4446cb35` 简化、`20270102-181234-d850daf6` 经典；训练包装 `20270102-182154-12813b37` completed（0 体能在训练列表结束时也成功退回并切经典）；完整每日 `20270102-182559-12cfd368` 的训练 step 同样 completed 并切回经典，但随后 AutoDailyTask 在既有地产回执超时 failed（非模式回归）。红藤卡牌不使用简化/经典战斗，不在包装内；完整规则/证据见 `docs/silver-palace/README.md` §5 第 25 项。不要删除或绕过退出恢复，全套 102 个 unittest。
  - `sp.start` 自 2026-12-22 起在登录后等待主界面时处理小月卡奖励页：仅当 OCR 同时确认「剩余天数」和唯一的「点击领取」/「点击空白区域关闭」时才点；每个按钮最多尝试 2 次，仍在则失败停止；看到 HUD 后等待 8 秒抓迟到弹窗。该处理已在 2026-12-25 09:20 本机实跑通过：日志先「点击领取」再「点击空白区域关闭」，随后 HUD+8 秒成功确认主界面；复测时仍搜索日志里的「小月卡奖励页」。
  - 平台原生「定时计划」已有 `sp-daily-2200`（白银之城每日流程（22:00））：每天 22:00（Asia/Shanghai 本地时间）、七天全选、enabled、`flow_id=sp-daily`、`auto_start_twin=true`、`after_action=disconnect`。它存在 `.tools/platform/platform.db`（不提交 git），`SchedulerService` 每 15 秒轮询一次；任务本身没有时间判断。要改时间/启停请改该平台的 schedules 记录，不要用 DSH 定时 prompt 代替。
  - `sp-cardgame` 的 `Claim Rewards` 已按用户要求设为 true（会消耗行程）；不要擅自改回 false。
    实际的行程扣除以游戏结算页为准：任务文档写 5，但本机 8/8 提示 OCR 到过「消耗：40」。
    2026-12-30 实跑定位并修复了「打完角色不切下一个」的四个阻断（`scripts/sp_ok_worker.py`，回归测试 `backend/tests/test_sp_cardgame_score.py`）：
    ① `sp.start` 红藤入口在 HUD 后先确认主菜单「城中大事」，未出现就聚焦游戏重试 Esc（最多 4 次、每次后最多等 5 秒），之后才点「城中动向」；修复 19:49/19:57 两次 `红藤卡牌入口导航超时：未找到「城中动向」`（19:59 起实跑通过）。
    ② 对手目标分框 `OPP_BOX=(1803,137,1900,177)` 把「对方：120000」首位 1 裁掉，OCR 成 20000，导致 18/24 回合误判达标并抛 `分数异常（我方>=对方但没出胜利画面）`；worker 把 runner 和 pilot（值导入，需两处同步）的 `OPP_BOX` 左边界放宽到 1784（右边界仍 1900、不包含 x≈1781 结束的「对方：」标签，只在精确匹配 v0.15.8 原框时生效）。OK-SPA onnxocr 离线对照：旧框 `20000`、新框 `120000`；live 20:06:51 `目标已核对 18/24 120000` 并继续出牌至 `胜利 18/24`。**不要回退这个分框，也不要用放宽目标确认来替代。**
    ③ 成功结算页按钮是「跳过并退出」，上游 `_btn(ls,"跳过")` 是整词匹配，于是成功页被当成失败、领奖后点「重新挑战」无限重开；worker 用 `_cardgame_btn_compat` 把「跳过并退出」兼容为「跳过」，并在 `竞秘成功`（且无「失败」）时把 `state["last"]` 记为 `win`，领奖/跳过领奖后点「退出」。live：20:35:22、20:49:15 `点 退出`；21:05:42 行程 2/300、提示消耗 5 时 `跳过领奖`（可领取行程不足 5 时跳过是预期行为）。**不要把领奖后动作改回「重新挑战」，也不要关掉 `Claim Rewards=true`。**
    ④ 角色页完成文案是 `已通关8/8`（红蔷薇，难度 I–VIII 全通；阿芙等显示 `0/3`），上游 `_DONE_RE` 只认 `已通.?3/3`；worker 改为 `_cardgame_done_pattern()` = `已通关?\s*(\d{1,2})\s*[/／]\s*\1(?!\d)`，N/N 相等即完成，兼容旧 3/3 和新 8/8、拒绝 7/8 等部分进度。**不要改回只认 3/3。**
    2026-12-30 live 证据（run `20261230-205049-6dd76852`）：20:52:50 与 21:06:11 两次 `角色全通，切到下一个角色`（OCR 红蔷薇 `已通关8/8`）；随后切到 `02 阿芙`，21:06:14 `选择最高可用难度 I`、21:06:15 `开新局`、21:06:24 `目标已核对 1/12 150` 并出牌。首次切换后因先前人工中断遗留红蔷薇未完成对局，阿芙页面曾出现「当前对局未完成」、点挑战空转；暂停后切回红蔷薇继续 1/14 并打完才恢复。**已知边界：角色全通后不要手动中断未完成对局；若中断，重启会先切到下一角色而被未完成对局挡住，需先回原角色续完。** 该 run 最后手动停止、`sp.close` completed；未改 `.tools` 源码。
    2027-01-01 09:56 手动 `sp-cardgame`（run `20270101-095659-d0868f64`）正常完成红蔷薇 14/14、领奖、退出、`角色全通，切到下一个角色`（OCR 已通关3/3），随后开新局 1/12 打到第 2 回合；10:21:56 `AutoCardGameTask` 报 `未捕获到游戏画面，已停止`，视觉兜底 0.95 仍为 `battle`。OK-SPA 日志：`Native WGC session failed: GPU readback timed out after 250 ms (HRESULT 0x80004005). Retrying in 0.5s`；`ForegroundSession.screen()` 在 `task.next_frame()` 一次返回 None 时立即抛该错误，`CardGameRunner` 又因字符串含「停止」把它当终止词，一次瞬时取帧失败就结束整局。worker 现包装 `CardSession.screen()`（`_retry_cardgame_screen`）：仅对该精确错误有界重试最多 18 秒（0.25 秒间隔、不发输入、其它错误/停止条件不变），恢复后记录「画面捕获已恢复」。离线测试 `backend/tests/test_sp_cardgame_capture_retry.py` 通过，并在 OK-SPA venv 用真实 `CardSession` 伪造首帧 None 验证第二次恢复并返回 1920x1080 帧。**live：`20270101-110701-b20782fe` 启动后 `sp.start` completed，11:09:30 继续未完成对局并从 2/12 推进到 9/12；随后因全屏 OCR 漏掉禁用按钮 `弃牌(0)` 卡住，人工停止（cancelled、sp.close completed）。本轮未再出现 WGC 超时，取帧重试分支目前只有离线证据。** 该控 run 在 `9/12` 卡死暴露第二处兼容：弃牌成功后按钮变为禁用 `弃牌(0)`，全屏 OCR 完全漏掉该行，`pilot.settle_action` 永远等不到计数 0；worker 现包装 `CardSession.ocr()`（`_append_cardgame_button_ocr`），仅在 1920×1080 战斗帧且 `弃牌/出牌` 计数缺失时对按钮条 `(450,630,1500,760)` 定向 OCR 补读并还原全屏坐标，日志 `全屏 OCR 漏读按钮计数，按钮区补读：弃牌`（测试 `backend/tests/test_sp_cardgame_button_ocr.py`）。**live：`20270101-112139-75c6b136` 从 `9/12` 续局，11:24:35/11:24:52 补读后正常出牌；第 9/12 回合失败后按 `失败，重新挑战` 正确开新局 1/12→2/12；11:26:49 人工停止、sp.close completed。** 不要通过放宽 `settle_action` 的计数确认或重复点击来绕过这类 OCR 漏读，也不要无限等待或重试其它错误来掩盖真正的前台/窗口/任务停止问题。
  - 自动历练：`sp.target_training` 已在 2026-12-21 09:13 的完整每日流程里实跑通过（3 场、1x、90 体力、回执核验、回世界 HUD）；09:07 首轮曾在战后奖励倍率页等 10 秒识别失败（0 消耗），重跑即通过。仍有偶发风险；若复现，先看 `%TEMP%\mga_sp_training_failure.png`，修它时优先在 `scripts/sp_ok_worker.py` 添加版本化补丁，不要直接改 `.tools`。当前已有 `training_flow._list_target` 的模板兜底（见知识库）；改前先读。
  - 2026-12-23 22:00 的 `sp.target_training` 在「凶手的执意」战斗中遇到游戏「模式切换 / 是否开启辅助化解？」确认框，上游未处理导致 300 秒超时、0 体力已扣、0 回执。12-24 已在 `scripts/sp_ok_worker.py` 包装 `TrainingFlow._combat_action`：约每秒 OCR 找「辅助化解」+「取消」+唯一「确认」，命中先松开攻击再点确认；同一弹窗最多 2 次，仍在则失败停止。该补丁尚未在真实确认框上实跑，复跑时搜「是否开启辅助化解」。
  - 2026-12-24 22:00 `sp.start` 两次都停在「提示／更新已完成，请重新启动游戏」确认页并超时。根因：OK-SPA 的字符串 `match` 是 OCR 文本框**完全相等**，旧写法用短词永远匹配不到整句。12-24 22:55 已改为正则 `re.compile(r"重新启动游戏|更新已完成")`；不要再把更新提示的 match 改回短词精确匹配。该修复待更新弹窗复跑。
  - 2026-12-24 晚 HUD 宽限回归：OCR 在主世界多次只读到 `H`，旧的 H+Alt/功能轮盘 条件把 `world_since` 反复清零，`sp.start` 240s 超时。23:14 起 `H` 单独即可判 HUD；宽限只在首次看到主界面时开始，之后 OCR 漏读不清零；只有实际点到月卡才清零。**不要再把 HUD 识别改回同时要求 H+Alt+功能轮盘。** 23:14 重试 `sp.start` 已用仅 H 的帧 completed；随后 `sp.target_training` 在「实战锻炼（日常筹备）」战后领奖导航转 180 步仍失败，待修；辅助化解确认框日志未触发。
  - 2026-12-25 09:18 新一天实跑：月卡实领通过；`sp.start` completed；`sp.target_training` 在「英雄的道路（手法积累）」2 场 2x 实扣 120（157→37）并全部核验、回世界 HUD。`AutoDailyTask` failed partial：城市地产 118,530/4,694 已到账核验，但 HOME 60s 未确认导致 partial；随后城中漫游在待办事项面板打不开而未领取；侦探行令 09:24:58 纪事一键收取实际成功、pass=claimed。`sp.close` completed。辅助化解确认框、更新完成弹窗本次未触发，仍待实跑。
  - 2026-12-25 09:24 和 09:41 两处后续失败已补：`EstateReader` 的 HOME 识别放宽为 `page_unrecognized` 时 H 单锚点；`EstateRun._recover` 在 returning→HOME 时对仍见 MENU 立即补 Esc、对未知画面每 3 秒有限重试；`DailyRewardsRunner._menu` 从世界按 Esc 后最多等 3 秒逐帧读取，不再在菜单开场动画的旧世界画面上重复按 Esc 把菜单关掉。**不要恢复 H+Alt 的 HOME 硬条件，也不要把 `_menu` 的 Esc 后等待改回 0.6 秒。** 09:38 地产实领后已确认返回主界面；09:52 全流程 completed（地产再实领并回主界面，漫游/行令均 completed）。09:43 另一次启动因 twin 会话 foreground_process 为空/SetForegroundWindow 拒绝而两轮超时，重连 RDP host 并点桌面恢复前台后才重跑成功。
  - 2026-12-25 22:00 定时失败：`sp.target_training` 在「英雄的道路（手法积累）」快速移动后的 `F 开启历练` 提示按了 F 但未进入下一屏，5 秒后报 `未确认最高已解锁难度或标价`（0 消耗，日常 skipped）。`sp_ok_worker.py` 已包装 `TrainingFlow.send`：仅当新鲜帧仍是 open_prompt 时，F 后等 2 秒页面不变才补按，最多补 2 次；其他页不重复按。12-26 00:10 重跑该副本首按生效，3 场 2x 实扣 180 并全部核验（补按分支只通过模拟单测，未在实跑触发）。
  - 2026-12-26 00:15 训练后 `AutoDailyTask` 首个 HOME→MENU Esc 丢失，60 秒读不到 MENU（地产 failed）。已把 `EstateRun._recover` 的补 Esc 扩展到非 returning 且 expected=MENU：3 秒读不到就补一次 ESC，读到 MENU 不会触发。00:17 实跑中 00:19:17.076 首个 Esc 未生效，3.7 秒后补 Esc 打开菜单，地产实领并回主界面，全流程 completed。
  - 2026-12-27 12:22 和 22:05 两次 `AutoDailyTask` 在地产、漫游完成后，侦探行令点击「纪事」一键收取约 5 秒后报 `侦探行令 reward state did not refresh; not clicking again.`（`pass=failed`）。上游 `_pass_finish` 点击后只读一次页面且 5 秒红点等待不处理延迟出现的「已获得」/「行录等级提升（pass_up）」提示，`scene()` 又先判页签再判 `pass_up`。`sp_ok_worker.py` 已包装 `_pass_finish`：仍只点一次一键收取，在更长回执窗口内逐帧处理延迟提示并确认红点连续两帧消失，超时仍安全失败；合成帧模拟通过；**2026-12-28 22:26 实跑验证**：点击纪事后 1.2 秒出现延迟「已获得」提示，补丁关闭提示并确认 `pass=claimed`（纪事、行录），22:31 再跑 `pass=completed`/`nothing_ready`。
  - 2026-12-28 21:59 每日流程在 `sp.target_training` 纯化实验（潜质探索）2x 领奖后失败：实际已出现「历练成功」结果页，但「双倍」徽章下移约 83px，旧 `training_double` ROI 漏判，14 秒后按「结算未确认」安全失败；平台记 `verified=0/spent=0`，而 22:06 重开时体力 240→181 证实那笔 60 已扣。worker 修正：`_augment_training_hit` 只对 `training_double` 旧 ROI 未命中后回退新槽位（2026-12-28 仅首个 `(585,505)-(690,570)`；2027-01-02 已扩展为逐个探测 599/747/894 三槽，见 2027-01-02 资金筹集条；不扩大 ROI，避免同屏多个徽章触发多匹配），不重复领奖；同轮另补：领奖标记 `training_mark`/`training_mark_close`/`training_reward_side` 的背景多匹配降级为当前不可见（继续受限搜索、不选中候选）、入口 OCR 只忽略 `4m` 这类距离词但保留 HUD 与副本名/分类两行。**越界回正曾在 12-28 用每次丢失只反退一次（`last_action="reverse"`）的补丁，2026-12-30 实跑发现它会在边缘标记上形成 200px 左/右循环，已移除并换成上游 main 的右扫保护（见下条）。** **live：`20261228-221718-2351a2d4` 22:19:54 记录 `receipt verified: 1 run(s), 60 stamina (2x)`（182→122）；该局第二场随后触发并暴露了反转循环（partial、verified=1/spent=60）；修正后 `20261228-222904-433246ac` 于 22:29–22:32 全流程 completed（训练目标达成跳过、AutoDailyTask 三项 completed、sp.close completed）。** 回归测试 `backend/tests/test_sp_training_receipt.py`（全套 28 个 unittest）：不要把徽章/入口/标记识别改成全屏多匹配或增加重试领取。
  - 2026-12-30 每日流程训练领奖导航三次失败与修复（`scripts/sp_ok_worker.py`，回归测试 `backend/tests/test_sp_training_reward_wait.py`）：
    ① 手动 run `20261230-214701-dcadee1f`（21:47–21:53）在「凶手的执意（手法积累）」第一场 2x/60 已回执核验并点「再来一次」打第二场后，21:50:44 朝左 -550px 转 1800 后连续 3 秒未确认领奖导航（`未确认目标指引或交互提示，停止移动`）；视觉兜底截图实际为可识别的大世界 HUD。worker 只对 `reward=True`、原因为该句、原 3 秒的领奖确认窗口延长到 10 秒（有界、不发送输入）；其他等待与入口超时不变。
    ② 22:00 定时 run `20261230-220007-560ef8e9` 在「凶手的执意」第一场领奖导航形成 `-568px 左转 200 → 标记丢失 → 旧补丁反向右转 200 → 同样 -568px` 每秒循环（12-28 反向补丁的周期）。已按 OK-SPA main 移植并替换旧补丁：`_approach_turn` 在 `state.last_action == "scan"` 且遇到左侧 `reward_left*` 时不再左转，而是继续向右 1800 扫描（仍受 120 步搜索/180 步总转向上限约束）。**不要恢复 12-28 的“遇丢失反向小幅回正”逻辑；不要在扫描中因左侧边缘标记反向转向。**
    ③ 手动 run `20261230-220731-0c9d2b88`（22:07–22:13）领奖导航已正确锁定 `training_mark` 真奖励标记（15m 图标与模板一致、已走到画面中央），但 18 步走路预算后仍距 15m，报 `接近目标未完成，未继续移动`（verified=0、未扣体力）。worker 新增 `_training_approach_reward_with_extra_walk`：仅领奖导航、仅在原错误为该句且新鲜帧仍确认 `reward_walk` 时追加预算，最多 3 轮 × 18 步（54 步）；其他页面或错误立即停止。该追加预算在 22:13 的成功 run 中未被触发（未到 18 步上限即领奖），仅离线单测，待真正触发复跑。
    **2026-12-30 live：** `20261230-221356-e8efc44b`（手动 `sp-daily`，22:13:56–22:20:11）全流程 **completed**：`sp.start` completed；`sp.target_training` 选「凶手的执意（手法积累）」3 场 2x，体力 182→122→62，实扣 180、verified=3、3 次回执核验、回到世界 HUD（第 2/3 场用结算页「再来一次」）；`AutoDailyTask` completed（地产普通收益 35,676/1,272 实领并核验、漫游、侦探行令 claimed）；`sp.close` completed。右扫保护在训练日志触发 3 次后成功找到右侧标记；10 秒领奖确认窗口与追加走路预算本轮未触发。22:00 定时 run 因旧循环被人工停止（cancelled）；22:07 run 失败后也由人工重跑。不要改回旧反向补丁；不要在未确认领奖页/倍率页时盲走、盲点或重复领取。
  - 2026-12-26 00:34 人工只读巡检（只 sp.start 并截图，未领任何东西；sp.close 收尾）：主界面红点只有 城中大事（十四日推演第11天待领取）、邮件（12/1000，首封100金币附件，有领取/领取全部）、地产（00:19 领取后又开始累积）。阶段计划无红点：阶段8完成4/6，未达；城中漫游积分130、20–100档全勾但六项任务行仍是前往/进行中；历练体力9/240，告别与焚毁周次数2/3；希尔伯特旅馆每周积分2000/3000；假想实验0/7、8/10；作战范式基础训练未做；委托暂无。每日流程目前不覆盖邮件、十四日推演签到和后续再次累积的地产。
  - 2026-12-29 09:22–09:30 每日流程 **completed**（`20261229-092259-00169bfd`）：`sp.start` 处理小月卡后 completed；`sp.target_training` 选「护卫的刚韧（手法积累）」**3 场 2x、实扣 180、verified=3、回世界 HUD**；`AutoDailyTask` 地产/漫游/行令 completed；`sp.close` completed。12-28 两次「没有普通历练来源，跳过清体力」的根因是旧 `_read_choice` 只向上滚：页面停在顶部时，下方的「护卫的刚韧」永远读不到。worker 现改为 `_search_cultivation_choice`：先最多重读 3 次，再上滚 3 次、下滚 6 次（每次滚后重读），仍只从培养目标缺料列表里选受支持的普通历练副本，**不要改回只向上滚**；跳过提示现为「已检查当前页及上下滚动位置」。
  - 本地视觉兜底（2026-12-29）：见 [docs/vision-fallback.md](docs/vision-fallback.md)。仅任务失败后、`sp.close` 前抓当前帧，用独立 venv 的 Qwen3-VL-4B-Instruct（默认 CUDA 4-bit）做只读分析，写 `<step>.vision.png`/`<step>.vision.json` 并追加失败详情；模型不参与点击、移动、领奖或回执判定。默认 `SP_VISION_BACKEND=local`，纯 CPU 路径默认禁用（本机实测很慢，仅显式 opt-in）；离线必须 `USE_HUB_KERNELS=NO`，否则 Transformers 5.25+ 会从 HF 拉 `kernels-community/activation` 并失败，**不要用 `trust_remote_code=True` 绕过**。本机 GPU 自测加载约 13s、生成约 13s；`.vision.png` 可能含 UID，不要提交或抄进文档。自动修复 prompt 会列出 `*.vision.json`，修改该后端代码后需重启平台后端。
  - 咖啡工坊：平台节点已存在但尚未本机实跑；验证先用独立 Flow 和小预算，不要直接塞进每日流程。
  - 希尔伯特旅馆：2026-12-27 新接 `sp.hotel`（[`backend/app/adapters/sp_hotel.py`](backend/app/adapters/sp_hotel.py)），调用单独的 `.tools/Els-OK-SP` 便携包（已从 v0.2.27 release 升到上游 main `b12f98d`，即 CHANGELOG 的 v0.2.28 旅馆改写；正式 release 尚未发布），不是我们的 OK-SPA v0.15.8 任务；内置 `sp-hotel` Flow 要求游戏已打开、默认辉煌岁月 IV / 完整通关 / `hotel_grapple=false` 步行过门 / 不领住宿激励。桥接器会在启动前用 twin `/focus-game` 切前台、幂等给 `.tools` 该副本打精确时序/OCR适配（TTL5s、NAV15s、恢复预算、转镜等待1.25s、UNCOVER_LIMIT8、cross_until10s、lobby仍用门标OCR兜底），并在安全时清理 hotel-only 失败队列。**live：`20261227-172912-fe04ae71` 17:29–17:49 从 5/12 接手自动打完全程（首领→退房→返回大世界），未领住宿激励；另跑 sp.close completed。到 5/12 的前半调试有人工按 W/重置辅助，尚未再从 1/12 新局无人回归一次；报告时区分“从5/12全通”和“从1/12全程无人值守”。** 适配依赖精确源码文本，不匹配必须明确失败，不能盲改。
  - `AutoDailyTask` 的 `Read Only (No Claim)` / 领取守卫涉及真实资源；未经用户明确要求不要扩大领取范围。
  - `AutoDailyTask` 的城市地产在 2026-12-20 23:18/23:27 曾等待 MENU 60 秒超时（延后开始可领取但等 HOME 超时）；2026-12-21 上午两次完整流程（09:07、09:13）实际领取并返回成功，但 22:00 定时运行又复现 60 秒 MENU 超时，根因仍未确认；复测每日流程时优先核对地产。
- 运行中的自动化不能随意打断。修改 Flow 文件/脚本不会热更新已启动的任务；要生效需用户同意后停止并重新运行。
  用户说“让它继续跑”时，只做不影响进程的工作。
- 测试一个 Flow 时，先查 `.tools/platform/twin/rdp_host_state.json` 或代理 `http://127.0.0.1:18766/health`
  （端口是当前快照），看是否已有活动 run；运行计划/日志在 `.tools/flow-runs/<run_id>/`。
  不要在已有活动 run 时另起一个。测试完按用户要求保留或停止，不要自行认为要关闭。
- `.tools/OK-SPA/working/docs/` 是常用上游说明（`daily.md`、`estate.md`、`coffee.md`、`cardgame.md` 等）；
  其中有的只适用于某个上游版本，和现网冲突时以实际日志为准并记录差异。
- 截图/日志可能带 UID、账号信息；不要把原始敏感截图或日志提交，也不要写入知识文档。
  仓库里 `.guide-research/` 是未跟踪的网页资料，不当成已确认事实，也不提交。
- **失败自动修复 hook（2026-12-27 接入）**：`RunService._execute_thread` 终态调用
  `auto_repair_service.on_run_finished`；目前只接 `sp-daily` 的定时 `failed`，每个原 run 最多
  一个 `sp-repair` DSH headless 修复会话并最多自动重跑一次，重跑失败不递归；日上限 `2`。
  事故、状态、DSH 日志在 `.tools/auto-repair/incidents/<run_id>/`，配置在
  `.tools/auto-repair/config.json`。自动修复只允许改 `scripts/`、`docs/`、`backend/tests/`、
  `AGENTS.md`；不要放开 `flows/`、领取/倍率、流程顺序或已加载的 `backend/app/` 代码。
  细节与验证边界见 `docs/auto-repair.md`；修改服务代码后需重启平台后端才生效。

## 常用校验

- 改 `scripts/sp_ok_worker.py` 后至少 `python -m py_compile scripts/sp_ok_worker.py`。
- 改知识库后校验 `python -c "import json;json.load(open('docs/silver-palace/gameplay.json',encoding='utf-8'))"`
  并检查文档里所述文件/Flow 路径存在。
- 提交前 `git status`、`git diff --check`；推送前先看 `origin/main` 是否有新提交（历史上有并行上游提交，
  必要时 rebase 后再 `git push origin main`）。
