# 希尔伯特旅馆（`sp.hotel`）

> 更新：2026-12-27 15:42（Asia/Shanghai）。客户端 1.0.0.36，本机 1920×1080。

## 平台入口

- 新节点：`ok-spa:sp.hotel`，标题「希尔伯特旅馆（自动开战/选卡/过门）」。
- 新内置 Flow：`sp-hotel`，[flows/sp-hotel.json](../../flows/sp-hotel.json)：
  `sp.hotel`（on_error=stop, timeout 3600）→ finally `sp.close`。
- **Flow 不自带 `sp.start`**：要求游戏已经打开（世界、旅馆大厅、层级页、续订页或房间内都可接手）。
  如果游戏没开，先运行既有的「打开白银之城」节点，再运行本 Flow。
- 默认接管的是当前游戏状态，不换队（`hotel_team=0`：只有四格全空才套首个推荐队）。
  内置 Flow 使用 `辉煌岁月层级`、`难度 IV`；当前账号 V 尚锁、IV 已解锁。节点自身默认难度是 `0=沿用当前`。
- 住宿激励默认 `hotel_claim=false`，CLI `--budget 0`，不走任何领奖/消耗分支。

## 引擎与调用

我们自己的 OK-SPA v0.15.8 没有旅馆模块。平台节点调用的是独立的
[Els00Qan/ok-sp](https://github.com/Els00Qan/ok-sp) v0.2.27 便携包：

- 来源资产：`ok-sp-win32-Standard-full-v0.2.27.zip`
  （owner 发布 digest：`sha256:701b8401b358f4b8421f9ba6ccda4ecf3803a40c0b1baad8510dcbce385249be`）。
- 解压位置：`.tools/Els-OK-SP/ok-sp/`（**与其他 OK-SPA 分开；未合并进其源码**）。
- 引擎使用自带的 `data/apps/ok-sp/python/python.exe`，入口
  `data/apps/ok-sp/working/app.py --headless -t hotel --budget N`，cwd=working。
- 平台桥接器：[backend/app/adapters/sp_hotel.py](../../backend/app/adapters/sp_hotel.py)。
  它把当前 step 的旅馆设置合并写入便携包的 `working/settings-standard.json`，
  在同为子会话、已提权的 Flow worker 中启动并监视这个子进程；stdout/stderr 直接写成
  平台步骤日志（`NN-ok-spa-sp-hotel.log`）。`run.stop` 会终止子进程并返回 `cancelled`。
- Flow 结束后 `finally sp.close`；一次 real run 的步骤状态：`sp.hotel` + `sp.close`。

### 为什么这里不用普通 OK-SPA worker

便携包已经是完整程序（独立依赖、Qt、窗口采集和它的 `Hotel`/`hotel_route`），
其 1.0.36 适配和窗口采集跟我们的 OK-SPA v0.15.8 是两套代码。直接作为独立引擎跑，
平台只做参数、进程、日志和流程衔接；不把它的代码拷进 `.tools/OK-SPA`。

### 旅馆界面的实际情况（live 观察）

- `Esc → 待办事项 → 希尔伯特旅馆` 标签页显示旅馆卡片、周积分/积分兑换。
- 点旅馆卡片会传送到大世界的「希尔伯特旅馆」入口，界面提示 `F 希尔伯特旅馆`；
  按 F 进大厅。大厅里有 `辉煌岁月层级`、`窃语与秘辛层级`、`摩登时代层级` 三层。
- 本次实际停在 `辉煌岁月层级 / 难度 IV` 的入住详情页，显示 `进度 1/12`、`续订客房`（保留着进度）。
  进度 1/12 是测试前的已有进度；不是本平台产生的。
- 层内可见 `F 钩索 / 战斗` 提示；实战中该门需要用钩索靠近，**本 Flow 因此打开 `hotel_grapple`**。
  进入房间后曾见 `击败 x/6` 等限时目标；通关后出现三选一卡（已选 `发烟硫 Lv2`、`同频回响`）。

## 本机适配（重要）

上游 v0.2.27 的旅馆自动过门在文档里就标着“测试”。在我们的 RDP/双会话机器上，
前台 OCR 一次约 0.5–2.3 秒，而它原本 400 ms 就做二次像素复核。由于角色动画/idle 变化，
该复核反复报“新画面未通过复核，未发送移动”，60 秒后超时并恢复进度；几次实跑都卡在
第一间。因此 `sp_hotel.py` 在每次启动前**按原版文本精确且幂等地**给 `.tools` 便携包打两个
本机延迟适配（不改原仓库跟踪文件，不匹配就拒绝并报错）：

1. `hotel_route.py`: `NAV_RECHECK_MAX=2.0` → `5.0`（允许测得较慢的首次门/钩索识别）。
2. `worker.py`: `HOTEL_ACTION_TTL=.4` → `5.0`（前台模式下，5 秒内的观察可直接作为动作依据，
   不再用严格二次像素 diff 把自己的目标判掉）。
3. Flow 配置 `background=false`：让引擎按前台输入分支复核；默认的 `background=true` 与双会话里
   游戏一直前台的状态不符。

这相当于对上游“测试”路线做本机可观测的时序放宽，不能保证所有房间/所有机器都稳；
任何版本更新使原始常量文本变化时，桥接器会明确报“版本不匹配，未自动补丁”，不会盲改。

### 失败后的独立队列状态

引擎失败后会把 `runtime/automation/queue.json` 留在 `pending/active = hotel`。
下一次平台运行前，桥接器只会在它是**仅 hotel 的失败队列、无未核对账单、无轮换**时清掉
（保存 `queue.before-platform-retry.json`），否则停止并报错，不会动其它队列/账单。

## 2026-12-27 本机验证记录

1. `20261227-150859-43e1fef1`：首次平台运行从层级页续订成功，但过门一直“新画面未通过复核，
   未发送移动”，180 步后 failed，verified 无旅馆完成；`sp.close` completed。
2. 之后依次定位并修：
   - 独立引擎上次失败留下的 pending queue 会挡住下次启动（`151440-e45f597d` 只报队列未完成）；
   - 默认 `background=true` 与游戏前台不符 → Flow 设 `background=false`；
   - 二次像素复核和 2 秒 NAV 上限太紧 → 上述两个本机适配；
   - 第一扇普通战斗门有 `F 钩索`，不启用钩索走不到 → Flow 设 `hotel_grapple=true`。
3. **`20261227-153533-22f82efe` 是当前最远的一次**（本机适配 + 钩索开启）：
   - 从大世界自动进入旅馆、续订原进度；用 F 钩索过第一扇门并进入战斗；
   - 打完第 1 间（日志到击败 5/6 后进入选卡），按 2 选「发烟硫 Lv2」、按 3 选「同频回响」并确认；
   - 过门后进度 **1/12 → 2/12**，随后进入第 2 间。证明「平台节点 → 独立引擎 → 实际移动/战斗/选卡」链路已经跑通。
   - 第 2 间之后日志突现大量 `过门超时 / 打开暂停菜单 / 再次核对选门目标`，没有对应动作记录，
     且出现 5.3–8.1 秒的选门识别；到 15:41 手动写 `run.stop` 停止。
     最终 `sp.hotel=cancelled`、`sp.close=completed`、run=`cancelled`（不是成功完成）。
4. **尚未打通 12/12**，也还没有在通关后看到「已退房并返回大世界」。当前是“已接入且能实际打到第 2 间”，
   不是“可无人值守全通”。下一次需要继续查第 2 间后的状态机/超时循环，不应把未验证的改法当成已修好。

本次实测全程 `hotel_claim=false`、`budget=0`，没有看到领住宿激励/扣体力的动作；
测试后游戏已由 `sp.close` 关闭。当前独立队列中的失败挂起由下一次桥接启动时清理。
