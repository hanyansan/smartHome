# services —— PC 侧自研服务

本目录存放跑在电脑上的小程序，通过 MQTT / HTTP / 本地热键与 Home Assistant 交互。
每个子目录都是独立可运行的，互不依赖。

| 子目录 | 状态 | 作用 |
|---|---|---|
| `pc-voice\` | ✅ 在用（2026-12-13 起） | PC 麦克风语音卫星「棉花糖」：sherpa-onnx KWS 唤醒 → 录音 → Qwen3-ASR（wyoming，容器 whisper）→ HA Assist → piper 播报。入口 `satellite.py`，守护 `tools\pc_voice_supervisor.py` |
| `pc-media\` | ✅ 在用 | 媒体控制：`media.ps1`（SMTC / 网易云热键）+ `music_*.ps1`（HASS.Agent 自定义命令调用，实体现为 `button.pc_music_*`） |

> `voice-bridge\`（串口 → HA 的路线 S 桥）已于 2026-12-13 清理删除：
> 设备早已改走 ESPHome 直连，这条链路只剩历史价值；抓帧仍可用 `tools\vmup_monitor.py`。

## 约定

- 每个服务自带 `README.md` 说明启动方式与依赖
- 只依赖 Python 标准库 + 明确列出的小依赖（见各自 `requirements.txt`）
- 敏感凭据一律用环境变量传入（如 `HA_TOKEN`），不写进配置文件
- 日志统一写到 `logs\`（已 gitignore）
