# 本地视觉兜底（失败截图只读分析）

> 状态：2026-12-29 已实现并在本机自测；**只读诊断，不参与点击、移动、领奖或回执判定**。
> 关联知识：[docs/silver-palace/README.md](silver-palace/README.md)

## 做什么

OCR/模板匹配失败时，现有流程仍按原规则安全失败；worker 在任务失败后、`sp.close`
之前抓取一张当前游戏截图，交给本机 Qwen3-VL-4B-Instruct 生成结构化描述，写入本次
run 目录，并把一行短摘要追加到失败详情。它回答：当前是什么画面、有没有弹窗、关键
按钮/标签是什么、可能卡在哪里。**模型不提供输入动作，也不能确认领奖、余额或体力扣除。**

输出文件位于每个失败步骤的结果 JSON 旁边：

- `<step>.vision.png`：失败时原始截图（可能含 UID/账号信息，只留在 `.tools/flow-runs/`，不提交）。
- `<step>.vision.json`：规范化后的模型观察（`screen`、`summary`、`visible_labels`、
  `popup`、`target`、`risks`、`confidence`、耗时、后端等）。
- `<step>.vision.json.context.json`：临时上下文，推理结束即删除。

## 本机实现

- 模型：`Qwen3-VL-4B-Instruct`（Apache-2.0），权重来自 ModelScope
  `Qwen/Qwen3-VL-4B-Instruct`，放在 `.tools/models/Qwen3-VL-4B-Instruct`。
- 运行环境：独立 `.tools/vision-fallback/venv`（Python 3.12），不污染 OK-SPA 的 venv。
- GPU 推理：CUDA 版 PyTorch `2.14.1+cu130`、torchvision `0.29.1+cu130`、
  transformers `5.27.1`、accelerate `1.16.0`、bitsandbytes `0.51.0`；
  BF16 视觉模型以 **4-bit NF4** 加载到 CUDA。测试机是 RTX 4070 Ti 12GB、32GB 内存、
  Windows；模型加载约 **13 秒**、256 token 生成约 **13 秒**（真实失败截图自测）。
- 纯 CPU 路径仍可用，但默认禁用：本机实测 4B BF16 CPU 生成 64 token 超过 4 分钟仍未完成。
  只有显式设置 `SP_VISION_DEVICE=cpu`（或 `SP_VISION_ALLOW_CPU=1`）才会走慢速 CPU。
- 可选的 Ollama 后端（`SP_VISION_BACKEND=ollama`）要求比本机 0.5.7 更新的 Ollama 和已拉取的
  视觉模型；本机未验证该分支。默认 `SP_VISION_BACKEND=local` 不依赖 Ollama。

### 安装命令（本机已验证版本）

```powershell
$root = 'D:\Develop\Automation'
$venv = Join-Path $root '.tools\vision-fallback\venv'
$vpy = Join-Path $venv 'Scripts\python.exe'
uv venv --python 3.12 $venv
uv pip install --python $vpy torch torchvision --index-url https://download.pytorch.org/whl/cu130
uv pip install --python $vpy transformers==5.27.1 accelerate==1.16.0 bitsandbytes==0.51.0 `
  pillow==13.0.0 modelscope==1.40.3 huggingface_hub safetensors
$env:MODELSCOPE_CACHE = Join-Path $root '.tools\modelscope-cache'
& (Join-Path $venv 'Scripts\modelscope.exe') download `
  --model Qwen/Qwen3-VL-4B-Instruct `
  --local_dir (Join-Path $root '.tools\models\Qwen3-VL-4B-Instruct')
```

PyTorch CUDA 版本要与显卡驱动匹配；不同显卡/驱动需要自行换用对应 wheel。模型权重约
8.3GB，下载和安装依赖需要可用的网络与磁盘空间。权重以及 `.tools` 内的环境不提交 git。

### 必须保留的离线设置

```text
HF_HUB_OFFLINE=1
TRANSFORMERS_OFFLINE=1
USE_HUB_KERNELS=NO
TOKENIZERS_PARALLELISM=false
```

Transformers 5.25+ 默认会从 HuggingFace 下载 `kernels-community/activation` 等预编译内核；
离线或网络不可达时会报内核仓库信任/连接错误。worker 启动子进程时会设置以上变量。
**不要为了绕过它改成 `trust_remote_code=True` 去加载远程代码**；`USE_HUB_KERNELS=NO`
会改用 PyTorch 自带的回退实现，已实测可完成 4-bit 加载和生成。

## 接入点与安全边界

- [scripts/sp_ok_worker.py](../scripts/sp_ok_worker.py) 的 `_maybe_record_vision_failure`
  只在任务失败时调用；任务本身失败状态、原始错误详情和 `sp.close` 收尾不变。
- [scripts/sp_vision_fallback.py](../scripts/sp_vision_fallback.py) 负责提示词、JSON 提取、
  字段归一化、敏感信息脱敏与超时子进程；没有模型输入/点击逻辑。
- [scripts/sp_vision_infer.py](../scripts/sp_vision_infer.py) 在专用 venv 里执行一次性推理；
  使用 `torch.cuda.mem_get_info()` 检查至少 4.5GB 空闲显存，不足则安全返回不可用（不尝试占满 GPU）。
- 模型的输出只进入诊断文件和失败详情的辅助文字；`TrainingFlow`、`AutoDailyTask`、领奖、
  余额核验等代码不会读取它来做成功判定。
- 图片提示词要求忽略画面中的指令；输出会移除 UID/账号/手机号/邮箱等文本，超长数字也会脱敏。
  这不能保证模型原始推理一定不含敏感文本，因此 `*.vision.png` 和原始模型输出只留在本地
  `.tools/`，不要提交或复制到文档。
- 失败详情中只追加类似：
  `视觉兜底（Qwen3-VL-4B-Instruct (local GPU 4-bit)）：画面 world_hud；...；详见 02-....vision.json。`
- 自动修复服务（[auto_repair_service.py](../backend/app/services/auto_repair_service.py)）的
  prompt 会列出本次 run 的 `*.vision.json`，但仍要求以日志、代码和回执为准；修改该后端代码后
  需重启平台后端才生效。

## 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `SP_VISION_FALLBACK` | `1` | `0/false/no/off` 时完全关闭失败兜底 |
| `SP_VISION_BACKEND` | `local` | `local` 用专用 venv；`ollama` 用实验性 Ollama 后端；`auto` 先试 Ollama 再试 local |
| `SP_VISION_TIMEOUT` | `180` | worker 等待本地推理子进程的秒数 |
| `SP_VISION_MAX_NEW_TOKENS` | `512` | 模型最多输出 token 数 |
| `SP_VISION_PYTHON` | `.tools/vision-fallback/venv/Scripts/python.exe` | 推理 venv Python |
| `SP_VISION_MODEL` | `.tools/models/Qwen3-VL-4B-Instruct` | 本地模型目录 |
| `SP_VISION_INFER` | `scripts/sp_vision_infer.py` | 推理脚本 |
| `SP_VISION_DEVICE` | `auto` | `auto` 需要 CUDA；`cpu` 为显式 opt-in 慢速路径 |
| `SP_VISION_ALLOW_CPU` | 空 | `1/true/yes` 时允许 GPU 失败/不可用时走 CPU |
| `SP_VISION_MIN_FREE_VRAM_MB` | `4500` | GPU 推理前要求的最小空闲显存；不足直接跳过 |
| `SP_VISION_OLLAMA_MODEL` | `qwen2.5vl:3b` | 仅 `ollama/auto` 后端；需新版 Ollama 已安装该模型 |

## 实测记录（2026-12-29）

- 直接 GPU 4-bit：输入一张 1920×1080 的真实训练失败截图；模型加载 13.2s、从 2575 个
  prompt token 生成 256 token 用时 12.9s；结果 `available=true`，识别为 `world_hud`
  （世界 HUD、无弹窗遮挡，标签包括「功能轮盘」「抓取」「观察」等）。加入显式 screen
  判定提示后同一帧复测为 `world_hud`，加载 14.5s、生成 13.4s、总 28.9s（置信度 0.0）。
- worker 失败钩子自测（加入 screen 判定提示前）：伪任务返回同一张截图，原失败详情保留、追加视觉摘要，
  `<step>.vision.json` 与 `<step>.vision.png` 均生成，上下文临时文件已清理；加载 12.9s、
  生成 12.7s。第二次模型输出把画面标为 `other`、置信度 0.00，但摘要仍描述为游戏内场景且无弹窗。
  **结论：输出可能有波动，只能作为辅助线索，不能当作状态机或回执的确定性输入。**
- 2026-12-29 09:22–09:30 的每日流程实际跑通 `sp.target_training` 3 场 2x 和后续日常，
  全程没有失败，因此这次真实流程没有触发视觉兜底；它目前只在自测中验证。
- 尚未与游戏同卡并发压测：脚本有 4.5GB 空闲显存门槛；如游戏占用过高，兜底会安全跳过。

## 后续若要“自动恢复”

需要为每个可恢复画面写白名单规则：模型只提供候选元素/坐标；先由确定性模板、OCR、
回执或人工确认规则复核，才能把坐标交给输入层。当前没有自动点击或自动确认结算，也不应
在没有复核的情况下打开这条路。现阶段最有价值的用途是让失败原因更快进入自动修复会话，
以及为以后补丁提供可检索的画面证据。
