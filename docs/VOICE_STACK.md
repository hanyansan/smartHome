# 语音栈设计（VOICE_STACK）

> 2026-12-13 初版，2026-12-15 修订（STT 换 Qwen3-ASR；旧 DTW/enroll 链路已清理）。
>
> 目标：PC 麦克风卫星用主流开源栈——**sherpa-onnx KWS 唤醒 + Qwen3-ASR（wyoming）转写
> + HA Assist 对话 + Wyoming Piper TTS 播报**。

## 1. 组件与分工

| 环节 | 组件 | 位置 | 端口 |
|---|---|---|---|
| 唤醒 | **sherpa-onnx KeywordSpotter**（开放词表，中文 zipformer 3M） | PC 进程内（`kws_sherpa.py`） | — |
| 拾音/录音 | sounddevice（16 kHz / 16 bit / 单声道） | PC | — |
| STT | **wyoming-whisper 容器跑 Qwen3-ASR**（`--stt-library qwen3-asr`，模型 `rhasspy/qwen3-asr-0.6b-onnx-int4-merged`，`--initial-prompt` 带家名词表） | Docker `whisper` | 10300 |
| 对话 | **HA Assist**（`conversation/process`，23 个自定义意图） | HA | 8123 |
| TTS | **wyoming-piper**（`zh_CN-huayan-medium`） | Docker `piper` | 10200 |
| 播报 | sounddevice 播放 piper 返回的 PCM | PC | — |
| 守护/自启 | `tools/pc_voice_supervisor.py` + HKCU Run | PC | — |

## 2. 一次对话的时序

```
常听（sherpa KWS 流式解码，16k 单声道；滚动环境底噪门限）
  └─ 命中关键词 → 短提示音(880Hz 90ms) → 保留最近 1.0 s 环形缓冲
       └─ 录命令（最多等 6 s 开口；语音累计 ≥0.35 s 才允许静音 0.7 s 收尾；单句最长 5 s）
            └─ Qwen3-ASR 转文字（zh；输出带标点）
                 └─ clean_stt_text 去标点/emoji/空白 → strip_wake 剥掉句首唤醒词
                      └─ HA conversation/process
                           └─ 拿回文字回复 → shorten_reply（兜底→「没听懂」）→ piper 合成 → sounddevice 播放
                                └─ 回到常听
```

要点：

- **连说 / 停一下都支持**：KWS 流式命中时词已经过去，所以保留 **1.0 s 预缓冲**
  （「棉花糖，打开书房灯」不会被切头）；唤醒后停一下再说命令也可以——预缓冲里的唤醒词由
  `strip_wake()` 剥掉，唤醒词自身的尾音不算命令已开口，语音累计 ≥ `MIN_COMMAND_SEC=0.35 s`
  才允许用 0.7 s 静音收尾（2026-12-15 修复并现场实测）。
- **播报期间停止拾音**（单线程顺序执行），避免自己的回复把自己唤醒。
- **静音 / 噪声**：Qwen3-ASR 不解 VAD；3 s 静音 0.90 s、3 s 噪声(rms 0.01) 0.38 s，都输出
  「棉花糖。」——被 `strip_wake` 剥成空命令，不会触发动作（2026-12-15 离线实测）。
- **失败回复**：HA 的「抱歉，我无法理解您的意思…」口播换成「没听懂」（4.6 s → 0.9 s，
  2026-12-15 23:51 现场实测）。

## 3. 文件

```
services\pc-voice\
├─ satellite.py        # 主流程：唤醒→录音→STT→HA→TTS；音频/配置小工具、clean_stt_text、shorten_reply
├─ kws_sherpa.py       # sherpa-onnx KeywordSpotter 封装 + 词表生成 CLI（--make-keywords）
├─ wyoming_stt.py      # Wyoming STT 客户端
├─ wyoming_tts.py      # Wyoming TTS 客户端（把回复合成 PCM）
├─ config.json         # wake_word / speak / tts_port
├─ keywords_raw.txt    # 原始词表（text2token 的输入）
├─ models\kws\         # sherpa 模型 + keywords.txt（不入库）
└─ .venv\              # Python 3.13 venv（不入库）
```

旧 DTW 链路（`kws.py` 的 MFCC/DTW、`enroll.py`、`templates/`、`negatives/`、`config.json` 的
`threshold`/`gate_threshold`/`wake_engine`）已于 **2026-12-15 清理**；现在只有 sherpa KWS + Qwen3-ASR。

`models\kws\` 用 `sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20`；
关键词文件由 `sherpa-onnx-cli text2token --tokens-type phone+ppinyin` 生成，**加词不用重训**；
启动时加载，**改词表要重启守护进程**。当前词条：`m ián h u ā t áng :2.0 #0.25 @棉花糖`。

## 4. 环境事实（2026-12-15）

- 系统 Python **3.14.4**（`py`）；sherpa-onnx 只有 cp37–cp313 轮子 → 卫星跑 miniconda 3.13.12 的 venv
  （`C:\ProgramData\miniconda3\python.exe`，`services\pc-voice\.venv`）。沙箱内 pip 无网，venv/模型要在真终端装。
- Docker（2026-12-15 `docker system df`）：4 个容器 / 4 个镜像全在用，0 卷、0 dangling、0 build cache。
  容器名仍是 `whisper`（HA 的 Wyoming 集成指向的主机名，不要随手改），里面跑的是 Qwen3-ASR。
- 模型缓存在 `whisper\data`（不入库）；当前只剩 Qwen3 的缓存，旧 Whisper small-int8 / whisper-tiny 已清。
- HA 集成「Wyoming Protocol」→ Host `whisper`、Port `10300`；STT 实体仍叫 `stt.faster_whisper`
  （程序名沿用，后端换 Qwen3 后不变）。

## 5. 验收判据（每条都要有工具输出）

1. `py tools\voice_check.py`：A 端口 / B TTS / C KWS 依赖 / E 配置与日志 / F 家居链路全 ok（只读）
2. 现场喊「棉花糖」→ 命令（连说或停一下）≥ 8/10：日志 `唤醒 → 识别 → STT 耗时 → HA 回应` 齐全
3. STT 不卡：正常命令 0.4–0.7 s。2026-12-15 现场：暂停 0.69 s、关/开书房灯 0.42/0.39 s、
   状态查询 0.44 s；离线 TTS 6/7、旧真人录音合计 3.03 s（最慢 0.57 s）
4. TTS 端到端：问「书房灯现在多亮」→ 听到答案；认不出的句子口播「没听懂」而不是 4.6 s 长句
5. 常驻：`py tools\pc_voice_supervisor.py --status` 在跑；`logs\pc-voice.log` 有最新启动
6. 别在卫星运行时另开录音（S31）

## 6. 已知限制 / 不再做

- Qwen3-ASR 输出带标点 → 由 `clean_stt_text` 处理；静音会出「棉花糖。」（被剥成空命令）。
  沉默/噪声也会跑一次 STT（0.4–0.9 s），录音门限会挡住大部分。
- **换方案先问**：Whisper 的 10–24 s 回退循环（A 矩阵 `logs\stt-matrix.txt` 调 prompt/beam 无效）→
  才换 Qwen3-ASR；SenseVoice（领域词错多）已否决并清理；以后换后端/组件前先列取舍、等确认。
- 唤醒词四处同步：`config.json` / `models\kws\keywords.txt` / `satellite.py` 的 `WAKE_WORDS` /
  `docker-compose.yml` 的 `--initial-prompt`（S33）；换词后 `tools\restart_pc_voice.ps1`
  （compose 变了会重建 whisper 容器，并重启卫星）。
- 不用 openWakeWord 训「棉花糖」；不换 HA Voice PE；暂不接 LLM fallback；暂不做回声消除（播报时不拾音）。
