# 白银之城（Silver Palace）玩法与自动化记录

> 维护快照：2026-12-31 23:47（Asia/Shanghai）
> 结构化数据：[gameplay.json](gameplay.json)
> 本机环境：简体中文 PC，最近记录的客户端版本 1.0.0.36，1920×1080；OK-SPA v1.0.11。旧版记录保留各自版本。
>
> 这是当前已确认知识的索引，不是完整游戏 Wiki。每条记录尽量标注证据：
> **live**（本机实跑）、**upstream-doc**（当前 OK-SPA 文档）、
> **external-doc**（其他项目文档/社区资料）、**todo**（尚待验证）。
> 游戏更新很快，遇到与本文冲突的界面，以截图/日志为准并更新本文。

## 1. 资源口径

| 资源 | 主要用途 | 备注 |
|---|---|---|
| **体力 / 精力** | 历练副本战斗与领奖；希尔伯特旅馆的住宿激励 | 其他项目的文档写到上限约 240、每日活跃度任务目标 150；本机尚未实测这些数值 |
| **自由时间 / 行程** | 红藤卡牌领奖（界面写「空闲行程」）、休闲活动 | 红藤脚本的领奖提示会显示实际扣除的行程；不要把它与历练体力混在一起 |
| **营业机会 / 营业体力** | 咖啡工坊营业 | 与历练体力分开；咖啡任务不会购买或补充体力 |

不消耗体力的日常：城市地产普通收益，以及城中漫游、侦探行令、阶段计划中的免费奖励。签到、邮件也是免费领取（当前未启用）。

## 2. 入口地图（已确认或上游文档）

### 登录到主界面

1. 启动游戏 → 标题画面右上角「登入」。
2. 客户端 1.0.0.36 会出现「一键登录」弹窗；`sp.start` 用 OCR 点击「一键登录」。在这之前或之后可能还会匹配到旧的 `login_title` 画面（模板点击点约 960,761）。
3. 登录后有时先经过较长的加载；**必须等到大世界可交互**再交给后续任务，不能只看登录画面消失。
4. 大世界 HUD 的稳定标记：左上角 **H** + 右上角 **Alt**（截图可见；右下角「功能轮盘 Tab」也有）。2026-12-24 晚的任务帧 OCR 多次只能读到 **H**，`Alt` 和「功能轮盘」都漏读；`sp.start` 现在接受 **H 或「功能轮盘」任意一个**作为主界面证据。
5. 游戏出现「更新已完成，请重新启动游戏」时：点「确认」→ 等旧进程退出 → 让 `sp.start` 失败并依靠流程 `retry: 1` 重启。
6. **小月卡奖励页**（2026-12-22 按 OK-SP 的公开文案加入；**2026-12-25 09:20 本机首次实跑通过**：先点「点击领取」(959,849)，再点「点击空白区域关闭」(960,848)，之后 HUD+8 秒通过）：同时识别到「剩余天数」和唯一的「点击领取」或「点击空白区域关闭」才操作；领取页点「点击领取」，奖励展示页点「点击空白区域关闭」。每个按钮最多点 2 次、间隔至少 2.5 秒；第二次点击后 5 秒页面仍在就失败停止，不再盲点。看到主界面后还会再等 8 秒，检查有没有迟到的月卡弹窗。

### 主菜单与子页面

- **大世界 HUD → Esc → 主菜单**（Menu）。
- 主菜单可看到：城中大事、待办事项、角色、搭档、商城、破幕、侦探行令、地图、城中动向、背包、委托、阶段计划、地产、银河商港、线索板等。
- **城中动向**：从主菜单点击「城中动向」。此页有「地产」「万能事务」「内幕交换」。
  - **地产** → **城市地产**：普通收益的「当前可领取」、金额、速率、余额、冷却。
  - **万能事务** → 可进入「红藤秘弈」「咖啡工坊」等玩法。
- **待办事项**：从主菜单点击「待办事项」，顶部标签有「城中漫游 / 历练 / 希尔伯特旅馆 / 假想实验 / 作战范式」。城中漫游奖励和历练都在这里。
- **培养目标**：**Esc → 待办事项 → 顶部「历练」→ 左栏「培养目标」**（2026-12-20 实机确认；从主菜单的「角色」不是这个入口）。
- 进入「红藤秘弈」后点「快速移动」，到达后朝牌桌方向走并按 **F** 进入。
- 进入「咖啡工坊」后点「快速移动」，走近接待处并按 **F** 进入营业界面（v0.15.8 文档新增了从大世界自动前往入口的能力；本机尚未实跑）。

## 3. 玩法清单

| 玩法 | 入口 | 资源消耗 | 平台 / OK-SPA 自动化 | 当前状态 |
|---|---|---|---|---|
| **城市地产 · 普通收益** | Esc → 城中动向 → 地产 | 无体力 | `sp.estate` → `AutoEstateTask`；每日流程已启用 | **live**：领取、余额核对、冷却、返回主界面通过 |
| **城中漫游奖励** | Esc → 待办事项 → 城中漫游 | 免费奖励 | `AutoDailyTask` 的 `roam` 步骤；每日流程已启用 | **live**：完成 |
| **侦探行令（纪事/行录）** | Esc → 侦探行令 | 免费奖励 | `AutoDailyTask` 的 `pass` 步骤；sp-daily 中 `Claim Pass Rewards=true` | **每日流程中已开启**；2026-12-21 22:00 实跑页面识别通过（当时 `pass=nothing_ready`）；**2026-12-25 09:24:58 首次有红点实际点击「纪事」一键收取，报告 `Sections: roam=failed, pass=claimed`**（行录没有点击记录）；12-26 00:16 纪事/行录都实领成功；**2026-12-27 12:22 与 22:05 两次点击纪事一键收取后 5 秒内未确认红点刷新，pass=failed；延迟结算等待补丁（§5 第 15 项）已于 2026-12-28 22:26 实跑验证：点击纪事后 1.2 秒出现延迟「已获得」提示，补丁关闭提示并确认 `pass=claimed`；22:31 再次运行 `pass=completed`（nothing_ready）。** |
| **阶段计划** | Esc → 阶段计划 | 免费奖励 | `AutoDailyTask` 的 `plan` 步骤存在 | 每日流程中**已关闭**：当前 1.0.0.36 菜单模板识别不到入口 |
| **自动历练** | Esc → 待办事项 → 历练 → 选分类/副本 | **真正体力**；单倍/双倍 | `AutoTrainingTask` 原语；`sp.target_training` 会从培养目标动态代选 | **新包装已接入每日流程并 live**（2026-12-21 09:13：3 场、90 体力、回执核验并回世界 HUD）；2026-12-28 修复 2x 结果页「双倍」徽章下移并在线核验（22:19 `receipt verified: 1 run(s), 60 stamina (2x)`，§5 第 16 项）；2026-12-30 22:13–22:20 每日流程中选「凶手的执意（手法积累）」，3 场 2x、实扣 180、verified=3、回世界 HUD，并修复领奖导航的右扫循环（§5 第 21 项）；偶发入口/导航失败点与验证边界见 §5/§6 |
| **咖啡工坊** | Esc → 城中动向 → 万能事务 → 咖啡工坊 → 快速移动 → 接待处 F | 营业机会/体力 | `sp.coffee` → `AutoCoffeeTask`（默认 Mode=Daily） | 节点有、不在内置流程、**未实跑**；v0.15.8 文档称支持自动前往入口 |
| **红藤卡牌** | Esc → 城中动向 → 万能事务 → 红藤秘弈 → 快速移动 → 牌桌 W/F | 默认跳过领奖则不耗；领奖耗空闲行程 | `sp.cardgame` → `AutoCardGameTask`；`sp-cardgame.json` | **live**：进入、续局、最高难度、出牌；已开启 `Claim Rewards=true` 并触发领奖流程；**2026-12-30 实跑验证完角色后自动切换**：红蔷薇（已通关 8/8）→ 阿芙并开新局 1/12（`20261230-205049-6dd76852`） |
| 皇家骑术竞技赛 | 待确认（消耗自由时间） | 自由时间/行程 | 本平台未接入；[Xicheng-Z/ok-sp](https://github.com/Xicheng-Z/ok-sp) 有对应自动任务 | 未验证 |
| 侦破高危人员 | 待确认（消耗自由时间） | 自由时间/行程 | 本平台未接入，公开项目中未见成熟实现 | 未验证 |
| 希尔伯特旅馆 | Esc → 待办事项 → 希尔伯特旅馆 → 旅馆卡片 → F 入口 → 大厅 → 层级页 → 登记入住/续订 | 住宿激励领取才耗体力；默认关闭，不扣 | 新节点 **`sp.hotel`** → 独立 Els00Qan/ok-sp v0.2.28 main 引擎；内置 Flow **`sp-hotel`**（不自动启动游戏） | **2026-12-27 17:29–17:49 live 全通（从 5/12 接手）**：自动走完 12/12 → 退房结算 → 返回大世界，`sp.hotel=completed`；未领住宿激励。此前到 5/12 的调试有手动辅助，尚未另跑一次从新入住 1/12 开始的整局回归。详见 [hotel.md](hotel.md) |
| 自动战斗 / 化解 / 闪避 / 跳过剧情 / 收集线索 | 游戏内系统，不是独立入口玩法 | 不直接消耗体力 | OK-SPA 上游有部分触发任务；本平台未做成独立 Flow 节点 | 参考上游文档 |

### 城市地产的实跑注意点

- 在 1.0.0.36 中，领取后的余额可能比预告多 1，属于游戏取整；每日流程已开启 `Accept One Extra Column=true`。其他用途若保持关闭，遇到会保守停止。
- 领取后要核对余额变化和冷却；本轮实测：`290 / 10`，余额 `363,253/30,522 → 363,543/30,532`，冷却 `04:58`，随后成功返回主界面。
- 返回主界面是 `Esc` 连按的跨页过程；当前版本在菜单转场时可能吞掉过早的第二次 `Esc`。`sp_ok_worker.py` 对返回动作加了 1.5 秒的间隔和失败重试，才稳定返回。
- 旧版领取守卫已不再持久保存；若某次回执未确认，不要凭猜测重复领，先核对游戏里的余额/冷却。

### 12-31 速清空闲行程与红藤（OK-SPA v1.0.11）

- **live**（桌面单节点，客户端版本未复核）：23:31 的 `AutoCoffeeIdleTask` 在营业完成后显示 282/300、消耗 20、奖励 20000。待领取的宝箱上也写着「获得道具」，上游误走到账分支，未点击领奖。仅对速清任务，在同帧领取按钮文字明确时按待领奖页解析，仍由上游核对份数、余额、消耗、金额与扣款回执。
- **live**：23:06 和 23:24 阿芙难度 I、II 已高亮却未确认，后一次是在丝绒耳室 12/12 通关后切到烛照之台。房间名在该角色下不对应全局序号。新版保留原生推关，先将 `难度1` 和 `难度Ⅱ` 等读数归一化。23:24 跳过领奖还涉及旧配置的 `Reward Claim Limit=0`，新版需同时开启 `Claim Rewards` 且上限大于零。
- **验证范围**：三张失败帧均通过本机 OCR 离线回放，模拟到账时仅 282→262 通过 20 点扣款核验。修复后未实跑。

### 红藤卡牌 1.0.0.36 实跑注意点

- 新增教学/提示层「点击此处可以观察竞秘者 + 点击任意处继续」会把桌面压暗，但仍能 OCR 到「出牌/弃牌/回合」；如果直接读手牌会读到 0 张。必须先点「继续」关闭提示，再识别手牌。
- 没有完整进度时，脚本会选已解锁的最高难度；2026-12-30 实跑看到红蔷薇难度 I–VIII 全部勾选，切到阿芙后最高可用难度为 I。没有未完成对局时从关卡选择开新局；有存档时出现「继续游戏」。
- 旧版本会自动停止于「红藤尽头」字样；`sp_ok_worker.py` 的 pilot 补丁去掉了这个误判，现在能继续后续回合。
- 领奖开关：`AutoCardGameTask` 默认 `Claim Rewards=false`；现有 [sp-cardgame.json](../../flows/sp-cardgame.json) 已覆盖为 `true`。**上游任务说明写每次领奖 5 行程，但本机结算提示 OCR 实际见过「消耗：140 / 100 / 40 / 5」（随对局不同）；2026-12-30 21:05 行程 `2/300`、提示消耗 5 时 worker 安全「跳过领奖」，未扣资源。实际扣除以游戏结算页为准。**
- 当前 `sp.start` 的 `Enter Redvine` 路线：Esc → 城中动向 → 万能事务 → 红藤秘弈 → 快速移动 → 牌桌旁按 W → F；已通过实跑。**入口先等 HUD，再确认主菜单「城中大事」并最多重试 4 次 Esc（每次后最多等 5 秒），之后才点「城中动向」**；修复 2026-12-30 19:49/19:57 连续两次 `红藤卡牌入口导航超时：未找到「城中动向」`，19:59:03 实跑进入成功。
- 玩家处于已进入牌桌的状态时，`sp.start` 会直接交给 `AutoCardGameTask`。
- **对手目标分（2026-12-30 live 修复）**：红藤尽头 18/24 目标实际为 `对方：120000`。上游 `OPP_BOX=(1803,137,1900,177)` 从 x=1803 开始，把从 x≈1786 开始的 6 位数首位「1」裁掉，OK-SPA onnxocr 直接读成 `20000`，导致 `me=23732>=20000` 后一直等胜利页，6 次后 `分数异常（我方>=对方但没出胜利画面）`。worker 把 runner 与 pilot 的 `OPP_BOX` 左边界同步放宽到 `1784`（右边界仍 1900、不包含 x≈1781 结束的「对方：」标签、只在精确匹配 v0.15.8 原框时生效）；离线 OCR 对照旧框 `20000`、新框 `120000`，live 20:06:51 `目标已核对 18/24 120000` 并继续出牌至 `胜利 18/24`。目标复读/确认守卫保留，不合成目标分。
- **成功结算页按钮是「跳过并退出」**：上游 `_btn` 是整词精确匹配，`_btn(ls,"跳过")` 找不到该按钮，成功页因而被当成失败，领奖后点「重新挑战」，无限重开当前角色、永远回不到角色页。worker 的 `_cardgame_btn_compat` 把「跳过并退出」兼容为「跳过」，并在页面文本含「竞秘成功」且无「失败」时把 `state["last"]` 记为 `win`；领奖或跳过领奖后点「退出」。live：20:35:22 / 20:49:15 `点 退出`，21:05:42 `跳过领奖`。
- **角色完成判定（2026-12-30 live）**：角色页 01 红蔷薇显示 `已通关8/8`（难度 I–VIII 全通），02 阿芙/03/04 显示 `0/3`（截图确认）。上游 `_DONE_RE` 只认 `已通.?3/3`，因此红蔷薇不会被判完成、脚本继续点「挑战」。worker 改为 `_cardgame_done_pattern()`：`已通关?\s*(\d{1,2})\s*[/／]\s*\1(?!\d)`，N/N 相等即完成，兼容旧 3/3 与当前 8/8、拒绝 7/8 等部分进度。**live 20:52:50、21:06:11 两次 `角色全通，切到下一个角色`；随后切到 02 阿芙，21:06:14 `选择最高可用难度 I`、21:06:15 `开新局`、21:06:24 `目标已核对 1/12 150` 并出牌（run `20261230-205049-6dd76852`，21:06:55 手动停止后 sp.close completed）。**
- **已知边界**：若在角色已经全通后仍留下未完成对局（例如人工停止/重启），重启后脚本会先切到下一个角色，而下一角色点「挑战」时会被游戏提示「当前对局未完成」挡住、停在角色页空点。本轮曾遇到一次：暂停并切回上一角色（左箭头/Q）→「挑战」→「继续游戏」打完该局后恢复正常。正常连续运行在角色全通时没有未完成对局，不受影响；验证时不要在角色全通后手动中断对局。
- **WGC 画面捕获瞬时失败（2027-01-01）**：09:56 手动 `sp-cardgame`（`20270101-095659-d0868f64`）连续运行约 24 分钟，完成红蔷薇 14/14 → 领奖 → 退出 → `角色全通，切到下一个角色`（OCR `已通关3/3`）→ 新局 1/12 打到第 2 回合；10:21:56 失败 `未捕获到游戏画面，已停止`，视觉兜底 0.95 仍为 `battle`。OK-SPA 日志 `Native WGC session failed: GPU readback timed out after 250 ms (HRESULT 0x80004005). Retrying in 0.5s`；`ForegroundSession.screen()` 在 `next_frame()` 一次返回 None 时立即抛错，且消息含「停止」被 runner 当终止词。worker 现包装 `CardSession.screen()`，只对该精确错误最多重试 18 秒（0.25 秒间隔、不发输入）；其它错误、前台/任务停止仍原样失败。离线单测与真实 `CardSession` venv 集成通过；实跑 run `20270101-110701-b20782fe` 在补丁后从 2/12 正常推进到 9/12（本轮未再出现 WGC 超时；随后卡在禁用按钮计数漏读，见下条）。
- **禁用「弃牌(0)」全屏 OCR 漏读导致无限等待（2027-01-01）**：`20270101-110701-b20782fe` 从 2/12 续局打到 9/12 后，弃牌成功、按钮变为禁用的 `弃牌(0)`，但全屏 OCR 完全漏掉该行，`pilot.settle_action` 一直停在 `弃牌仍在等待结果`。按钮区定向 OCR 实测读数为 `弃牌(0)`（0.915）。worker 现包装 `CardSession.ocr()`：仅当 1920×1080 战斗帧有 `回合/出牌/弃牌/火漆` 标记且 `弃牌`/`出牌` 计数缺失时，对按钮条 `(450,630)-(1500,760)` 定向 OCR 补读，还原全屏坐标并记录 `全屏 OCR 漏读按钮计数，按钮区补读：弃牌`；不发输入，不放宽 `settle_action` 的计数确认。live：`20270101-112139-75c6b136` 从 9/12 续局，11:24:35/11:24:52 补读后正常出牌；第 9/12 回合失败后按 `失败，重新挑战` 开新局 1/12→2/12，11:26:49 人工停止（cancelled、sp.close completed）。回归测试 `backend/tests/test_sp_cardgame_button_ocr.py`；详见 §5 第 23 项。

### 自动历练（已暴露，未启用）

- 平台节点：`AutoTrainingTask`（标题「自动历练」）；**不是** `sp.training`。
- 支持的分类：日常筹备、潜质探索、行装整顿、手法积累；重案回顾需要编队，不在可选择列表中。
- 需先选「Training Dungeon Category」和具体副本；默认「暂未选择」不会运行。
- 可配置：
  - `Training Mode`：`Until Stamina Runs Out`（刷到体力不足）或 `Fixed Number of Runs`（固定次数 1–99）
  - `Training Claim Multiplier`：`Auto` / `1x` / `2x`（Auto 足够双倍时优先双倍）
  - `Training Runs`、`Training Combat Timeout (s)`（30–900，默认 300）
- 上游说明：会自动进入历练、选最高已解锁难度、战斗并核对领奖；不会选队、买体力、进入周本搭档流程；文档明确标注「目前只有离线测试，尚未完成真机端到端验证」。
- **不要直接塞进当前稳定每日流程**；若实测，先用独立 Flow，固定 1 次、1x、低预算。

### 培养目标与缺料（2026-12-20 实机，live）

这是游戏内**已经存在的「缺什么材料 → 去哪里获取」**界面，不需要我们先维护材料映射表。

- **入口**：大世界 Esc → 主菜单「待办事项」→ 顶部「历练」→ 左栏「培养目标」。此时大世界体力显示 **59/240**，当前目标是 **汀思黎**。
- 页面标题是「培养还需获取资源」，右上有开关 **「仅显示当前危情等级所需材料」**；右下「更换培养目标」。
- 每个来源行可能显示：来源/副本名、所需材料的图标及还缺数量、消耗精力（30 或 60）、**前往**按钮。观察到的来源既有历练副本，也有非体力来源：
  - 历练：实战锻炼（30）、纯化实验（30）、护卫的刚韧（30）、告别与焚毁（60）等；
  - 非历练：「于采集区获取」、「大世界击败【公司安保部】类敌人后获取」；
  - 底部有「本周剩余收取奖励次数：1/3」提示（位于「告别与焚毁」前）。
- **开关效果（同一次观察）**：开启「仅显示当前危情等级所需材料」时显示的是较少的数量：实战锻炼 45、纯化实验 6、于采集区获取 11、公司安保部来源 8、护卫的刚韧 33/37/1、告别与焚毁 2。关闭后出现「通用材料 → 资金筹集 1,766,480」，实战锻炼 407、纯化实验 46、于采集区获取 86、公司安保部来源 8/13/5、护卫的刚韧 33/37/42/66、告别与焚毁 50。**这些数字是当时的库存/培养进度快照，不是固定配置。** 记录时已把开关恢复为开启。
- **「前往」的实测**：在「实战锻炼」行点击「前往」→ 打开世界地图，右侧显示「实战锻炼」「消耗精力：30」「可获得奖励」「快速移动」。**我没有点「快速移动」或进入战斗，没有消耗体力；Esc 可回到培养目标页面。**
- **「更换培养目标」的实测**：打开「角色培养」界面，左侧是「已拥有 / 未拥有」角色卡（等级筛选、排序），当前目标高亮，右侧按「阅历材料」「手法钻研材料」显示「培养还需获取材料」及图标数量；右下按钮为「取消培养目标」。我没有选择其他角色，Esc 返回后目标仍是汀思黎。
- 未逐项验证：切换角色是否立即生效、是否要二次确认；关闭程序后开关状态是否保留。缺料行的「前往」本身只实测打开地图；本次自动化没有走缺料页的「前往」，而是点普通分类卡片页后由 `AutoTrainingTask` 的「前往」路线完成（该路线已于 2026-12-21 实跑）。

### 按培养目标清体力（`sp.target_training`，已接入每日流程）

- 入口/节点：`sp.target_training`，平台目录里显示「按培养目标清体力」；`scripts/sp_ok_worker.py` 里的 `SpCultivationStaminaTask` 继承上游 `AutoTrainingTask`。`catalog_service.py` 的 `_sp_extra_nodes` 注册了节点，worker 的 `main()` 把该 task key 映射到自定义类。
- 流程：大世界 `Esc` → 待办事项（等顶部标签真正加载；只按 OCR 匹配「历练」会先命中左上角的面包屑，所以用全量 OCR 找 x>300 的页签）→ 点「历练」→ 左栏「培养目标」→ 等「培养还需获取资源」。
- 选择：用 OK-SPA 自己的 `training_options.SUPPORTED_CATEGORIES` 生成普通历练副本名单（日常筹备/潜质探索/行装整顿/手法积累），先读当前页；若没有，先向上滚 3 次、再向下滚 6 次，每次滚动后重读，最后从当前可见缺料行中选**最靠上的**一个副本。若最终仍无候选，则不再跳过，而是选择「资金筹集」（日常筹备）继续刷钱；可见的受支持普通来源永远优先，只有训练选项映射里没有资金筹集时才显式失败（不进入副本）。「于采集区获取」「大世界击败…获取」和 `重案回顾` 不会进入候选。不改培养目标，沿用页面当前「仅显示当前危情等级所需材料」开关。
- 交接：点左边的对应分类（如「日常筹备」）回到普通副本卡片页，把 `Training Dungeon Category` 和该分类下的副本名写入配置（普通来源与资金筹集兜底相同），然后调用父类 `AutoTrainingTask.run()`。当前每日 Flow 的覆盖值是 `Until Stamina Runs Out`、`2x`（2026-12-22 上午用户在界面改了领奖倍率）、`Training Combat Timeout (s)=300`；每场按 2 倍账单结算、不买体力，直到不足以支付下一场。
- 定时：任务自身没有时间判断；已在平台「定时计划」创建 `sp-daily-2200`，**每天 22:00（Asia/Shanghai）触发 `sp-daily`**，启用、七天全选、`auto_start_twin=true`、`after_action=disconnect`。该记录在平台本地 SQLite（`.tools/`，不提交），不是 Node/DSH 的提醒任务。
- 本机已验证（2026-12-20 ~ 2026-12-21）：
  - dry-run `20261220-231602-d2575a35`：正确点中真实「历练」页签，选到「实战锻炼（日常筹备）」，不进入副本、不消耗体力。
  - 真实单步 `20261220-231628-c74d9703`：成功交给 `AutoTrainingTask`；其 `TrainingFlow.goto_list()` 识别当前 1.0.0.36 的分类卡片页并读取体力；当时体力不足以支付 30，报告 `completed`、`No affordable training run at the confirmed stamina reading; nothing was entered or claimed.`，花费 0。**低体力时应安全跳过。**
  - **完整实跑首轮** `20261221-090750-9e1180ef`：每日流程里的 `AutoDailyTask` completed（地产实际领取并返回、漫游领取）；`sp.target_training` 走到战斗结束、找领奖标记并接近后，在按 F 后 10 秒内未识别到奖励倍率页，报 `未确认历练奖励倍率页面`；`verified=0`、体力花费 0。`sp.close` 正常关闭。
  - **完整实跑成功** `20261221-091319-97fb1e47`：全流程 completed。`AutoDailyTask` 完成（地产 `290 / 10` 实领、余额 `410,189 / 157,140 → 410,479 / 157,150`、冷却 04:59、返回成功；漫游 nothing_ready 后返回世界 HUD）。`sp.target_training` 读取体力 103/240，选「实战锻炼（日常筹备）」，连续 **3 场** 1x 领取均核验成功，**共花费 90 体力**；前两场之后使用结算页的「再来一次」按钮，最后回到世界 HUD；`sp.close` completed。**从进入副本、选最高难度、战斗、领奖到回到世界 HUD 已经实际跑通。**
  - 21 日第一轮失败与第二轮成功之间**没有改动训练识别逻辑**（只加了失败时保存截图的诊断），所以奖励倍率页仍有偶发识别风险，不能算完全稳定。已加入本地失败截图 `%TEMP%\mga_sp_training_failure.png`，下次复现时优先查看。
  - 2026-12-29 09:22–09:30 `sp-daily` **completed**（`20261229-092259-00169bfd`）：`sp.start` 处理小月卡后 completed；`sp.target_training` 通过新的双向滚动选中「护卫的刚韧（手法积累）」，**3 场 2x、实扣 180、`verified=3`、回世界 HUD**；`AutoDailyTask` 地产、城中漫游、侦探行令全部 completed；`sp.close` completed。选本修复和运行细节见 §5 第 19 项、§6。
  - 2027-01-02 调整：培养目标当前页和上下滚动都找不到受支持的普通来源时，改为选择「资金筹集」（日常筹备）继续刷钱，不再跳过；2x 领奖和 Until Stamina Runs Out 保持不变。资金筹集 2x 回执已 live 核验 1 场/60（65→5）；退出后停在入口世界 HUD 的兼容已用真实帧和 venv 包装模拟验证，尚待实跑复测。当日最终全流程因体力不足走 0 场，但 `sp.start → sp.target_training → AutoDailyTask → sp.close` 全部 completed。详见 §5 第 24 项、§6。
  - 2027-01-02 战斗操作模式：平台在会使用简化战斗的脚本前后自动切换——训练前切简化、结束后切经典；旅馆由工具进入时切简化、平台在其结束后切经典；`AutoDailyTask` 仅在其内置训练生效且非只读时同样包装。模式切换的单节点与训练包装已实跑，完整每日回归在后续 `AutoDailyTask` 的既有地产回执超时处失败（模式已回退经典），详见 §5 第 25 项、§6。
  - 2026-12-29 接入失败截图本地视觉兜底（只读诊断，不参与点击/回执）；见 §5 第 20 项与 [vision-fallback.md](../vision-fallback.md)。
- 1.0.0.36 所需的兼容补丁：
  - 训练卡片上的价格图标不再命中上游 `training_catalog_price` 模板，上游 `_list_target()` 因此永远拒绝正确的卡片。`sp_ok_worker.py` 在安装该任务时包装 `training_flow._list_target`：其他严格模板检查（顶部页签、当前分类、副本标题、前往按钮、亮度和几何关系）仍执行，只用同一卡片的「前往」按钮补一个价格锚点；真实体力仍由上游 `TrainingRunner` 和 `TrainingBudget` 后续读取/核验，未绕过预算。
  - `行装整顿` 的 `training_catalog_gear_price` 同样做了图标缺失兜底。
  - 2026-12-28 21:59 纯化实验（潜质探索）2x 回执识别根因：结果页确实是「历练成功/获得」+ 3 个「双倍」徽章，但徽章整体下移约 83px，旧 `training_double` ROI 最大只有 0.289；旧 ROI 先查、仅 `training_double` 回退新槽位 `(585,505,690,570)`（旧模板在 22:10 帧的徽章分数 0.9166/0.8848/0.8775）后，同帧识别从 `result/double_badge=False` 变为 `result/double_badge=True`；未放宽页面要求，未增加重复领奖。live `20261228-221718-2351a2d4` 22:19:54 记录 `receipt verified: 1 run(s), 60 stamina (2x)`；22:29 全流程 `20261228-222904-433246ac` completed（训练目标达成跳过）。该补丁由 `backend/tests/test_sp_training_receipt.py` 覆盖（现共 28 个离线测试）。
  - 2026-12-28 同日补了训练入口/领奖导航的三个边界，详见 §5 第 14、17、18 项与 §6。

### 咖啡工坊

- `sp.coffee` 默认使用 `Mode=Daily`；还支持速刷（5 杯一轮）、峰值模式；会实际营业并领奖，但不会购买/补充体力，体力不足时取消并停止。
- v0.15.8 的 `docs/coffee.md` 已写明可从大世界或主菜单自动前往；此前旧版文档要求先手动进入营业界面。**本机尚未亲自验证，别把它当成已验证。**

### 希尔伯特旅馆（`sp.hotel`）

- 2026-12-27 已把 Els00Qan/ok-sp 的旅馆引擎单独装到 `.tools/Els-OK-SP/`，并升级到上游 main `b12f98d`（CHANGELOG v0.2.28 的旅馆改写；尚无正式 release），通过平台节点 `sp.hotel` 调用；不改我们现有的 OK-SPA v0.15.8 源码。详见 [hotel.md](hotel.md)。
- 该 Flow 要求游戏已打开（不自带 `sp.start`），默认辉煌岁月层级/难度IV、`hotel_mode=full`、保留已有队伍、不领住宿激励（不扣预算）、**步行过门**（`hotel_grapple=false`）。`sp.hotel` 的失败挂起队列由桥接器下一次运行时安全清理；桥接器启动前会用 twin 的 `/focus-game` 把游戏切到前台。
- 本机为 RDP 慢 OCR/相机惯性/低灵敏度做了精确适配：`HOTEL_ACTION_TTL .4→5`、`NAV_RECHECK_MAX 2→15`、扩帧龄门/恢复预算、转镜后等 1.25 秒、`UNCOVER_LIMIT 3→8`、过门窗口 1.35→10 秒、`stage=='lobby'` 时也走 OCR+门标兜底。**最终 live：17:29–17:49 从 5/12 自动打到 12/12，完成首领、退房结算并返回大世界（`sp.hotel=completed`，`sp.close` 另行 completed）；未领住宿激励。前半段到 5/12 的调试有人工按 W/重置辅助，尚未再做从 1/12 新局开始的整次回归。**

## 4. 当前内置 Flow

| Flow | 文件 | 有效步骤 | 最近验证 |
|---|---|---|---|
| 白银之城每日流程 | [flows/sp-daily.json](../../flows/sp-daily.json) | `sp.start` (retry 1) → `sp.target_training` → `AutoDailyTask` → finally `sp.close` | **2027-01-02 18:25–18:35 战斗模式包装回归（整条流程未全绿，模式切换本身通过）**：`sp.start` completed；`sp.target_training` completed（训练前后分别切简化/经典成功，0 场；结束时在待办事项→历练页，模式任务先 Esc 回主菜单再恢复世界），`AutoDailyTask` 在既有城市地产回执超时后 failed、漫游随之打不开，`sp.close` completed。模式已切回经典。**最近一次全绿仍为 2027-01-02 17:45–17:51 completed（`20270102-174529-7d0fe3e2`，当时尚未加入模式包装）**：`sp.start` completed；`sp.target_training` 无普通来源→资金筹集兜底→体力不足 0 场/0 消耗；`AutoDailyTask` completed（地产实领并返回、漫游、侦探行令）；`sp.close` completed。本轮体力不足，未覆盖 2x 回执/退出分支；2x 回执已由 `20270102-172433-86e6934a` 单独核验，退出入口兼容尚无实跑复测（§5 第 24 项）。**2026-12-30 22:13–22:20 completed（`20261230-221356-e8efc44b`）**：`sp.start` completed；`sp.target_training` 选「凶手的执意（手法积累）」，3 场 2x、实扣 180、verified=3、回执全部核验并回世界 HUD；`AutoDailyTask` completed（地产 35,676/1,272 实领并核验、漫游、侦探行令 claimed）；`sp.close` completed。此前 21:47 手动 run failed、22:00 定时 run 因领奖导航循环被人工取消、22:07 手动 run 因走路预算不足 failed（§5 第 21 项）。**2026-12-29 09:22–09:30 completed（`20261229-092259-00169bfd`）**：`sp.start` completed；`sp.target_training` 选「护卫的刚韧（手法积累）」，3 场 2x、实扣 180、回执全部核验并回世界 HUD；`AutoDailyTask` completed；`sp.close` completed。12-29 还修复了培养目标列表只向上滚导致「护卫的刚韧」被误判为无来源的问题（§5 第 19 项），并接入只读视觉兜底（§5 第 20 项）。**2026-12-28 22:29–22:32 completed（`20261228-222904-433246ac`）**：培养目标已达成跳过清体力；AutoDailyTask 地产、城中漫游、侦探行令全部 completed，`sp.close` completed。12-28 21:59 的 2x 回执识别修复已于 22:19 实跑核验 1 场/60；同轮还补了入口 4m 距离 OCR、领奖标记多匹配，越界回正循环后续在 12-30 被右扫保护替换；历史成功见 12-24/25/26 与 §6 |
| 白银之城·红藤卡牌 | [flows/sp-cardgame.json](../../flows/sp-cardgame.json) | `sp.start` (`Enter Redvine=true`, retry 1, timeout 720) → `AutoCardGameTask` → finally `sp.close` | 2026-12-20 22:04/22:19 进行中/实领过奖励 |
| 白银之城·希尔伯特旅馆 | [flows/sp-hotel.json](../../flows/sp-hotel.json) | `sp.hotel`（需游戏已打开；timeout 3600）→ finally `sp.close` | **全通（从 5/12 接手）**：2026-12-27 17:29–17:49 `sp.hotel` completed 到 12/12、退房并返回大世界；未领住宿激励；另跑 `sp.close` completed。17:29 前到 5/12 的调试有手动辅助，未做从 1/12 新入住开始的整次无人回归。详见 [hotel.md](hotel.md) |

### 每日流程的实际配置

- 2026-12-21 22:11 用户在界面里把 `sp.target_training` 调到 `AutoDailyTask` 之前；当前保存顺序是 `sp.start → sp.target_training → AutoDailyTask → finally sp.close`，该顺序和 2x 已于 2026-12-24 23:25–23:37 连续 3 次完整通过。`sp.target_training` 是 `on_error=stop`（失败中止），若它失败，后面的一键日常（含侦探行令）不会执行。
- Flow 当前直接使用 `AutoDailyTask`（旧别名 `sp.daily` 仍可映射到它）。当前覆盖：`Read Only (No Claim)=false`、`Accept One Extra Column=true`、`Claim Pass Rewards=true`、`Claim Stage Plan Rewards=false`（2026-12-21 晚按用户要求打开侦探行令）。`Claim Daily Rewards` 已从本 Flow 覆盖中移除：OK-SPA v0.15.8 只把它当旧配置迁移键，实际领取由各步骤独立开关决定，它不再控制当前行为。
- `AutoDailyTask` 内部实际运行的步骤是 **城市地产收益 + 城中漫游奖励 + 侦探行令（纪事/行录免费奖励）**；旁证日志 `Disabled daily steps: plan, signin, mail, training`。它内部的 `training` 步骤仍关闭。
- **`sp.target_training`**（自定义节点 `SpCultivationStaminaTask`，在 `scripts/sp_ok_worker.py`）：打开培养目标 → 选第一个可见的普通历练来源 → 点击该分类 → 交给上游 `AutoTrainingTask` 执行。当前保存 `Training Mode=Until Stamina Runs Out`、`Training Claim Multiplier=2x`（2026-12-22 上午用户改动）、`Training Combat Timeout (s)=300`，会真实消耗剩余体力，不做时段判断。
- **定时计划**：平台自带的 `schedules` 表里有 `sp-daily-2200`（白银之城每日流程（22:00）），每天 22:00 触发 `sp-daily`，七天全选、enabled、auto_start_twin=true、after_action=disconnect。节点里仍不做时段判断，晚间限制只由这个平台定时计划提供。
- **不含**咖啡工坊、红藤卡牌、签到、邮件、阶段计划。
- 2026-12-20 19:48 的旧步骤完整通过（`sp.start → AutoDailyTask → sp.close`）。12-20 23:18/23:27 曾出现 `AutoDailyTask` 城市地产 60 秒 MENU/HOME 不可读超时，导致当时整条流程未全绿；12-21 09:07 与 09:13 两次完整流程中**没有复现**，地产均实际领取并返回成功；**12-21 22:00 的首次定时计划运行中，地产 MENU 60 秒超时又复现**（同一轮漫游和侦探行令仍 completed，新清体力节点也 completed，所以 `AutoDailyTask` failed、整条 Flow 未全绿）。地产逻辑没有为这个历史问题改动，根因仍未确认；详见 §6。

### 红藤流程的当前配置

- `sp.start`：`Enter Redvine=true`，timeout 720，retry 1。
- `sp.cardgame`：`Claim Rewards=true`（覆盖节点默认 false）。
- 默认不领奖时不会耗行程；现在开启领奖，具体每次结算扣多少以游戏内提示为准（见上文的 5 vs 40 差异）。

## 5. 自动化代码地图（本仓库）

| 文件 | 作用 |
|---|---|
| [flows/sp-daily.json](../../flows/sp-daily.json) | 每日流程配置（城市地产 + 城中漫游 + 按培养目标清体力） |
| [flows/sp-cardgame.json](../../flows/sp-cardgame.json) | 红藤流程配置（领奖已开启） |
| [flows/sp-hotel.json](../../flows/sp-hotel.json) | 希尔伯特旅馆 Flow（需先打开游戏；默认辉煌岁月IV、步行过门、无住宿激励） |
| [backend/app/adapters/sp_hotel.py](../../backend/app/adapters/sp_hotel.py) | 平台 `sp.hotel` 桥接：旅馆参数、独立引擎调用、本地延迟适配、失败队列清理、日志/停止 |
| [scripts/sp_ok_worker.py](../../scripts/sp_ok_worker.py) | 在 OK-SPA 虚拟环境里无头运行任务的包装器；拥有 `SpStartTask`（登录、更新提示、主界面等待、红藤入口）、`SpCultivationStaminaTask`（培养目标读取 + `AutoTrainingTask` 交接）及红藤/地产/历练的兼容补丁 |
| [scripts/sp_session.py](../../scripts/sp_session.py) | 当前子会话的白银之城进程/窗口辅助 |
| [scripts/sp_quick_launch.py](../../scripts/sp_quick_launch.py) | 启动助手：只认当前会话的游戏，调用直接启动握手并保持进程存活；被流程启动器调用 |
| [scripts/sp_quick_launch_legacy.py](../../scripts/sp_quick_launch_legacy.py) | v0.15.1 的直接启动握手实现（来自上游旧版，用于双会话绕过官方启动器 UI）；不要删除 |
| [scripts/run_flow.py](../../scripts/run_flow.py) | 旧的命令行 Flow 运行入口；本平台当前主要由 `backend/app/services/flow_runner_worker.py` 执行 |
| `.tools/OK-SPA/working` | 本机 OK-SPA 上游源码 v0.15.8（**未提交**，被工具更新覆盖）；上游文档在 `docs/` |
| `backend/app/services/flow_runner_worker.py` | 依次执行 Flow 节点，支持 retry 和 finally |
| `backend/app/services/twin_controller.py` | 启动透明 RDP 宿主、初始化子会话代理、提供 `/flow/start` 等代理接口 |
| `backend/app/services/catalog_service.py` | 平台节点/旧别名映射（`sp.start/sp.daily/sp.estate/sp.coffee/sp.cardgame/sp.close`，以及自定义 `sp.target_training`、`sp.hotel`） |

### 兼容补丁（为何不能只跟上 OK-SPA 上游）

1. **直接快速启动**：v0.15.8 把上游 `src/quick_launch.py` 改为操作官方启动器 UI；我们的 Windows 子会话需要旧版直接握手，所以 `sp_quick_launch.py` 改为导入 `sp_quick_launch_legacy.py`。
2. **登录页**：1.0.0.36 用「一键登录」弹窗替代旧的单人登录界面；`SpStartTask` 用 OCR 点击「一键登录」，同时保留旧模板路径。
3. **等待主界面**：旧逻辑只看登录画面消失，会把加载中的画面交给每日任务；现在等 OCR 到 H 和 Alt（或文字「功能轮盘」）之后才交接。`_find_text` 每轮显式 `next_frame()`，避免拿到旧帧。
4. **地产**：`Accept One Extra Column`、领取回执/返回补丁；避免地图返回被过早的 Esc 卡住。
5. **红藤**：`sp_ok_worker.py` 的 `_install_cardgame_policy()` 处理继续游戏、取消重置、选最高可用难度、关闭变暗提示、不把「红藤尽头」当结算；2026-12-30 又加入：对手目标分框左边界 1803→1784（runner 与 pilot 同步，修复 120000 被读成 20000）、成功页「跳过并退出」按「跳过」兼容并在领奖/跳过领奖后点「退出」（不再误判失败点「重新挑战」）、角色完成判定 `已通关N/N`（兼容 8/8 与旧 3/3）；2027-01-01 又包装 `CardSession.screen()`：仅对 WGC 瞬时取帧失败（`未捕获到游戏画面，已停止`）最多重试 18 秒（0.25 秒间隔、不发输入），其它错误/停止条件不变；同日还包装 `CardSession.ocr()`：仅在战斗帧的 `弃牌`/`出牌` 计数被全屏 OCR 漏掉时定向补读按钮条（不发输入、不降低计数确认标准）。红藤策略/手牌识别仍来自 OK-SPA 上游；回归测试 `backend/tests/test_sp_cardgame_score.py`、`backend/tests/test_sp_cardgame_capture_retry.py`、`backend/tests/test_sp_cardgame_button_ocr.py`。
6. **按培养目标历练**：`_install_cultivation_stamina_task()` 注册自定义任务；它用 OCR 读取目标页、用 `training_options` 支持列表过滤来源，并让上游 `AutoTrainingTask` 从当前分类卡片页接手。包装了 `training_flow._list_target` 的缺价模板兜底；未改 `.tools` 源码。
7. **辅助化解确认框**：2026-12-23 22:00 进入「凶手的执意」后，游戏弹出「模式切换 / 是否开启辅助化解？」对话框。上游 `TrainingFlow` 不处理它，仍在背后发战斗输入，直到 300 秒报 `历练战斗未在限时内结束`。2026-12-24 在 worker 内包装 `TrainingFlow._combat_action`：战斗中约每 1 秒 OCR 检查「辅助化解」+「取消」+唯一的「确认」，命中时先松开攻击键、`guard()` 后点击确认。同一个确认框最多点 2 次（间隔 1.5 秒），仍在则明确报错停止；离开 3 秒后才重置计数。**这修复尚未在真实确认框上复跑验证。**
8. **更新完成提示**：2026-12-24 22:00 的 `sp.start` 两次停在「提示／更新已完成，请重新启动游戏」的确认页。原检测用 `match=["重新启动游戏", "更新已完成"]`；OK-SPA 的字符串 match 要求 OCR 文本框完全相等，整句无法命中。2026-12-24 22:55 改为正则 `re.compile(r"重新启动游戏|更新已完成")`；命中后确认并等进程退出，交给流程 `retry` 重启。此修复尚未在更新弹窗上复跑。
9. **HUD 标记与 8 秒宽限**：2026-12-24 22:00 后为抓迟到的月卡提示，代码要求在 8 秒后再次看到完整 HUD。但新增的宽限导致 `world_since` 在 OCR 只读到 `H` 时被清零；23:07 首次看到 `H, Alt, 功能轮盘` 后一直只能读到 `H`，宽限不断重来，240 秒超时，重试也一样。23:14 修正：**H 单独可判 HUD**；首次看到主界面后计时不再因 OCR 漏读清零，只有真的点到月卡才重置。23:14 重试的 `sp.start` 已用仅 `H` 的帧成功通过。
10. **城市地产返回 HOME**：2026-12-25 09:24 地产收益到账核验后仍 60 秒无法确认 HOME（`No readable HOME page for 60s`）。旧 `EstateReader` 的 HOME 规则要求 H + Esc/Alt 键帽，但客户端更新后 OCR 常只读到 H；末次 Esc 在菜单动画期间也可能被忽略。worker 现包装 `EstateReader._read_client`（page_unrecognized 时 H 单独可认 HOME）与 `EstateRun._recover`（returning 且 expected=HOME 时，仍见 MENU 立即补 Esc；未知画面 3 秒后有限重试，仍保持安全停止）。09:38 和 09:52 两次实跑地产 claim 后都出现 `Returned to the main screen`。
11. **侦探行令 Esc 菜单等待**：2026-12-25 09:41 中地产已恢复、漫游已经领取，但 `DailyRewardsRunner._menu` 按 Esc 后只等 0.6 秒；菜单开场动画仍显示旧世界画面时会再按 Esc 把菜单关掉，连续 5 次后报 `The game menu did not show the target entry`。worker 现包装 `_menu`：从世界按 Esc 后最多 3 秒逐帧等菜单/入口可识别，期间不盲按下一次 Esc；09:52 实跑成功点进侦探行令并全流程 completed。
12. **历练入口 F 提示重试**：2026-12-25 22:00 定时运行中，`sp.target_training` 选「英雄的道路（手法积累）」，确认 163/240 体力、计划 1 场 2x/60，快速移动后屏幕可见 `F 开启历练`，日志 22:02:27.999 已按 F，但 5 秒内未确认到难度/标价页，上游 `TrainingFlow.wait` 抛 `未确认最高已解锁难度或标价`（22:02:33 截图仍是入口提示）。worker 现包装 `TrainingFlow.send`：只有 `open_prompt` 仍被新鲜帧确认，并且按 F 后 2 秒页面仍未变化时，才补按 F；最多补 2 次（总 3 次），读到其他页面立即停止补按。12-26 00:10 重跑同一副本首次 F 正常生效，清体力完成 3 场 2x、实扣 180 并全部核验；补按分支由模拟单测覆盖，尚待真实复现。
13. **HOME→MENU 初次 Esc 重试**：2026-12-26 00:15 训练回到世界后 `AutoDailyTask` 只发出一次 Esc，`No readable MENU page for 60s`，地产 failed（随后漫游/行令仍 completed）。原因同 09:52 的菜单动画问题：上游 `EstateRun._recover` 只在 expected=HOME 时补 Esc，不等 expected=MENU。worker 现扩展 `patched_recover`：非 returning 且 expected=MENU 时，若 3 秒仍未读到 MENU 就补发 Esc（读到 MENU 不触发）。00:17 实跑中首次 Esc 00:19:17.076 未生效，3.7 秒后 00:19:20.780 补 Esc 后成功进入菜单；地产实领 174,730/6,920（余额 449,512/366,280 → 624,245/373,200）并返回主界面，全流程 completed。
14. **历练领奖越过后原地来回转身**：12-24 23:14 和 12-26 22:00 的 `sp.target_training` 出现同一形态：战后领奖镜头已转到侧向，`_approach_turn` 按粗档再转 1800px 后越过目标，画面进入 `reward_scan`（只剩背向标记）；上游 `_approach_scan` 却把 `last_side/turn_level` 清零并向右整转 1800px，刚好撤销上一次向左的粗转。12-26 的日志就是 `左侧 -636px → 背向标记、向右 1800 → 左侧 -636px` 循环，直到 180 步上限。worker 现包装 `TrainingFlow._approach_scan`：仅当上一动作是 `turn` 时保留转向记忆，反向送入 `_approach_turn` 让已有档位逻辑退到 600px → 200px 细调；初始搜索（上一动作是 `scan`）仍按上游向右整转。12-28 22:20 的 live 重跑首次触发该分支：反转后 `_approach_turn` 仍把 `last_action` 记为 `turn`，下一帧标记仍不可见就再次反转，日志左右 200px 交替直到 180 步失败（`20261228-221718-2351a2d4`，partial、已核验 1 场/60、第二场未扣）。worker 曾让反转后把状态改成 `reverse`，每次丢失只反退一次，之后交回上游单方向扫描；该修正只通过语法/离线检查，22:29 的完整成功流程训练已跳过，没再触发此分支。**2026-12-30 更新：该 one-shot 反向补丁已移除**——实测它在「凶手的执意」的 -568px 边缘标记上形成 200px 左/右循环。现改用 OK-SPA main 的右扫保护（`last_action == "scan"` 时遇到左侧 `reward_left*` 继续向右 1800px 扫描），并新增 10 秒领奖确认窗口、最多 3 轮×18 步的追加走路预算，见 §5 第 21 项。
15. **侦探行令一键收取后的延迟结算等待**：2026-12-27 12:22 和 22:05 两次 `AutoDailyTask` 都是地产、漫游完成后，在侦探行令点击「纪事」一键收取（坐标与 12-25/12-26 成功时相同），随后约 5 秒报 `侦探行令 reward state did not refresh; not clicking again.`，`pass=failed`。上游 `DailyRewardsRunner._pass_finish` 点击后只读一次页面；若立即读到纪事页签就进入 5 秒红点等待，期间不处理稍晚出现的「已获得」/「行录等级提升（pass_up）」提示；而且 `RewardsReader.scene` 先匹配页签再匹配 `pass_up`，提示盖在仍可读的页签上时会被当成页签，导致提示一直不被关闭。worker 现包装 `_pass_finish`：仍只允许点击一次一键收取（不重复领取），但在 12 秒（有提示后可再延 5 秒、总上限 30 秒）的回执窗口内每帧同时检查 `pass_tasks`/`pass_track`/`got` 和显式 `pass_up` 模板，按上游坐标关闭提示后再等红点在两帧连续消失；6 次仍未结束或超时则照旧报错停止。离线合成帧模拟通过；**2026-12-28 22:26 实跑验证**：点击纪事后 1.2 秒出现 `已获得` 提示，补丁关闭提示并继续核对，`pass=claimed`；22:31 再跑 `pass=completed`（nothing_ready）。
16. **历练 2x 结果页徽章下移**：2026-12-28 21:59 纯化实验（潜质探索）领奖后已出现「历练成功/获得」2x 结果页，但旧 `training_double` ROI `(575,410,687,492)` 最大只有 0.289，`TrainingFlow.wait(expected="double")` 等 14 秒后报 `Training settlement was not confirmed after the claim click; no retry is allowed.`。真实截图上 `training_done` 0.9666、`training_got` 0.9987、`training_exit` 0.9938、`training_retry` 0.9892 都远超阈值；旧 59×39 模板在新徽章处得分 0.9166、0.8848、0.8775，位置 `(599,516)`、`(747,516)`、`(894,516)`，比旧 ROI 整体下移约 83px。worker 的 `_augment_training_hit` 只对 `training_double` 在旧 ROI 未命中后查新槽位 `(585,505,690,570)`，避免扩大 ROI 让同屏 3 个徽章触发 `hit()` 多匹配；原页面门槛和「不重复领奖」保持不变。同一失败截图在 OK-SPA venv 中由 `result/double_badge=False` 变为 `result/double_badge=True`；live 22:19:54 记录 `receipt verified: 1 run(s), 60 stamina (2x)`。2027-01-02 发现资金筹集结果页的两个徽章位于 x=747/894，已扩展为逐个探测 599/747/894 三个独立槽位（见 §5 第 24 项）。
17. **历练入口 OCR 带距离读数**：2026-12-28 22:12 快速移动后角色已站在入口，截图显示「纯化实验/潜质探索」，但 OK-SPA OCR 在 ROI `(641,214,1056,464)` 返回 `("4m","纯化实验","潜质探索")`，上游 `words(...) == (target, _category(target))` 严格要求两行，32 秒都判为 unknown，最后报 `快速移动后未确认历练入口`。worker 新增 `_install_training_gate_ocr_patch`：仅在原识别返回 unknown、目标不是上游已处理的 `实战锻炼`、且 `hud_h` HUD 锚点仍在时，读取同一 ROI 并只忽略 `^\d+(\.\d+)?m$` 的距离词；仍必须同时匹配副本名和分类两行。用真实截图与真实 OCR 验证 `unknown → gate_walk`；live 22:17 该轮已通过入口并完成一次 2x 领奖。
18. **世界领奖标记背景低分多匹配**：2026-12-28 22:10 战斗后在世界找领奖标记时，`training_mark`（阈值 0.54）在背景上出现多个 0.544–0.551 的弱匹配，上游 `hit()` 因非唯一直接抛 `NavigationError: 视觉目标存在多个匹配：training_mark`，任务在转视角寻找真正标记前就中止。worker 现在只把 `training_mark`、`training_mark_close`、`training_reward_side` 的「视觉目标存在多个匹配：<key>」异常降级为「该标记当前不可见」，让上游 `_reward_marker` 返回 `reward_scan` 并继续受限搜索（120/180 步上限不变）；不选中任何候选、不点击。其它模板的多匹配和其它异常照常抛出。真实失败帧验证：打补丁前抛异常，打补丁后返回 `reward_scan`（背向标记）；live 22:17 该轮战后转 1 步即点击领奖并在 22:19:54 核验 2x。

19. **培养目标缺料列表双向滚动**：2026-12-28 22:25、22:30 和 12-29 复查前，`sp.target_training` 报「当前可见材料中没有普通历练来源，跳过清体力」，但用户看到「护卫的刚韧」仍可打。根因是旧 `_read_choice` 在当前视口找不到候选时只向上滚 3 次；页面停在顶部时，下方的目标行永远不会被读到。worker 现改为 `_search_cultivation_choice`：先最多重读 3 次（等列表稳定），再上滚 3 次、下滚 6 次（每次滚后 OCR 重读）；仍只选 `training_options.SUPPORTED_CATEGORIES` 里当前可见缺料行的最靠上普通历练副本。跳过提示改为「已检查当前页及上下滚动位置」。2026-12-29 09:26:01 live 明确选中「护卫的刚韧（手法积累）」，随后 3 场 2x 全部核验、实扣 180（§6）。
20. **失败画面本地视觉兜底**：2026-12-29 接入。任务失败后、`sp.close` 前抓当前帧，交给独立 venv 的 Qwen3-VL-4B-Instruct（CUDA 4-bit）只读分析，生成结构化 `*.vision.json` 并把一行摘要追加到失败详情；模型不参与点击、移动、领奖或回执。离线必须设 `USE_HUB_KERNELS=NO`（Transformers 5.25+ 否则会从 HF 拉 `kernels-community/activation`，本机超时后报内核仓库信任错误；不要用 `trust_remote_code=True` 绕过）。自动修复 prompt 会列出 `*.vision.json`。真实 GPU 自测：加载约 13–15s、生成约 13s；加 screen 判定提示前，同一帧一次识别为 `world_hud`，另一次为 `other`/低置信度，加提示后复测为 `world_hud`（置信度仍为 0.0），摘要均说明世界 HUD 无弹窗；故只作辅助线索。`.vision.png` 可能含 UID，只留在 `.tools/flow-runs`，不提交或抄进文档。安装、环境变量与边界见 [vision-fallback.md](../vision-fallback.md)。

21. **历练领奖导航：边缘标记循环、确认窗口与远距离奖励**（2026-12-30，`scripts/sp_ok_worker.py`，回归测试 `backend/tests/test_sp_training_reward_wait.py`）：
    - **21:47 手动 `sp-daily` failed（`20261230-214701-dcadee1f`）**：选「凶手的执意（手法积累）」；第 1 场 2x/60 已回执核验，点结算页「再来一次」打第 2 场。21:50:44 领奖导航朝左 -550px 转 1800 后，连续 3 秒未确认可接受页面，报 `未确认目标指引或交互提示，停止移动`；约 1 秒后的视觉兜底截图实际是含 `H`/`Alt` 的可识别世界 HUD。修复：仅对 `reward=True`、原因正是该句、原 3 秒的领奖确认等待延长到 10 秒（有界、不发任何输入），其他等待与入口超时不变。
    - **22:00 定时 `sp-daily` 因循环人工停止（`20261230-220007-560ef8e9`，cancelled）**：第 1 场领奖导航在左侧 -568px 反复出现 `左转 200 → 标记丢失 → 反向回正右转 200 → 同样 -568px`（每秒一轮），是 12-28 反向补丁的周期，约 2 分钟会撞 180 步上限。修复：按 OK-SPA 上游 main 的 `training_flow._approach` 做法，在 `state.last_action == "scan"` 且出现左侧 `reward_left*` 时不再左转，而是继续向右 1800px 扫描（沿用 120 步搜索/180 步总转向上限）；同时移除旧的 `_approach_scan` 反向补丁。手动 run `20261230-221356-e8efc44b` 的日志中该保护触发 3 次（`扫描中看到左侧边缘标记，继续向右转动视角寻找`）后成功找到右侧标记并领奖。
    - **22:07 手动 `sp-daily` failed（`20261230-220731-0c9d2b88`）**：右扫保护生效（触发 17 次）并最终锁定右侧标记，但 18 步走路预算（每步 W 仅 0.12/0.22/0.36 秒）后仍距奖励点 15m、标记仍居中可见，报 `接近目标未完成，未继续移动`（`verified=0`、未扣体力）。失败画面的 15m 图标与 `training_mark` 模板一致，确认是真奖励点。修复：`_training_approach_reward_with_extra_walk` 仅在领奖导航、仅原错误为该句且新鲜帧仍确认 `reward_walk` 时追加预算，最多 3 轮×18 步（54 步）；其他页面/错误立即停止。该追加预算在 22:13 成功 run 中未被触发（未到 18 步即领奖），仅离线单测，待真正触发复跑。
    - **22:13–22:20 手动 `sp-daily` completed（`20261230-221356-e8efc44b`）**：`sp.start` completed；`sp.target_training` 选「凶手的执意（手法积累）」，3 场 2x，体力 182→122→62，实扣 180、`verified=3`、3 次回执核验、回到世界 HUD（第 2/3 场用结算页「再来一次」）；`AutoDailyTask` completed（地产普通收益 35,676/1,272 实领并核验、漫游、侦探行令 claimed）；`sp.close` completed。**不要改回旧的“遇丢失反向回正”补丁；不要在未确认领奖页/倍率页时盲走、盲点或重复领取。**

22. **红藤卡牌 WGC 取帧瞬时失败直接终止任务**（2027-01-01，`scripts/sp_ok_worker.py`，回归测试 `backend/tests/test_sp_cardgame_capture_retry.py`）：
    - 失败 run `20270101-095659-d0868f64`：09:56:59 启动，09:59 进入红藤；到 10:20:31 完成红蔷薇 14/14（`目标已核对 14/14 37500`、`通关，点结算`、`尝试领取奖励，行程 5`），10:20:45 `角色全通，切到下一个角色`（OCR `已通关 3/3`），10:20:49 选最高难度 I、10:20:50 开新局，10:20:59 核对 `1/12 150`；10:21:48 进行 `2/12` 并出牌，10:21:56.969 任务失败 `未捕获到游戏画面，已停止`。`AutoCardGameTask` 失败后视觉兜底识别为 `battle`（置信度 0.95、无弹窗），`sp.close` completed；平台最终 10:24:05 记录 failed。
    - 同时刻 OK-SPA 日志：`10:21:56,189 WARNING TaskExecutor windows_graphics:Native WGC session failed: GPU readback timed out after 250 ms (HRESULT 0x80004005). Retrying in 0.5s`。`ForegroundSession.screen()` 在 `task.next_frame()` 返回 None 时抛 `CardGameExit("未捕获到游戏画面，已停止")`；`CardGameRunner` 的 `_STOP_WORDS` 含「停止」，因此该异常被当成终止条件，不会进入普通的瞬时重试，几次 WGC 超时就能结束整局。
    - 修复：`_install_cardgame_policy()` 包装 `cg_adapter.CardSession.screen()`，经 `_retry_cardgame_screen` 仅对精确错误 `未捕获到游戏画面，已停止` 有界重试最多 18 秒（0.25 秒间隔，**不发输入**）；其它错误、任务停止、失去前台等条件仍原样抛出。成功后记录 `画面捕获暂时失败，等待重试` / `画面捕获已恢复`。不做无限等待，不改 WGC 底层、不改 `.tools`。
    - 离线验证：`backend/tests/test_sp_cardgame_capture_retry.py`（4 个用例，覆盖恢复、永久失败有界、其它错误不重试、首帧成功无日志）；另在 OK-SPA venv 用真实 `CardSession` 伪造首帧 `next_frame() -> None`、第二帧返回有效 1920×1080 帧，实际得到 `calls=2` 与两条重试日志。live run `20270101-110701-b20782fe` 在补丁加载后从 2/12 正常推进到 9/12；该轮未再出现 WGC 超时，**重试分支本身目前只有离线验证证据**。随后它在 9/12 因禁用按钮 `弃牌(0)` 的全屏 OCR 漏读卡住，人工停止（见第 23 项）。

23. **红藤卡牌禁用按钮计数漏读（9/12 卡死）**（2027-01-01，`scripts/sp_ok_worker.py`，回归测试 `backend/tests/test_sp_cardgame_button_ocr.py`）：
    - 现象：`20270101-110701-b20782fe` 从 2/12 续局到 9/12；11:17:09 点弃牌成功，手牌已换新、按钮变为禁用的 `弃牌(0)`，但全屏 OCR 没返回这条文字，`pilot.settle_action` 一直等 `discards == 0`，日志 `弃牌仍在等待结果，改为低频观察（不会重复弃牌）` 超过 60 秒，直到 11:21 人工停止。OK-SPA 的 ONNXPaddleOcr 对照：按钮裁剪 `(450,630)-(1500,760)` 读出 `弃牌(0)` 0.915 / `出牌(2)` 1.0，全屏 OCR 只读到 `出牌(2)`，没有 `弃牌(0)`。
    - 修复：worker 包装 `CardSession.ocr()`，经 `_append_cardgame_button_ocr` 仅对 1920×1080 战斗帧（已有 回合/出牌/弃牌/火漆 标记）且 `弃牌`/`出牌` 计数缺失时补读按钮条 `(450,630)-(1500,760)`，把结果还原到全屏坐标并追加；只在确实补到带数字的按钮文本时记录日志。其它 OCR 结果、`settle_action` 的计数确认与所有输入逻辑不变，不回退、不重复点击。
    - live：`20270101-112139-75c6b136` 从 9/12 续局，11:24:35/11:24:52 出现 `全屏 OCR 漏读按钮计数，按钮区补读：弃牌`，随后正常出牌；第 9/12 回合失败后脚本按 `失败，重新挑战` 开新局 1/12→2/12；11:26:49 人工停止（cancelled、sp.close completed）。

24. **无普通历练来源时改为资金筹集刷钱，并补齐资金筹集的 2x 回执/退出入口兼容**（2027-01-02，`scripts/sp_ok_worker.py`，回归测试 `backend/tests/test_sp_training_selection.py`、`backend/tests/test_sp_training_receipt.py`）：
    - 规则：先完全沿用 `_search_cultivation_choice` 的检查（当前页、上滚 3 次、下滚 6 次、受支持普通来源最靠上）；只有它返回空才由 `_cultivation_choice_or_money` 改为 `("资金筹集","日常筹备",True)`。可见普通来源不会被替换；若映射里没有资金筹集则抛显式错误、不进入副本。`flows/sp-daily.json` 只更新了 description，步骤顺序、`Until Stamina Runs Out`、`2x`、领奖开关和「不买体力」均未改。
    - 2x 回执：`20270102-165909-cb33da01` 17:01:45 触发兜底，17:01:56 记录 `stamina 120/240; planned 1 run(s), cost 60 (2x)`，17:05:52/17:05:55 已点奖励倍率与领取，17:06:10 失败截图已是领取后的双倍结果页；旧的 `training_double` 只查旧 ROI 与 599 槽，漏掉 x=747/894（旧 ROI 最大 0.4121、599 槽 0.1023，两个新位置 0.8859/0.8737）。修复为对 `_TRAINING_DOUBLE_BADGE_V2_ROIS` 的 599/747/894 逐槽探测，避免同屏多徽章触发多匹配；用该真实帧回放，`_augment_training_hit` 从 None 变为在第二槽返回 0.886。live `20270102-172433-86e6934a`：17:28:23 以 65/240 选资金筹集，17:30:13 记录 `receipt verified: 1 run(s), 60 stamina (2x)`（65→5），2x 回执确认已实跑通过。
    - 退出入口：同一 run 领奖后 17:30:13 点「退出历练」，17:30:29 报「退出结算后未确认回到世界主界面」partial；17:30:30 截图实际已是带 H 的大世界 HUD 与 `F 开启历练` 入口。上游识别器对这张真实帧在 `in_run=False` 时返回 `open_prompt`，而 `TrainingRunner` 只接受 `world`。worker 现包装 `TrainingFlow.exit_result`（`_sp_exit_entrance_patch`），仅将退出后的 `open_prompt`/`gate_walk` 归一化为 `world`，其它页面不变；已用真实帧分类和 venv 包装模拟验证，**尚未实跑复测**。
    - 边界：`20270102-170949-71cbafa1` 再次触发兜底（62/240、计划 1 场 2x/60），但战斗结束后未到领奖页，17:20:02 报 120 步未找到领奖标记；下一轮读到的体力为 65，表明该轮未扣、不计领奖回执。该失败不是选本错误，具体是否战斗未获胜尚未确认。`20270102-174529-7d0fe3e2` 最终全流程 completed（无普通来源→资金筹集→0 体力可负担→`AutoDailyTask` completed，`sp.close` completed）；全套 102 个 unittest 通过。**不要改回无来源时跳过，不要放宽 2x 徽章、领奖回执或入口退出的页面确认，也不要重复领奖。**

25. **战斗脚本自动切换操作模式：进入简化、退出经典**（2027-01-02，`scripts/sp_ok_worker.py`、`backend/app/services/flow_runner_worker.py`、`backend/tests/test_sp_battle_mode.py`）：
    - 要求与范围：会使用游戏简化战斗的平台脚本，进入前切到「简化模式」，退出后切回「经典模式」，不能让用户接手时仍是简化。`sp.target_training`、独立 `AutoTrainingTask` 前后都切；`sp.hotel` 由 Els 工具进入时切简化、平台在它结束后切经典；`AutoDailyTask` 只有其保存配置/步骤覆盖中的 `Run Auto Training` 生效为 true 且 `Read Only (No Claim)` 为 false 时才包装（当前保存为 false）。红藤卡牌是独立牌局，不使用简化/经典战斗，不在包装内。
    - 实现：worker 新增隐藏 OK-SPA 节点 `sp.battle_mode`（`SpBattleModeTask`，配置 `Battle Mode`）；平台 `SpSessionRuntime.run_step` 调用它。训练类任务前 `Battle Mode=简化模式`、后 `Battle Mode=经典模式`；旅馆只在结束后恢复。恢复失败时会把原本 completed 的父步骤降为 failed 并附原因；用户停止时清理使用独立 stop 标志，尽量仍执行退出恢复。隐藏模式步骤超时 150 秒；`SpBattleModeTask` 失败不走 180 秒本地视觉兜底，避免清理步骤被拖到父超时。
    - 实际 UI（1920×1080，客户端 1.0.0.36）：世界/待办事项·历练页面按 Esc 到主菜单 → 点右上齿轮 `(1562,327)` → 设置页点战斗标签 `(1212,64)` → 展开「操作模式」行下拉 → 点「经典模式」/「简化模式」→ 点右上 X `(1846,62)` 关设置 → 菜单按 Esc 回大世界。**本机 twin 输入在设置页按 Esc 没有关闭设置，右上 X 可稳定关闭**；训练 0 场可能停在「待办事项 → 历练」，模式任务先 Esc 回主菜单再进设置。模式任务只在确认「操作模式」与目标值后返回成功，设置页/操作模式行/下拉选项都按 OCR 定位，不修改辅助化解、进攻辅助等其它设置。
    - 验证过程：单节点 `20270102-180914-919ec501` 确认经典、`20270102-181027-4446cb35` 切简化、`20270102-181234-d850daf6` 切回经典均 completed。训练包装 `20270102-182154-12813b37`（18:21:54–18:25:05）completed：前切简化 → 0 体力训练停在历练列表 → 后切经典并回世界，步骤详情带「战斗操作模式：已切回经典模式」。完整每日 `20270102-182559-12cfd368` 的 `sp.target_training` 同样 completed 并切回经典，但随后 `AutoDailyTask` 在城市地产回执超时（既有不稳定项）failed、漫游随之打不开，`sp.close` completed，整条流程未全绿；本次没有证据表明该地产失败由模式切换导致。首次包装尝试 `20270102-181400-6471ca4d` 因未识别训练列表页而清理失败，且失败后的 180 秒 VLM 让隐藏步骤超过 90 秒超时；已按上条修复（训练面板识别、模式任务跳过 VLM、150 秒超时）。
    - 尚未覆盖的实跑：本轮体力不足，没有在一次实际 2x 战斗期间验证包装；旅馆的「工具切简化 → 平台恢复经典」逻辑已用单节点实跑与包装单测覆盖，未在改动后重跑一整局旅馆。下一次有体力的每日运行应继续核对真正的战斗与最终经典状态；不要删除或绕过退出恢复逻辑。全套 102 个 unittest 通过。

## 6. 本机实跑证据（`.tools/flow-runs`，不提交）

- `20261220-194301-79cf44c1`：城市地产实际领取成功并返回；后续 pass/plan 因模板识别失败被禁用。
- `20261220-194659-ee0bc132`：稳定每日流程全完成（当轮地产在冷却中自动跳过）。
- `20261220-220243-1e67e5c3`：红藤全流程首跑；发现并处理变暗提示后，正常出牌。
- `20261220-221322-b9216da0`：红藤 `Claim Rewards=true`；22:19 领取奖励提示出现并尝试领取，后续继续自动对新一局出牌。
- `20261220-231602-d2575a35`：`sp.target_training` dry-run，选到实战锻炼/日常筹备，未消耗体力。
- `20261220-231628-c74d9703`：真实单步，成功交给 `AutoTrainingTask` 并在体力不足时 `completed`（0 场、0 消耗）。
- `20261220-231724-0dce82b5`、`20261220-232750-f4af373b`：新每日流程全流程；`sp.start`、`sp.target_training`、`sp.close` 均 completed，但 `AutoDailyTask` 在两轮中均因城市地产阶段 60 秒 MENU 不可读而 failed（城中漫游仍 completed）。新节点在每日流程中确实执行，但整条流程未全绿。
- `20261220-233318-534ff646`：在登录完成并等待约 15 秒后只跑 `AutoDailyTask`；城市地产实际领取并核对成功（余额 `363,543/155,532 → 376,768/155,988`，冷却 04:58），但之后 60 秒 HOME 不可读，任务仍报 partial；同一 Flow 的 `sp.target_training` 继续 completed。地产的超时是既有流程/界面识别问题，与本节点无代码依赖，尚需另行处理。
- `20261221-090750-9e1180ef`：12-21 第一次全流程。`sp.start`、`AutoDailyTask`（地产 `33,421 / 1,152` 实领并返回、漫游领取）、`sp.close` 完成；`sp.target_training` 选实战锻炼并打进战斗，战后按 F 后 10 秒未识别到奖励倍率页，failed、0 体力扣除。
- `20261221-091319-97fb1e47`：12-21 第二次全流程，**全部步骤 completed**。`AutoDailyTask` 地产 `290 / 10` 实领并返回（余额 `410,189 / 157,140 → 410,479 / 157,150`，冷却 04:59），漫游 nothing_ready；`sp.target_training` 从 103/240 开始，连续 3 场 1x、每场核验扣除 30、共 90 体力，前两场后用「再来一次」，最后回到世界 HUD；`sp.close` 完成。
- `20261221-220012-0a1cad9d`：平台定时计划 `sp-daily-2200` **首次触发**（22:00:12），计划里确认 `Claim Pass Rewards=true`、`Claim Stage Plan Rewards=false`。`sp.start`、`sp.close` completed；`AutoDailyTask` failed：城市地产再次 `No readable MENU page for 60s`，同一轮 `城中漫游=completed`、`Detective Pass rewards=completed`、`Sections: roam=complete, pass=nothing_ready`（两个 pass tab 都没有红点，未实际点击一键收取）；`sp.target_training` completed，但当前可见材料没有普通历练来源，跳过、0 消耗。
- `20261222-220010-20c6d224`：`sp.start` 两次失败，错误截图显示停在手机号+验证码登录页；没有走到月卡页。`sp.target_training`、`AutoDailyTask` skipped，`sp.close` completed。
- `20261223-220012-1a6efa9c`：`sp.start` completed；`sp.target_training` 选「凶手的执意（手法积累）」，体力 141/240、计划 1 场 `2x`/60 体力；实际只在开头发了 Q/普攻/E 等输入，随后约 300 秒超时。`%TEMP%\mga_sp_training_failure.png` 显示停在「模式切换 / 是否开启辅助化解？」的「取消 / 确认」框；`verified=0`、`stamina spent=0`、未核验回执。`AutoDailyTask` 因前一步 `on_error=stop` skipped，`sp.close` completed。12-24 已按 §5 第 7 项加入确认框补丁。
- `20261224-220014-45a94356`：`sp.start` 两轮都在游戏更新后的「提示／更新已完成，请重新启动游戏」确认页超时；`sp.target_training` 与 `AutoDailyTask` skipped，`sp.close` completed。原因是更新提示的 OCR match 用了需要完整文本框相等的短词，整句未命中；12-24 22:55 已改为正则匹配，待复跑。
- `20261224-230154-167abf78`：用户手动启动；`sp.start` 第 1 次 23:07:32 看到 `H, Alt, 功能轮盘` 并进入 8 秒宽限，之后 OCR 只读到 `H`，宽限连续重置，至 23:12:42 两次重试都超时；目标与日常 skipped，关闭 completed。
- `20261224-231402-6c108a6b`：修正 HUD 标记后手动重跑。23:15:39 只在 OCR 中看到 `H`，`sp.start` 仍于 23:15:50 completed。`sp.target_training` 选「实战锻炼（日常筹备）」，116/240 体力、计划 1 场 2x/60；战斗输入从 23:16:32 到 23:16:37，23:16:52 起转去领奖导航，反复只读到「仅见无距离读数的背向标记」和左侧 -684/-688px，转 1800px 超过 180 步，23:21:19 failed：`历练领奖视角调整超过 180 步仍未确认交互提示，停止操作`。回执未核验、报告 stamina spent=0；目标/日常 skipped，关闭 completed。日志没有「辅助化解」确认框记录。
- `20261224-232538-7a9dcb44`：HUD 修复后的首次完整成功。`sp.start` completed（OCR 读 `H, Alt`）；`sp.target_training` 选「实战锻炼（日常筹备）」，118/240、1 场 `2x`，实扣 60、回执已核验、回到世界 HUD；`AutoDailyTask` completed（城市地产实领、城中漫游实领、侦探行令 `pass=nothing_ready`）；`sp.close` completed。
- `20261224-233034-b04ad72c`、`20261224-233400-f5af2600`：继续连续两轮全流程 completed。两轮 OCR 都读到 `H, Alt, 功能轮盘`；`sp.target_training` 选「英雄的道路（手法积累）」，确认体力 58 不足以开展 60 的 2x 一场，安全 `completed`、0 消耗；`AutoDailyTask` completed（第二轮地产 cooldown 01:18 skipped；第三轮地产实领 1,424/58，漫游和侦探行令 completed）；`sp.close` completed。
- `20261225-091857-7c74c507`：新一天实跑。`sp.start` completed，**小月卡首次实际处理成功**：09:20:45 点击「点击领取」(959,849)，09:20:50 点击「点击空白区域关闭」(960,848)，09:20:53 看到主界面，09:21:03 确认。`sp.target_training` 选「英雄的道路（手法积累）」，157/240 开始，`2x` 连续 2 场（09:22:26 与 09:23:07 各核验 60），共 120，验证后 37；回世界 HUD。`AutoDailyTask` failed partial：城市地产普通收益 118,530/4,694 已到账核验、余额 396,430/361,338 → 514,964/366,032，但之后 `No readable HOME page for 60s`，返回主界面未确认；随后 `城中漫游` 在待办事项面板打不开而 failed、未领取；`侦探行令` completed，09:24:58 实际点击「纪事」一键收取，`pass=claimed`，receipt confirmed。`sp.close` completed。没有辅助化解确认框记录。
- `20261225-093832-7a35fb4c`：验证地产 HOME 修复。`sp.start` completed；`sp.target_training` 因 58→37 体力不足 60 安全跳过。`AutoDailyTask` failed partial：城市地产实领 3,562/138（余额 513,604/366,032 → 517,169/366,170）并 **Returned to the main screen**；城中漫游 completed（实领登录游戏任务与 20 点档）；侦探行令 failed：`The game menu did not show the target entry`，诊断为菜单开场动画期间连续重按 Esc。
- `20261225-095218-2c7a1fee`：加入 `_menu` 耐心等待后的完整成功。`sp.start` completed；`sp.target_training` 无足够体力（37）安全跳过；`AutoDailyTask` **completed**：城市地产实领 2,660/110（余额 516,049/366,170 → 518,712/366,280）并 Returned to the main screen；城中漫游、侦探行令均 completed/nothing_ready；菜单等待后成功进入侦探行令；`sp.close` completed。
- `20261225-094309-41f40e43`：环境异常记录。重连前 twin 的 foreground_process 为空，游戏启动后 SetForegroundWindow 被拒绝，`sp.start` 两轮均超时（无 OCR 点击输入）；重新连接 RDP host 并点桌面恢复 explorer 前台后，09:52 重跑完成。不是业务步骤失败。
- `20261225-220004-5f179633`：22:00 定时触发。`sp.start` completed；`sp.target_training` 选「英雄的道路（手法积累）」，163/240 体力、计划 1 场 2x/60；快速移动后在入口提示按 F，但 5 秒未进入难度页（22:02:33 截图仍在 `F 开启历练`），failed：`未确认最高已解锁难度或标价`，verified=0、stamina spent=0；日常 skipped，关闭 completed。
- `20261226-001042-1919feb1`：F 提示重试补丁后的重跑。`sp.start` completed；`sp.target_training` **completed**：连续 3 场 2x 每场 60，185→125→65→5 共 180，回执全部核验、回世界 HUD。`AutoDailyTask` failed：首个 Esc 未打开 MENU（`No readable MENU page for 60s`，地产 timeout）；但漫游 completed（实领消耗 150 体力任务与 60 点档，100 点档早已领），侦探行令 claimed（**纪事、行录**都一键收取），returned HUD；sp.close completed。
- `20261226-001720-40cba2aa`：增加 HOME→MENU 的 Esc 重试后的全流程成功。`sp.start` completed；`sp.target_training` 因体力不足 60 安全跳过；`AutoDailyTask` completed：00:19 首个 Esc 3.7 秒未生效后补 Esc 成功打开菜单，城市地产实领 174,730/6,920（余额 449,512/366,280 → 624,245/373,200）并 `Returned to the main screen`，漫游 completed（100 点档已领），侦探行令 completed/nothing_ready；`sp.close` completed。
- `20261226-003234-7cc7b8bc`（**00:34 人工只读巡检**，仅 `sp.start` 后截图，未点任何领取）：主界面红点只见「城中大事」「邮件」「地产」，`阶段计划` 无红点。① **邮件**：12/1000；当前打开「部分角色问题修复补偿」有 100 金币附件和「领取」按钮，列表条目带红点，底部有「领取全部」，未领取。② **城中大事 → 十四日推演**：第 11 天显示「待领取」红点（第 8–10 天已领取），永久有效；未领取。③ **地产**：00:19 已实领后，00:34 主界面又出现红点（收益持续累积）。④ **城中漫游**：左侧 20/40/60/80/100 档都打勾（总 130 点）；任务行仍是未完成：送1份礼物 0/1、通关1次希尔伯特旅馆 0/1、获取3个采集物 0/3、累计消耗10点空闲行程 0/10、使用任意1个消耗品 0/1、揭发并击败敌人1次 0/1（均显示前往/进行中，无「领取」）；没有漏领的档位奖励。⑤ **历练**：体力 9/240；培养目标里英雄的道路 30、告别与焚毁 60（周剩余收取 2/3）。⑥ **希尔伯特旅馆**：每周积分 2000/3000。⑦ **假想实验**：头脑风暴 0/7（星数0/21，剩16天3小时）；长期课题 8/10（星数24/50）。⑧ **作战范式 → 基础训练**：5 个教学条目仍显示「前往」，每个奖励10；不属于每日流程。⑨ **委托**：全部委托为「暂无委托」。⑩ **万能事务**：有咖啡工坊/皇家骑士竞技赛/红藤秘弈/侦破高危人员入口；只打开到咖啡工坊地图优惠页，未进入营业界面确认营业机会。
- `20261226-220006-d6947076`：22:00 定时 run failed。`sp.start` completed（22:01:31）；`sp.target_training` 选「英雄的道路（手法积累）」，163/240 体力、计划 1 场 2x/60；第一场胜利后核验领奖，22:02:35 `receipt verified: 1 run(s), 60 stamina`、显示 103/240；用结算页「再来一次」开第二场并实际进入战斗，22:02:53 起在领奖导航先 `未看到可交互的领奖标记，仅见无距离读数的背向标记，向右转动视角寻找`，再 `领奖目标在左侧，偏差 -636px ... 1800 像素`，两者一秒左右交替，直到 22:05:41 报 `历练领奖视角调整超过 180 步仍未确认交互提示，停止操作`。`verified=1/spent=60`，第二场未计核验；22:26 再进游戏时体力 107/240，说明失败的第二场未实际扣体力。`AutoDailyTask` 因 `on_error=stop` skipped；`sp.close` completed。失败截图 `%TEMP%\mga_sp_training_failure.png` 为世界 HUD、无交互提示。
- `20261226-222416-412e0806`：加入领奖越界反退补丁后的手动全流程，**completed**。`sp.start` completed；`sp.target_training` 在 107/240 体力、计划 1 场 2x 下完成 1 场，实扣 60、回执核验、回世界 HUD；`AutoDailyTask` completed：城市地产实领（普通收益 118,436/4,232、余额 59,420/379,586 → 177,857/383,818，一列 +1 按配置接受），城中漫游领取 80 点档并完成任务奖励，侦探行令没有可领项；`sp.close` completed。此轮从初始 `reward_scan` 直接找到右侧目标，日志没有「保留转向记忆/反向小幅回正」，**没有触发新补丁的越界分支**；只确认补丁安装后正常路径仍能全流程通过。
- `20261227-121749-305a09d3`：手动全流程 `AutoDailyTask` failed partial：地产、漫游完成（实领漫游登录游戏任务和 20 点档），侦探行令点击「纪事」一键收取后约 5 秒报 `reward state did not refresh; not clicking again.`（`pass=failed`），随后回世界 HUD；`sp.start`/`sp.target_training`/`sp.close` completed。
- `20261227-220018-45bcafec`：22:00 定时 `sp-daily` failed：`sp.start` completed；`sp.target_training` 选实战锻炼（日常筹备）1 场 2x、实扣 60、回执核验并回世界 HUD；`AutoDailyTask` failed partial——城市地产普通收益实领并核验余额/冷却、返回主界面，城中漫游 completed（100 点档已领，任务行领取 1 个），侦探行令点击「纪事」一键收取后约 5 秒报 `reward state did not refresh; not clicking again.`（`pass=failed`）；`sp.close` completed。失败截图停在返回后的世界 HUD。
- `20261228-215913-803fb4ae`（**本次用户截图的失败**）：21:59 `sp-daily` manual；`sp.start` completed；`sp.target_training` 纯化实验（潜质探索）在实际出现「历练成功/获得」2x 结果页（两排奖励、3 个「双倍」徽章）后仍等不到结算确认，14 秒后 failed：`Training settlement was not confirmed after the claim click; no retry is allowed.`；平台记录 `verified=0/spent=0`，`AutoDailyTask` skipped、`sp.close` completed。22:06 重启后 22:08 读到体力 181/240（本轮计划时为 240；22:08 失败局未到领奖，22:14 读数为 182），说明 21:59 的领奖实际扣了 60。根因是该结果页「双倍」徽章下移约 83px，旧 ROI 漏判（§5 第 16 项）。
- `20261228-220841-421e1649`：`sp.start` completed；`sp.target_training` 战后在世界领奖导航时，`training_mark` 背景弱匹配多个，抛 `视觉目标存在多个匹配：training_mark`（failed、0 消耗）；`AutoDailyTask` skipped、`sp.close` completed。失败截图世界 HUD 上可见背向领奖标记（§5 第 18 项）。
- `20261228-221248-694d847f`：`sp.start` completed；`sp.target_training` 快速移动后 32 秒报 `快速移动后未确认历练入口`（failed、0 消耗）。截图已在入口「纯化实验/潜质探索」，但 OCR 多读到距离 `4m`，上游严格两行比较失败（§5 第 17 项）。
- `20261228-221718-2351a2d4`：三处训练补丁后的实跑。`sp.start` completed；入口与领奖标记修复生效；`sp.target_training` 清纯化实验首场 22:19:54 `receipt verified: 1 run(s), 60 stamina (2x)`（182→122），随后用结果页「再来一次」打第二场；第二场战后转向触发既有越界反转补丁的连续反转循环（左右 200px 交替）直到 180 步，failed/partial（`verified=1/spent=60`、回世界 HUD=no）；`AutoDailyTask` skipped、`sp.close` completed。这是 2x 徽章兼容补丁的 live 验证局（§5 第 14/16 项）。
- `20261228-222347-6f357be2`：`sp.start` completed；`sp.target_training` completed（培养目标已无普通历练来源，跳过、0 消耗）；`AutoDailyTask` failed：22:26 点击地产领取后 10 秒回执窗口内未确认（收益 325,619→325,627 仅为自然增长、余额 266,675/398,718 未变），城中漫游随后因页面状态打不开 failed，侦探行令 `pass=claimed`（纪事/行录实领，延迟「已获得」提示补丁生效）；`sp.close` completed。22:29 下一局开盘看到地产待领取已重置并重新累积为 1,143、余额读数变为 591,902/410,348，说明上次点击后来到账、显示/回执晚于当次 10 秒窗口；具体数值以游戏实际显示为准。
- `20261228-222904-433246ac`：**2026-12-28 全流程 completed**（22:29:04–22:32:09）。`sp.start` completed；`sp.target_training` completed（培养目标已达成，跳过、0 消耗）；`AutoDailyTask` completed——城市地产普通收益 1,150/42 实领并核验（余额 591,902/410,348 → 593,052/410,390、冷却 04:58、返回主界面），城中漫游实领完成任务与 40 点档，侦探行令 completed（nothing_ready）；`sp.close` completed。
- 旧调研/参考资料：[research/白银之城自动化调研-2026-12-17.md](../../research/白银之城自动化调研-2026-12-17.md)、[research/大世界自动采集方案调研-2026-12-17.md](../../research/大世界自动采集方案调研-2026-12-17.md)。这些是外部工具调研，不是当前平台的实现记录。
- 大世界采集/打怪素材自动化（2026-12-21 复核）：[research/白银之城大世界采集与打怪素材自动化-2026-12-21.md](../../research/白银之城大世界采集与打怪素材自动化-2026-12-21.md)。结论是暂未发现纯视觉的现成全自动方案；现有公开零件是 ok-sp 巡游路线、Aura collection-atlas、小地图定位/开战后自动战斗，具体注入类只作风险记录。

- `20261229-092259-00169bfd`：**2026-12-29 每日流程 completed**（09:22:59–09:30:27）。`sp.start` completed（处理小月卡后确认主界面）；`sp.target_training` 通过新的双向滚动选中「护卫的刚韧（手法积累）」，3 场 2x、实扣 180、`verified=3`、回世界 HUD；`AutoDailyTask` completed——城市地产普通收益 147,353/5,262 实领并核验（余额 540,412/410,390 → 687,765/415,652、冷却 04:58、返回主界面），城中漫游，侦探行令 claimed（returned HUD）；`sp.close` completed。
- 2026-12-29 视觉兜底自测（不操作游戏）：一张 1920×1080 真实训练失败帧经本地 Qwen3-VL-4B 4-bit GPU 分析；worker 钩子保留了原失败详情并写出 `.vision.json/.vision.png`，加载约 13s、生成约 13s。加 screen 判定提示前，同帧两次输出 `screen` 分别为 `world_hud` 和 `other`（置信度 0），加提示后复测为 `world_hud`（置信度仍 0）；摘要均正确描述为世界 HUD 无弹窗。只作辅助线索，详见 [vision-fallback.md](../vision-fallback.md)。
- `20261230-194026-737b24b9`：红藤 failed。`sp.start` completed；红藤尽头 18/24 画面为 `我方 23732 / 对方 120000`，但日志读成 `0 / 20000` 并预测 25128，随后 6 次 `分数异常（我方>=对方但没出胜利画面）` 后失败、`sp.close` completed。视觉兜底识别为 `battle`（置信度 0.95，无弹窗）；本地证据只保留在 `.tools/flow-runs`，不提交截图。次轮确认根因：`OPP_BOX` 裁掉首位「1」。
- `20261230-195712-8c5e6c4b`：入口 Esc 重试后 `sp.start` 19:59:03 completed（修复前 19:49/19:57 两次均卡在未找到「城中动向」）；`AutoCardGameTask` 仍复现 `分数异常`，20:03:46 failed、`sp.close` completed。视觉兜底再次触发（`battle`、无弹窗）。
- `20261230-200408-c67bc685`：目标分框修复后的 live：`目标已核对 18/24 120000` → 18–21 回合连续出牌/商店并 `胜利`，出现 `通关，点结算`、`尝试领取奖励，行程 140`；但因成功页「跳过并退出」未匹配成「跳过」，被误判失败、领奖后 `点 重新挑战` 并开始 `1/14` 新局（说明此前角色切换被该循环阻断）。20:18 手动停止，`cancelled`、`sp.close` completed。
- `20261230-201909-7b7a3eff`：结算页兼容修复后的 live：20:35:22 与 20:49:15 均 `点 退出` 回到角色页（不再 `重新挑战`）；20:49:42 角色页 OCR 为 `红蔷薇|…|挑战|已通关8/8`，但当时完成正则仍只认 3/3，故继续 `点挑战`。20:50 停止以应用完成判定修复；该 run 被取消、`sp.close` completed。
- `20261230-205049-6dd76852`：**★ 红藤角色切换 live 验证**（20:50:49–21:06:55，手动停止验证已达成，`AutoCardGameTask cancelled`、`sp.close completed`）。`sp.start` completed；20:52:50 `角色全通，切到下一个角色`（红蔷薇 OCR `已通关8/8`），切到 `02 阿芙`（`已通关 0/3`）。首次切换时因先前中断遗留红蔷薇未完成对局，阿芙点「挑战」被「当前对局未完成」挡住；暂停后人工切回红蔷薇→「挑战」→「继续游戏」打完该局（`跳过领奖`，行程 2/300、消耗 5）。21:06:11 第二次 `角色全通，切到下一个角色`；21:06:14 `选择最高可用难度 I`、21:06:15 `开新局`、21:06:24 `目标已核对 1/12 150` 并出牌、21:06:42 `胜利 1/12`。证明完成角色后会切到下一角色并继续推关；中断后留在下一角色的未完成对局需按上文边界处理。

- `20261230-214701-dcadee1f`：手动 `sp-daily` failed（21:47:01–21:53:09）。`sp.start` completed；`sp.target_training` 选「凶手的执意（手法积累）」，第 1 场 2x/60 已核验并点「再来一次」打第 2 场；21:50:44 领奖导航朝左 -550px 转 1800 后连续 3 秒 `未确认目标指引或交互提示，停止移动`，任务 partial（`verified=1`、`spent=60`），`AutoDailyTask` skipped、`sp.close` completed。失败截图（视觉兜底 `world_hud`、无弹窗）显示可识别的世界 HUD。对应修复见 §5 第 21 项（10 秒领奖确认窗口）。
- `20261230-220007-560ef8e9`：22:00 定时 `sp-daily`（`schedule:白银之城每日流程（22:00）`）在 22:01:47 进入训练（179/240）后，第 1 场领奖导航在 -568px 形成 `左转 200 → 丢失 → 反向右 200 → 同帧` 每秒循环；22:04:37 人工写入 `run.stop`，22:04:48 `cancelled`、`sp.close` completed。该 run 证实旧反向补丁导致的循环；修复见 §5 第 21 项（右扫保护）。
- `20261230-220731-0c9d2b88`：手动 `sp-daily` failed（22:07:31–22:13:04）。`sp.start` completed；`sp.target_training` 选「凶手的执意（手法积累）」，181/240、计划第 1 场 60（2x）；右扫保护触发 17 次并锁定 `training_mark` 真奖励标记（失败截图标注 15m），但走满 18 步仍未到交互点，报 `接近目标未完成，未继续移动`（`failed`、`verified=0`、`spent=0`）；`AutoTrainingTask`/`AutoDailyTask` skipped、`sp.close` completed。对应修复见 §5 第 21 项（追加走路预算，仅离线单测）。
- `20261230-221356-e8efc44b`：**★ 2026-12-30 手动 `sp-daily` completed（22:13:56–22:20:11）**。`sp.start` completed；`sp.target_training` 选「凶手的执意（手法积累）」，3 场 2x，体力 182→122→62，实扣 180、`verified=3`、3 次回执核验、回到世界 HUD（第 2/3 场通过结算页「再来一次」）；右扫保护在训练日志触发 3 次后成功找到右侧标记；`AutoDailyTask` completed——城市地产普通收益 35,676/1,272 实领并核验（余额 970,332/729,854 → 1,006,010/731,126，返回主界面）、城中漫游、侦探行令 claimed；`sp.close` completed。10 秒确认窗口与追加走路预算本轮未触发。

- `20270101-095659-d0868f64`：手动 `sp-cardgame` failed（09:56:59 启动，任务 10:21:56 失败，平台 10:24:05 记录 failed）。`sp.start` completed；红蔷薇 14/14 通关（`目标已核对 14/14 37500`、`通关，点结算`、`尝试领取奖励，行程 5`），10:20:45 `角色全通，切到下一个角色`（OCR `已通关3/3`），10:20:49 选最高可用难度 I、10:20:50 开新局、10:20:59 `目标已核对 1/12 150`，推进到 2/12；10:21:48 出牌后 10:21:56.969 报 `未捕获到游戏画面，已停止`。OK-SPA 10:21:56.189 记录 `Native WGC session failed: GPU readback timed out after 250 ms (HRESULT 0x80004005). Retrying in 0.5s`；视觉兜底 `battle`（0.95、无弹窗），`sp.close` completed。对应修复见 §5 第 22 项。
- `20270101-110701-b20782fe`：补丁后的受控实跑（11:07:01–11:21:24，人工停止 cancelled）。`sp.start` completed；`AutoCardGameTask` 11:09:30 `继续未完成的红藤对局`，从 2/12 正常推进到 3/12、4/12、6/12、7/12、8/12、9/12；本轮未再出现 WGC 超时（取帧重试分支未触发）。11:17:09 在 9/12 弃牌成功、按钮变为禁用的 `弃牌(0)`，但全屏 OCR 漏读该行，`弃牌仍在等待结果` 超过 60 秒无进展；11:21 人工停止，`sp.close` completed。对应修复见 §5 第 23 项。
- `20270101-112139-75c6b136`：同时包含取帧重试与按钮 OCR 补读的受控实跑（11:21:39–11:26:49，验证达成后人工停止 cancelled）。`sp.start` completed；`AutoCardGameTask` 11:23:50 `继续未完成的红藤对局`，从 9/12 续局；11:24:35、11:24:52 触发 `全屏 OCR 漏读按钮计数，按钮区补读：弃牌` 后正常出牌（`出弃 4 0` 等）；第 9/12 回合失败后按 `失败，重新挑战` 正确开新局，`1/12`→`2/12` 继续出牌；11:26:49 人工停止，`sp.close` completed。本轮未触发 WGC 取帧重试（该分支目前只有离线验证证据）。
- `20270102-165909-cb33da01`：每日流程在培养目标无普通来源时按新规则触发兜底，17:01:45 记录选择「资金筹集」（日常筹备），17:01:56 以 120/240、计划 1 场 2x/60 进入；17:02–17:05 完成战斗并实际领取 2x，17:06:10 失败截图显示「历练成功/获得」及双倍徽章。平台 failed 是因为旧 `training_double` 只探测 599 槽，漏掉此页 x=747/894 的徽章，报 `Training settlement was not confirmed after the claim click`；`sp.close` completed，AutoDailyTask skipped。本轮实扣 60（下一轮读为 62）。
- `20270102-170949-71cbafa1`：再次触发兜底，17:13:16 以 62/240、计划 1 场 2x/60 进入资金筹集；17:16:23 后战斗结束但没有到达领奖页，17:17:03–17:20:02 向右搜索 120 步未找到领奖标记而 failed。下一轮读到 65，说明该轮未扣体力、不计领奖回执；具体失败原因尚未确认。`sp.close` completed、AutoDailyTask skipped。
- `20270102-172433-86e6934a`：再次兜底进入资金筹集（65/240、1 场 2x/60）；17:30:13 记录 `receipt verified: 1 run(s), 60 stamina (2x)`（65→5），2x 回执确认通过。17:30:13 点击「退出历练」后停在带 H 的世界 HUD 与 `F 开启历练` 入口；旧退出判定只接受 `world`、识别为 `open_prompt`，17:30:29 报退出未确认而 partial。该真实帧确认本机识别器在 `in_run=False` 时返回 `open_prompt`；新包装已按世界 HUD 接受，尚未实跑复测。`sp.close` completed、AutoDailyTask skipped。
- `20270102-174529-7d0fe3e2`：**每日流程全流程 completed**（17:45:29–17:51:42）。`sp.start` completed；`sp.target_training` 再次在无普通来源时选择资金筹集，当前体力不足以支付下一场，0 场/0 消耗并 completed；`AutoDailyTask` completed（城市地产实领并返回、城中漫游、侦探行令）；`sp.close` completed。该轮用当前低体力状态验证了兜底、后续日常和收尾，未覆盖 2x 回执/退出分支。
- `20270102-180914-919ec501`：单节点 `sp.battle_mode`（经典）18:09:14–18:10:01 completed；设置页打开、识别、关闭并回世界路径通过（当时已是经典模式）。
- `20270102-181027-4446cb35`：单节点 `sp.battle_mode`（简化）18:10:27–18:11:55 completed；实际从经典切到简化，确认后回世界。
- `20270102-181234-d850daf6`：单节点 `sp.battle_mode`（经典）18:12:34–18:13:43 completed；实际从简化切回经典，确认后回世界。
- `20270102-181400-6471ca4d`：训练包装首次验证 failed（18:14:00–18:18:38）。训练前简化模式步骤 18:15:16 completed；训练 0 场后在 18:16:56 停在待办事项→历练；收尾把该页当未知页、35 秒后失败，失败后自动视觉诊断又持续 180 秒，隐藏步骤最终 90 秒超时，游戏留在简化模式。对应修复：识别训练面板并 Esc 回主菜单、`SpBattleModeTask` 失败不再跑 VLM、隐藏步骤超时 150 秒。
- `20270102-182154-12813b37`：训练包装 completed（18:21:54–18:25:05）。训练前简化步骤 18:22:26 completed；`sp.target_training` 18:22:27–18:24:09 completed（无普通来源→资金筹集，0 场/0 消耗）；收尾从训练列表 Esc 回菜单、打开设置并切经典，18:25:04 completed；步骤详情追加「战斗操作模式：已切回经典模式」。
- `20270102-182559-12cfd368`：完整每日流程回归 failed（18:25:59–18:35:20）。`sp.start` completed；`sp.target_training` 完成前后简化/经典切换并 completed（0 场），模式已回退经典；`AutoDailyTask` 在既有城市地产回执超时（随后漫游打不开）failed；`sp.close` completed。模式切换本身通过，整条流程未全绿；未发现证据表明地产失败由模式切换导致。

## 7. 网上清体力方案（2026-12-20 复核）

| 项目 | 相关能力 | 选本方式 |
|---|---|---|
| [Els00Qan/ok-sp](https://github.com/Els00Qan/ok-sp) | 每日任务「按预算清体力」：可选分类/副本、单双倍、按余额算份数、默认最多 210 点；有补充活跃度、一键派遣、计划任务/队列 | **手动预选副本** |
| [Xicheng-Z/ok-sp](https://github.com/Xicheng-Z/ok-sp) | 一键日常可选历练；独立自动历练；单倍 30/双倍 60，预算与预留精力、最高已解锁难度 | **手动预选副本** |
| [yiboTvT/ok-spa](https://github.com/yiboTvT/ok-spa) | `AutoTrainingTask`；刷到体力不足/固定次数/倍率 | **手动预选分类和副本** |
| [Gloaming02/silverpalace-auto](https://github.com/Gloaming02/silverpalace-auto) | 只有咖啡工坊、红藤卡牌 | 不涉及 |

结论：公开可查项目中有较完整的「预算制清体力」执行方案。**12-17 时未找到按培养目标的实现；12-21 复核发现 [Els00Qan/ok-sp](https://github.com/Els00Qan/ok-sp) v0.2.15 已加入本地的「培养目标/图鉴材料」规划**：在助手内选择角色、读取/填写目标库存与单份保底，普通本按缺口÷保底向上取整，周本每周共享 3 次；背包库存可以用 OCR 扫描，但材料目标仍需在助手内绑定/确认，**不是读取游戏内「培养还需获取资源」页面**。我们的 `sp.target_training` 是直接读游戏目标页的缺料→来源列表，仍是不同路线。本次实机也确认游戏自己的页面已经给出「缺料 → 来源 → 前往」。

### 按培养目标 / 缺料清体力：实现状态与待验证项

已实现并接入每日流程（2026-12-20）：`sp.target_training` 读取当前培养目标缺料页，选第一个可见的普通历练副本，交给 `AutoTrainingTask` 按当前 Flow 的领奖倍率（2026-12-22 上午用户改为 `2x`）一直跑到不足以支付下一场。每日流程本身没有时间判断——流程何时触发，就在何时消耗当时剩余体力；当前的触发时间由平台定时计划 `sp-daily-2200` 设为每天 22:00。

仍然需要决定/验证：

- **已确认**：缺料页每个来源行有「前往」；历练行打开地图并显示消耗精力（30/60）。自动选本只从 `training_options.SUPPORTED_CATEGORIES` 的普通副本名单里选，并排除带周限制的 `重案回顾`；因此也会跳过「于采集区获取」「大世界击败…获取」等非体力来源。
- 当前按可见行从上到下选第一个；是否要按缺口、来源类型或优先级重排还没定。是否把「仅显示当前危情等级所需材料」开关作为预算边界也还没定；目前**沿用玩家留在该开关上的状态**，自动任务不会改它。
- 已按用户要求设置 22:00 的每日定时计划（`after_action=disconnect`）；是否太晚（可能已溢出）、是否需要阈值触发或更早，仍待后续观察。任务内部没有写死晚间时段。
- **完整战斗/领奖已实跑通过**（2026-12-21 09:13，3 场、90 体力、回执全部核验，回到世界 HUD）。但同一天 09:07 的首轮在战后奖励倍率页等待 10 秒后报 `未确认历练奖励倍率页面`，第二轮未改逻辑就通过，说明该页面仍可能偶发识别失败。失败时 `sp_ok_worker.py` 现在会把当前帧存到 `%TEMP%\mga_sp_training_failure.png`，下次复现优先查看；若确认是页面加载慢，再考虑只对这条等待放宽超时。
- **2026-12-23 的 300 秒超时不是单纯战力问题**：失败截图是「模式切换 / 是否开启辅助化解？」确认框；12-24 已加 `_combat_action` 包装来点「确认」，但还没有在真实弹窗上复跑。12-22 的 `sp.start` 失败则是停在手机号+验证码登录页，和月卡页无关。
- **地产历史超时仍有反复**：12-20 23:18/23:27 两次 `AutoDailyTask` 等待 `MENU` 60 秒超时，12-20 23:33 提前等 15 秒后地产可领取核对但等 `HOME` 60 秒超时。12-21 09:07、09:13 两次完整流程中地产实际领取并成功返回，但 **12-21 22:00 又复现 MENU 60 秒超时**。没有为这个历史问题修改地产代码或断言根因已消除。若再复现，应按日志分别查启动时 MENU 与领奖后 HOME 的识别帧。

### 离线解包试探（只读，2026-12-20）

- 本机是 Unreal Engine 5.4。`SilverPalace\Content\Paks` 有 `pakchunk0-Project-WindowsClient.{ucas,pak,utoc}` 等；`Saved\PersistentDownloadDir\Paks` 下还有约 875 个 `.pak`、842 个 `.utoc`、842 个 `.ucas`（跨多个热更目录，体积约 42 GB）。文件头不是可直读的标准明文，社区说明提到自定义 AES/BLAKE3 派生 key 与诱饵 key 存储，需要匹配版本的 key/keychain。
- 已把社区工具 [sp-dumper](https://git.nekolab.app/jokelbaf/sp-dumper) 只读克隆到临时目录检查：它需 `--aes-key`（32 字节十六进制，可传多个）、Python ≥ 3.13 和自定义 repak/uasset-parser fork；可导出 tables、textmaps、grouped（含 dungeons/characters/items）等。
- 目前**没有可用 key/keychain，未运行解包，也未修改任何游戏文件**。由于游戏 UI 已提供缺料→来源映射，暂不把它作为前置条件；以后若要做全量数据化，再尝试只读提取 `dungeons/characters/items`。

## 8. 维护规则

- 发现新的入口、玩法规则、界面变化、资源消耗或任务映射时，**同时更新本文件与 [gameplay.json](gameplay.json)**，并更新 `updated_at`。
- 只把**本机实跑过的行为**标 `live`；文档里的预算、费用、可到达性等标来源，不要写成已验证事实。
- 不把原始日志、带 UID/账号的截图或游戏账号信息写进仓库。截图证据留在 `.tools`/临时目录即可。
- 不要为了修白银之城而直接改 `.tools/OK-SPA/working` 的源码作为长期解；把兼容逻辑放在 `scripts/sp_ok_worker.py`（或同仓库的版本化补丁）。更新 OK-SPA 后先复核补丁是否仍匹配。
- 运行中的 Flow 会加载磁盘上的脚本与 Flow 文件；修改配置想影响正在运行的流程，需先停止再重新启动。
