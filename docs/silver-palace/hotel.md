# 希尔伯特旅馆（`sp.hotel`）

> 更新：2026-12-27 17:52（Asia/Shanghai）。客户端 1.0.0.36，本机 1920×1080。

## 平台入口

- 新节点：`ok-spa:sp.hotel`，标题「希尔伯特旅馆（自动开战/选卡/过门）」。
- 新内置 Flow：`sp-hotel`，[flows/sp-hotel.json](../../flows/sp-hotel.json)：
  `sp.hotel`（on_error=stop, timeout 3600）→ finally `sp.close`。
- **Flow 不自带 `sp.start`**：要求游戏已经打开（世界、旅馆大厅、层级页、续订页或房间内都可接手）。
  如果游戏没开，先运行既有的「打开白银之城」节点，再运行本 Flow。
- 默认接管当前游戏状态，不换队（`hotel_team=0`：只有四格全空才套首个推荐队）。
  内置 Flow 使用 `辉煌岁月层级`、`难度 IV`、`hotel_mode=full`（完整通关，不用周常/速刷提前结算）。
- `hotel_claim=false`、CLI `--budget 0`：不领住宿激励，不走领奖/消耗分支。
- `hotel_grapple=false`：最终以**步行过门**为准。钩索是上游测试功能；在 room 1 曾用它进入，但在 room 2
  落地后会把相机带到墙边、难以重新定位，故最终流程关闭。

## 引擎与调用

我们自己的 OK-SPA v0.15.8 没有旅馆模块。平台节点调用独立的
[Els00Qan/ok-sp](https://github.com/Els00Qan/ok-sp) 便携包：

- 最初从 release v0.2.27 开始调试；后来**升级到上游 main `b12f98d2df5b2a7cc5c0f5009df58736d6c204e8`**
  （CHANGELOG 的 v0.2.28 旅馆寻路/遮挡/重塑/速刷改动；该提交尚无正式 release）。
  main zip 下载 SHA256：`67bde9da440de8ae2981fb311b97674682e3e81c1505cd9c3b19fc7dd45abf2`。
- 解压/安装在 `.tools/Els-OK-SP/ok-sp/data/apps/ok-sp/working/`，使用自带
  `data/apps/ok-sp/python/python.exe` 运行 `working/app.py --headless -t hotel --budget N`。
  升级前的普通源码已备份到 `.tools/Els-OK-SP/backup-v0.2.27-working-20261227-1632/`。
  `.tools` 不提交，重装需从上述 commit 重新取源码；上游 `app.json` 的版本已改为 `v0.2.28`
  （但该 main 包的控制台消息仍打印 v0.2.27）。不要把它当正式发布包。
- 平台桥接器：[backend/app/adapters/sp_hotel.py](../../backend/app/adapters/sp_hotel.py)。
  它把当前 step 的旅馆设置写进便携包的 `working/settings-standard.json`，由同一子会话、已提权的
  Flow worker 启动并监视子进程；stdout/stderr 写成平台步骤日志。`run.stop` 返回 `cancelled`。
  `_focus_twin_game()` 会在启动引擎前用 twin agent 的 `/focus-game` 把游戏切到前台，避免 sp.start
  结束后前台是 explorer / 后台模式的不确定性。
- 引擎自己失败后会留 `runtime/automation/queue.json`（pending/active=hotel）。桥接器仅在该状态是
  hotel-only 失败、没有待核对消费、无轮换时清掉（备份 `queue.before-platform-retry.json`），
  否则停止，不代用户清除其它队列或账单。

### 旅馆界面（live 观察）

- `Esc → 待办事项 → 希尔伯特旅馆` 标签页有旅馆卡片；点卡片传送到世界入口，按 F 进大厅。
- 大厅有 `辉煌岁月层级`、`窃语与秘辛层级`、`摩登时代层级`。
- 本次实际接管：`辉煌岁月层级 / 难度 IV`（当时已解锁；V 锁）、已有进度、`续订客房`。
  最终成功局从 **5/12** 接手，一直打到 **12/12 → 退房结算 → 返回大世界**。
- 12 间路线可见普通/困难战斗门（`战斗` 或 `精英战斗`）、随机事件门、补给商店；5/12 附近有可选
  的 `住宿激励`（`消耗精力换取奖励`）宝箱，不领时忽略。战斗有 x/11、x/14、x/24 等限时击败目标；
  中途选卡含催化剂、礼宾卡和催化剂重塑。最后首领是 `雷可司·督察` 血条约 100→0%。
- 通关后出现 `退房离店` → `退出结算` → 返回旅馆大厅 → 返回大世界；日志结束
  `已退房并返回大世界` / `hotel 已完成`。

## 本机适配（v0.2.28 main；都在桥接器内按精确原文幂等应用）

本机 RDP/分身里 OCR+取帧经常 1–8 秒，且相机转向惯性大、鼠标转向很慢（一次 730 单位只移动门标约
18–55 px）。上游默认的时序不是给这种主机设计的；只改 `.tools` 副本并不可复现，故适配逻辑都在
`backend/app/adapters/sp_hotel.py`：原文不匹配就拒绝并报“版本不匹配”，每个替换只做一次。

1. `worker.py`：`HOTEL_ACTION_TTL .4 → 5.0`，`hotel_route.py`：`NAV_RECHECK_MAX 2.0 → 15.0`。
   原值 0.4/2 秒下，刚识别到门的下一张新帧会被“动画误判变化/画面超时”丢弃，反复 `未发送移动`。
   TTL 保留 5 秒而不是 15 秒：长帧仍要经 `nav.recheck` 用当前画面复核，避免用旧视角连发转向。
2. `worker.py`：前台旅馆的另外两个 0.85/0.8 帧龄门改用 `HOTEL_ACTION_TTL`（保留 sprint 的
   `NAV_RECHECK_MAX` 分支），否则 PAUSE_LABEL 恢复动作会在 0.8 秒处被丢掉，永远发不出 Esc。
3. `hotel_resume.py`：`SEARCH_TIMEOUT 10→120`、`CROSSING_TIMEOUT 20→420`、`CROSSING_LIMIT 30→600`、
   `FINAL_STEP_GRACE 4→60`、`PROGRESS_WINDOW 5→60` 秒。这是按真实 5–8 秒/帧的余量，不是放宽步数上限。
4. `hotel_route.py`：转镜后从 0.06/0.10 秒改等 **1.25 秒** 相机惯性结束，否则下张帧带旧门标，且 v0.2.28
   的 `DoorMotion` 光学增益校准一直失败。等待后 `gain` 可到约 0.23。
5. `UNCOVER_LIMIT 3→8`：被角色/门扇遮挡时允许更多“侧移复核遮挡的战斗门”尝试；3 次时曾停在
   “侧移后战斗门仍被遮挡”。
6. `hotel_route.py`：`if point[1]<168` 的过门窗口 `cross_until now+1.35 → now+10.0` 秒。
   最后一步走近后常需要再转一次小角度；1.25 秒等待+OCR 会超过 1.35 秒。窗口不到时引擎会停在
   “等待房间状态”，实际上角色已站在敞开的门前；**多按一次前进就进入战斗**。10 秒只允许一次
   `unmarked_step('cross')`，该步送达后立即清掉 `cross_until`。
7. `hotel.py room_objective`：把 `if not stage:` 的 OCR/门标兜底扩展到 `stage=='lobby'`。
   近门时门框模板分偶尔跌破阈值被判 lobby，但截图仍清楚显示“选择一扇门进入下一间”和 战斗 crest；
   原代码只在 stage 为空时尝试兜底，导致 `等待房间交互 · 等待手动操作` 永久等待。扩展后仍要求
   精确进度/层级 OCR 和 `door_objective`，不会仅凭一个文字就过门。
8. `background=true`（上游默认，实际 `bg` 由窗口前台动态决定）；`hotel_mode=full`、`hotel_claim=false`。
   调试期间 `.tools` 的 `app.py` 还有一个 `MGA_HOTEL_DETAIL=1` 详细日志入口（adapter 设置该环境变量，
   输出 `working/runtime/detail.log`）；它是本地诊断，不是主流程必需，重装后会消失。
   `.tools` 的 `worker.py` 状态行也临时加了门标/增益字段（只写 detail.log）。

## 2026-12-27 验证结果（live）

**已完整通关一次：从 5/12 到 12/12，自动退房并返回大世界。**

- 成功 run：`20261227-172912-fe04ae71`，开始 17:29:12，完成 **17:49:30**；
  `sp.hotel=completed`，detail：`希尔伯特旅馆已完成并返回大世界；未开启住宿激励领取，不消耗预算。`
  日志：`… · 已通关，准备退房` → `核对退房离店→按F` → `退出结算→点击` → `返回旅馆大厅` →
  `返回大世界` → `已退房并返回大世界` → `hotel 已完成`。
- 这次是**单节点试跑**（为了出错时保留现场，未带 finally）；全通后另跑平台 `sp.close`：
  run `20261227-174946-c82a51c0` completed（已核对游戏进程退出）。
- 该成功 run 全程 `hotel_claim=false / budget=0`；日志没有领住宿激励/“领取”动作。游戏已关闭。
- 采用 `hotel_grapple=false`，是**步行**过门；包括 5/12 之后的房间、6/12 左右的 14 敌战、
  9/12 的 24 敌战、最终首领 `雷可司·督察`，以及最后一间后的退房。

### 关键过程 / 边界

- 到 5/12 为止的前半段是在调试中推进的：期间曾手动按 W 帮助穿过旧代码误判/最后一步没走的门，
  然后按 `保留进度 → 续订` 重置房间，才把问题定位到 lobby OCR 兜底和 `cross_until` 窗口。
  这些修复加入后，**17:29 开始的成功 run 从 5/12 到全通无人工输入**。
  但**还没有从新入住 1/12 到 12/12 做一整次无人值守回归**；不要写成“从1到12全程已验证”或宣称
  调度可直接无人全通。下一步若要上线调度，应先跑一次完整新局复核。
- 早期版本（v0.2.27 + release 源码）的失败过程保留在 `.tools/flow-runs`，可检索的失败/停止 run：
  `150859-43e1fef1`（默认 TTL 复核丢帧）、`151440-e45f597d`（上一失败队列挂起）、
  `151723-5745b175`、`152317-908b617c`（钩索首轮 2265ms 超 NAV 2s）、
  `152937-1d254272`（只改 TTL 未改帧龄门）、`153533-22f82efe`（到2/12后 timeout循环、取消）、
  `160807-3529babd`（sp.start 后焦点在 explorer）、`161601`/`161624`（twin status 短暂超时导致的
  启动失败）、`161735`（到2/12）、`162425`（TTL5 详细日志，7.1s帧被10s超时截断）、
  `162840`（v0.2.27+15s到第2间钩索后落地迷路）、`163342`（升 v0.2.28 main 后 TTL15，仍可因旧帧
  过转而迷失）、`163739`（同屏幕读进度失败）、`163954`、`164228`（门标坐标诊断/等待）、
  `164841`（加1.25等待后仍触发遮挡循环）、`165143`（长预算：走到门 y130 并开始走上/靠近，
  但 120s timeout；证明 turn 路线会收敛）、`165622`（长预算：转侧移循环）、
  `165903`（全新路由：0.2.28 实战到2/12战斗、选卡、重塑；手动 W 后 3/12 及 hard room、补给房、
  5/12；在5/12误判 lobby 时手动 W 进入，中断后保留进度到 5/12）、`170859`（从3/12自动到5/12，
  但 lobby 误判卡住，手动W、重置）、`172644`（从5/12开始但手动 W 后相机卡在门框）、
  `172912-fe04ae71`（最终成功，5/12→12/12）。
- 目前已编写 21 个离线测试（`backend/tests/test_sp_hotel.py` 等），覆盖 settings 校验、TTL/帧龄门/
  转镜等待/遮挡/过门窗口/大堂 OCR 的精确匹配和幂等、恢复预算、catalog+flow 注册。
