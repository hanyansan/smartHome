# 语音栈设计（VOICE_STACK）—— 2026-12-13 定稿

> 目标：PC 卫星从「自制 DTW 唤醒 + 只有一声 beep」升级成**主流开源栈**：
> sherpa-onnx KWS 唤醒 + Wyoming Whisper STT + HA Assist 对话 + Wyoming Piper TTS 播报。
> 决定「不着急用，一次做到位」——因此保留旧链路做降级，新链路跑通后旧链路进配置开关。

## 1. 组件与分工

| 环节 | 组件 | 位置 | 端口 |
|---|---|---|---|
| 唤醒 | **sherpa-onnx KeywordSpotter**（开放词表，中文 zipformer 3M） | PC 进程内（`kws_sherpa.py`） | — |
| 拾音/录音 | sounddevice（16 kHz / 16 bit / 单声道） | PC | — |
| STT | **wyoming-whisper**（small-int8 + 领域提示词） | Docker `whisper` | 10300 |
| 对话 | **HA Assist**（`conversation/process`，23 个自定义意图） | HA | 8123 |
| TTS | **wyoming-piper**（`zh_CN-huayan-medium`） | Docker `piper` | 10200 |
| 播报 | sounddevice 播放 piper 返回的 PCM | PC | — |
| 守护/自启 | `tools/pc_voice_supervisor.py` + HKCU Run | PC | — |

判定与演进依据见 `docs/REFERENCE.md` §12（旧链路实测）与本文第 5 节（验收）。

## 2. 一次对话的时序

```
常听（sherpa KWS 流式解码，16k 单声道）
  └─ 命中关键词 → 短提示音(880Hz 90ms) → 把「最近 1.0 s 环形缓冲 + 现场录音」拼成一句
       └─ 静音 0.7 s 或满 5 s 结束
            └─ wyoming-whisper 转文字（zh）
                 └─ 剥掉句首唤醒词（strip_wake）→ HA conversation/process
                      └─ 拿回文字回复 → wyoming-piper 合成 → sounddevice 播放
                           └─ 回到常听
```

要点：

- **连说支持**：KWS 是流式解码，命中时词已经过去，所以必须保留 **1.0 s 预缓冲**，
  否则「小豆豆，打开书房灯」会被切掉开头。预缓冲里的唤醒词由 `strip_wake()` 剥掉。
- **播报期间停止拾音**（单线程顺序执行），避免自己的回复把自己唤醒。
- **降级**：`config.json` 的 `wake_engine` 为 `dtw` 时走旧链路（MFCC+DTW 模板），
  sherpa-onnx 未安装/模型缺失时自动回落到 dtw 并在日志里写明原因。

## 3. 文件

```
services\pc-voice\
├─ satellite.py        # 主流程：唤醒→录音→STT→HA→TTS（本文件是唯一入口）
├─ kws_sherpa.py       # sherpa-onnx KeywordSpotter 封装 + 离线测试 CLI
├─ wyoming_stt.py      # Wyoming STT 客户端（已有）
├─ wyoming_tts.py      # Wyoming TTS 客户端（新增：synthesize → PCM）
├─ kws.py              # 旧链路（MFCC+DTW）、通用音频工具（trim/mfcc/to_pcm16）
├─ models\kws\         # sherpa 模型 + keywords.txt（不入库）
└─ .venv\              # Python 3.13 venv（不入库）
```

`models\kws\` 用 `sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20`；
关键词文件由 `sherpa-onnx-cli text2token --tokens-type ppinyin` 生成，**加词不用重训**。

## 4. 环境事实（2026-12-13 实测）

- 系统 Python **3.14.4**（`py`）；sherpa-onnx 只有 cp37–cp313 轮子 → 卫星改跑
  **miniconda 3.13.12** 的 venv（`C:\ProgramData\miniconda3\python.exe`，自带 pip 26.0.1）
- `sherpa-onnx` / `onnxruntime` / `websockets` 均未安装；`numpy`、`sounddevice` 已在 3.14 里
- Docker：`whisper` 已跑，`piper` 待起；中文音色 `zh_CN-huayan-medium` 首次启动会下载
- 沙箱内 **pip 装不了包**（子进程出网被拒），venv 与模型必须用户在真终端里装

## 5. 验收判据（每条都要有工具输出）

1. `docker compose up -d piper` 后 `wyoming_tts.py --say "书房灯已打开"` 能落一个 wav，
   时长 > 0.8 s、峰值 > 0.05（不靠耳朵，先看数）
2. 同一段 wav 在本机喇叭放得出来（他听一次）
3. KWS **现场**（真人喊 10 次）≥ 8/10。**离线 `templates` 不能当判据**：那 10 段模板被压到
   0.44–0.54 s，KWS 一个都不命中（int8/fp32 × chunk-8/16 四种组合都试过，0/10），
   但同一套词表在真人现场和 piper 合成的 0.89 s 音频上都能触发 —— 见文末实测
4. 现场连说 10 次「小豆豆+命令」，日志里 `唤醒 → 识别 → HA 回应` 齐全，≥ 8/10
5. TTS 端到端：问「书房灯现在多亮」→ 喇叭里听到答案
6. 常驻：重启登录后 `logs\pc-voice.log` 有新「守护启动」，`--status` 在跑

## 6. 分步（每步都要能回滚）

| 步 | 内容 | 回滚 |
|---|---|---|
| S1 | compose 加 `piper`；`wyoming_tts.py`；`--say` 自检 | 删服务，代码新增文件 |
| S2 | satellite 播报开关 `speak`（`--no-speak` 关） | 置 `speak:false` |
| S3 | venv(3.13) + `pip install sherpa-onnx numpy sounddevice`；下模型 | 删 `.venv` |
| S4 | `kws_sherpa.py` 离线跑 templates/negatives 出命中率 | 不改主流程 |
| S5 | satellite 接入 sherpa（`wake_engine` 开关，默认 dtw 直到验收） | 改回 `dtw` |
| S6 | 自启改指 venv 的 `pythonw.exe` | 重跑 `install_pc_voice_autostart.ps1` |
| S7 | 文档（REFERENCE §12、SKILLS S28）+ 提交 | `git revert` |

## 7. 明确不做 / 以后再说

- 不用 openWakeWord 训「小豆豆」（中文要 TTS+声码器绕，实验性）
- 不换 HA Voice PE 硬件（那是另一台卫星的事，$59）
- 暂不接 LLM fallback（「听不懂」→ 大模型），先把唤醒/TTS 做稳
- 暂不做回声消除（AEC）：现在顺序执行，播报时不拾音

## 8. 实测记录（2026-12-13 23:25，第一次切到 sherpa 引擎）

| 项 | 结果 |
|---|---|
| 现场唤醒 | 6 次喊「小豆豆」命中 **5 次**；三种词条都触发过：`小豆`×2、`豆豆`×2、`小豆豆`×1（日志 `★ 唤醒（…，预缓冲 1.0s）`） |
| 连说 | ✅ 一次说完「小豆豆，书房灯现在多亮」→ 预缓冲把两段接住，whisper 转出 `小豆豆 现在书房多亮`，`strip_wake` 后交 HA |
| TTS | ✅ 同一轮里 `播报 2.6s（22050 Hz）`，人被念了 HA 的回复 |
| 命令句式 | ⚠️ 首轮 `现在书房多亮` 没命中（whisper 换了语序）→ 放宽 `VoiceStudyStatus` 7 条句式后，6 种说法 REST 全部命中 |
| 离线模板 | ⚠️ `templates` 0/10，`negatives` 0/12；换成 int8/fp32、chunk-8/16 都是 0/10 → **模板音频被压得太短，不能用来评 KWS** |
| 关键词文件 | 需 `sherpa-onnx-cli`（依赖 `click`，未装）→ 本次手写 3 条：`x iǎo d òu d òu`、`x iǎo d òu`、`d òu d òu`，阈值 `#0.25`。实测 3 音节重复词条 `x iǎo d òu d òu` 在干净 TTS 音频上不触发，**加两音节 `x iǎo d òu` 后才稳定** |

### 8.1 换引擎时的注意

- `config.json` 的 `wake_engine` 决定用哪套：`dtw`（旧，模板匹配）或 `sherpa`（新）
- 跑 sherpa 必须用 **venv 的 3.13 解释器**（`services\pc-voice\.venv\Scripts\python.exe`）；
  守护进程已经优先用它，自启脚本也优先用 venv 的 `pythonw.exe`
- 关键词表在**启动时**加载：改 `models\kws\keywords.txt` 必须重启守护进程
- 语速快的说法对 KWS 更不友好：现场若偶发不灵，先让对方把「小豆豆」稍微说慢一点
