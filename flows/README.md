# 异环每日 Flow

[默认流程](nte-daily.json) 的 `steps` 按数组顺序执行。可调整顺序、用 `"enabled": false` 停用某一项，或复制一份 JSON 编排其他组合。`on_error` 可设为 `continue` 或 `stop`，对失败和结果未确认生效。`finally` 按顺序执行收尾任务，包括前面的任务失败停止或收到 Ctrl+C 时。默认只有启动失败会停止后续日常。

从 Windows 项目根目录查看任务和计划。

```powershell
python -B scripts/run_flow.py --list-tasks
python -B scripts/run_flow.py --plan
```

在本机分身的管理员终端中运行默认流程，或以 `--task` 单独运行一个任务单元。

```powershell
python -B scripts/run_flow.py
python -B scripts/run_flow.py --task nte.elyms_gift
python -B scripts/run_flow.py --task nte.close
```

在进程级执行时使用项目 `.tools/OK-NTE` 内的便携版。Flow 会自动部署所需任务卡。关闭已运行的同一套 OK-NTE 后再运行 Flow。单独执行日常任务前需在分身里启动游戏，可先运行 `--task nte.start`。关闭游戏只匹配当前分身中的游戏进程。

每次运行在 `.tools/flow-runs` 下保存 `flow.json` 和各 OK-NTE 单元的日志。结果状态包括完成、跳过、失败、未确认和取消。环期赏令和棉棉家具目前只有操作结果，尚无独立的到账核验。曳尔沐礼物沿用原任务设置，默认等待 120 秒。

## 蓝色星原每日 Flow

[蓝色星原流程](ap-daily.json) 按顺序启动游戏、刷体力、购买种子、领取家园产出、处理家园订单和相关生产、领取每日奖励、循环磨坊生产。磨坊任务结束后，收尾任务关闭本次流程使用的分身游戏进程。

```powershell
python -B scripts/run_flow.py --flow flows/ap-daily.json --plan
python -B scripts/run_flow.py --flow flows/ap-daily.json
python -B scripts/run_flow.py --task ap.orders
```

在本机分身的管理员终端执行。默认使用 `D:\AzurPromilia\AzurPromilia_Game\AzurPromilia.exe`，也可用 `--ap-exe <路径>` 指定已安装的客户端。各任务沿用 `.tools/OK-AP` 的配置。磨坊循环领取成品并排产，直到队列清空且没有启用的配方能继续生产。循环任务没有固定的单项时限。家园订单等待上限为 10 分钟，超时会写入日志，流程继续领奖、安排磨坊生产和收尾。

每日奖励沿用 OK-AP 的「每日收菜」，包括领取邮件附件、商城每日惊喜盒子、日常和周常活跃度奖励、大月卡任务及奖励。已读邮件的清理沿用 OK-AP 的任务配置。

日志和汇总保存在 `.tools/flow-runs`。原生任务正常返回时记录完成，单项日志保留游戏操作明细。

## 白银之城每日 Flow

[白银之城流程](sp-daily.json) 基于 OK-SPA（[yiboTvT/ok-spa](https://github.com/yiboTvT/ok-spa)）执行：先恢复/快速启动游戏并处理登录画面（登录后若出现小月卡奖励页，`sp.start` 会按「剩余天数」+领取/关闭提示点一次，最多两次），然后按当前保存的步骤顺序先运行 `sp.target_training`（按培养目标清体力），再运行一键日常（城市地产收益 + 城中漫游奖励 + 侦探行令纪事/行录），最后关闭游戏。`sp.target_training` 的失败策略是失败中止（on_error=stop），若它失败，后面的一键日常不会执行；这个顺序在 2026-12-24 23:25–23:37 连续 3 次全流程 completed。该新节点打开 待办事项 → 历练 → 培养目标，读取「培养还需获取资源」，选第一个可见的普通历练副本；若当前页和上下滚动都没有受支持的普通来源，则改为选择「资金筹集」（日常筹备）继续刷钱，而不是跳过。选定后交给 `AutoTrainingTask` 以当前保存的 `2x` 领奖倍率直到体力不足（2026-12-22 用户从 1x 改为 2x；12-24 23:25 首轮按 2x 实扣 60 并核验成功，后两轮 58 不够 60，安全跳过）。它会真实消耗剩余体力，但不做 22:00 等时段判断。城市地产启用了 `Accept One Extra Column`（兼容游戏到账比预告多 1 的取整差）；领取后若冷却中则安全跳过。阶段计划因当前游戏版本的菜单模板识别不稳定，已关闭；侦探行令曾因 1.0.0.36 菜单模板识别失败被关闭，2026-12-21 晚按用户要求重新开启（`Claim Pass Rewards=true`），首次 22:00 定时运行页面识别通过，但纪事和行录都没有红点（`nothing_ready`），尚未验证实际点击一键收取；咖啡工坊和红藤卡牌会消耗资源，也已从日常流程中移出（红藤已支持自动入口，咖啡自动入口上游文档有说明、本机未实跑）。需要时请单独运行相应任务，红藤可使用[专用流程](sp-cardgame.json)。默认会实际领取奖励；如只想预览，请在平台节点配置中把 `Read Only (No Claim)` 改回 `true`。平台定时计划 `sp-daily-2200` 已设置每天 22:00 触发本流程（七天、启用、跑完断连分身）；节点内部不做时段判断。

平台层现在还会自动管理战斗操作模式：`sp.target_training` / 独立 `AutoTrainingTask` 运行前切简化、结束后切回经典，`sp.hotel` 结束后切回经典；`AutoDailyTask` 仅在其内置训练生效且非只读时同样包装。红藤卡牌不使用该模式。模式切换已实跑单节点与训练包装，完整每日回归在后续 AutoDailyTask 的既有地产回执超时上失败，详见 [白银之城知识库](../docs/silver-palace/README.md) §5 第 25 项。

可在网页控制台「工具」页一键下载/升级 OK-SPA（源码模式，依赖安装在 `.tools/OK-SPA/venv`），然后在「编排」页运行该 Flow。需要 Windows x64、Python 3.12、简体中文 16:9 客户端；建议在分身的管理员终端执行。游戏路径可在「工具」页的「白银之城游戏路径」填写 Shipping.exe 或游戏根目录，留空时由 OK-SPA 自动查找。

任务目录会随 OK-SPA 升级自动扫描其一次性任务；上游的常驻触发任务（自动登录、自动战斗、化解、闪避、跳过剧情、收集线索等）暂不暴露为独立 Flow 节点。`sp.start` 节点已负责恢复/快速启动游戏并点击登录画面。

命令行方式：

```powershell
python -B scripts/run_flow.py --flow flows/sp-daily.json --plan
python -B scripts/run_flow.py --flow flows/sp-daily.json
python -B scripts/run_flow.py --task sp.coffee
```

`--sp-exe <路径>` 可指定白银之城客户端。快速启动由 OK-SPA 自带的启动握手助手完成，其进程会在游戏运行期间保持；任务节点结束后游戏不会自动关闭，除非执行收尾的 `sp.close`。

## 白银之城·红藤卡牌专用 Flow

[红藤卡牌流程](sp-cardgame.json) 的步骤为：`sp.start` 启动并登录游戏、自动从主界面进入红藤秘弈，`AutoCardGameTask` 运行红藤卡牌推关，`sp.close` 关闭游戏。它不执行日常、咖啡工坊等其它任务。`sp.start` 节点通过 `Enter Redvine` 配置自动完成「城中动向 → 万能事务 → 红藤秘弈 → 快速移动 → 与牌桌交互」，无需先手动打开红藤玩法。当前已开启奖励领取（`Claim Rewards=true`），会消耗空闲行程；具体扣除以游戏结算提示为准，不想领奖时可在「编排」页关闭该节点的 `Claim Rewards`。

红藤任务会优先接续未完成的对局：关卡选择页出现「继续游戏」时会继续当前进度，不会点「结算」重置；需要新开局时会自动选择已解锁的最高难度（难度 I–VIII 中最高的一项）。`sp.start` 如果发现游戏已经停在红藤界面（对战、结算或关卡选择），会把当前界面直接交给 `AutoCardGameTask` 处理，不会重复进入。

2026-12-30 实跑验证（run `20261230-205049-6dd76852`）：完成 01 红蔷薇（角色页 OCR `已通关8/8`）后自动右切到 02 阿芙，随后 `选择最高可用难度 I` → `开新局` → `目标已核对 1/12 150` 并出牌。为此修复了四个阻断：红藤入口只按一次 Esc 的超时、对手目标分框裁掉 6 位数首位（`120000` 被读成 `20000`）、成功结算页按钮「跳过并退出」被误判失败后点「重新挑战」、角色完成判定只认 `已通.?3/3`（现兼容 `已通关N/N`）。**角色全通后若手动中断未完成对局再重启，会先切到下一角色但被「当前对局未完成」挡住开新局；需先回上一角色续完该局。**

如果游戏出现「更新已完成，请重新启动游戏」提示，`sp.start` 会点击「确认」并结束旧进程，随后由流程对 `sp.start` 的重试自动重新启动游戏；对应流程里已设置 `retry: 1`。

```powershell
python -B scripts/run_flow.py --flow flows/sp-cardgame.json --plan
python -B scripts/run_flow.py --flow flows/sp-cardgame.json
```

## 白银之城·希尔伯特旅馆专用 Flow

[旅馆流程](sp-hotel.json) 只有一个 `sp.hotel` 步骤，finally 为 `sp.close`。它**不自动启动游戏**：请先让游戏保持打开（大世界、旅馆大厅/层级页或房间内均可），再在平台「编排」页运行；未打开时会失败并提示先运行「打开白银之城」。平台节点 `sp.hotel` 调用单独安装的 Els00Qan/ok-sp v0.2.28 main 源码便携包（`.tools/Els-OK-SP`，上游 main `b12f98d`；没有正式 v0.2.28 release），由平台子会话的 Flow worker 托管；旧的 `scripts/run_flow.py` 不执行这个节点。

内置 Flow 固定 `辉煌岁月层级`、`难度 IV`、`hotel_mode=full`（完整通关）、保留已有配队，开启自动开战/自动选卡过门/返回大世界，**关闭测试钩索（步行过门）**，关闭住宿激励领取（不耗体力）。节点自身默认难度是沿用当前。**2026-12-27 17:29–17:49 live 全通一次：从 5/12 接手自动打到 12/12、退房结算并返回大世界（run `20261227-172912-fe04ae71` completed）；未领住宿激励。** 到 5/12 的调试过程中曾手动补步/重置，修复后尚未从 1/12 新入住开始再做一整次无人回归。入口、本机延迟适配、逐项修复和验证边界见 [`docs/silver-palace/hotel.md`](../docs/silver-palace/hotel.md)。
