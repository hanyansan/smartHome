# SmartHome

以 Home Assistant 为中枢的智能家居项目：**离线语音（SNR9902VR）→ HA → 小米灯 / 电脑媒体**。

## 当前状态（2026-12-13）

| 能力 | 状态 |
|---|---|
| 语音控灯 | ✅ 17 条口令：书房 / 主卧（含衣帽间）/ 走廊 / 阅读模式 / 电影模式 / 睡觉 / 全屋关灯 / 亮一点·暗一点 |
| 语音控电脑 | ✅ 播放歌曲 / 下一曲 / 上一曲 / 电脑大声点 / 小声点（HASS.Agent + Mosquitto，登录自启，无需手动开程序） |
| **PC 麦克风语音（「小豆豆」）** | ✅ 23 个意图：书房全套 + 场景模式 + 主卧/次卧 + 状态问答 + 电脑音乐/音量；sherpa-onnx KWS 唤醒（现场 5/6）、**可连说**、piper 语音回复；登录自启 + 崩溃拉起（`logs\pc-voice.log`） |
| 触发链路 | 音箱说词 → UART 帧 → `sensor.shu_fang_shuangxiangyuyin_voice_command_string` → `automation.yu_yin_kou_ling_dong_zuo` |
| 一键重烧词表 | 工程 `firmware\voice-snr991x\projects\cn-voice-v1\`（芯片 **SNR9902VR** + 声学模型 **CN-1.3-V00969** + 授权音色，见 `REFERENCE.md` §11） |

## 快速入口

| 想做什么 | 看这里 |
|---|---|
| **第一次用语音设备** | [docs/VOICE_MODULE_GUIDE.md](docs/VOICE_MODULE_GUIDE.md) |
| **PC 麦克风语音链路（小豆豆 + KWS + TTS）** | [docs/VOICE_STACK.md](docs/VOICE_STACK.md)、[docs/REFERENCE.md §12](docs/REFERENCE.md) |
| 了解整体结构与目录规范 | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| 看阶段计划与验收标准 | [docs/ROADMAP.md](docs/ROADMAP.md) |
| 灯实体 ID、集成参数、实测记录 | [docs/REFERENCE.md](docs/REFERENCE.md) |
| **踩过的坑 / 排障手册**（编码、hosts、代理、Git、WSL、令牌…） | **[docs/SKILLS.md](docs/SKILLS.md)** |
| 语音固件工程（SDK / 工程文件） | [firmware/voice-snr991x/README.md](firmware/voice-snr991x/README.md) |
| **语音→电脑控制**（HASS.Agent / MQTT） | [docs/REFERENCE.md §10](docs/REFERENCE.md)、[docs/SKILLS.md S23](docs/SKILLS.md) |
| **重新烧录词表** | [docs/REFERENCE.md §11](docs/REFERENCE.md)、[docs/SKILLS.md S21–S22](docs/SKILLS.md) |

## 日常操作

```powershell
powershell -ExecutionPolicy Bypass -File tools\boot_ha.ps1   # ★首选：起 Clash → 起 Docker Desktop → 起容器 → 等 8123
.\start.bat     # 简易启动（只 docker compose up -d；前提是 Clash 和 Docker 已在跑）
.\logs.bat      # 看日志
.\stop.bat      # 停止
```

**开机自启（推荐装一次）**：登录 Windows 后自动把 HA 拉起来，回家开电脑就能直接说话。

> ⚠️ **Clash Verge 必须一直开着**：Docker Desktop 把容器的**所有**出站流量都交给
> `127.0.0.1:7897`，关掉它不只是拉不到镜像——32 个灯会全部不可用（容器连小米云握手都会失败，
> 容器里的 `NO_PROXY` 绕不过去）。`tools\boot_ha.ps1` 会自动拉起它。
> 详见 [docs/REFERENCE.md §1.3](docs/REFERENCE.md)。

```powershell
powershell -ExecutionPolicy Bypass -File tools\install_autostart.ps1            # 只自启 HA
powershell -ExecutionPolicy Bypass -File tools\install_autostart.ps1 -Bridge COM5   # 顺带起串口语音桥（路线 S）
powershell -ExecutionPolicy Bypass -File tools\install_autostart.ps1 -Remove    # 撤销
# 日志：logs\boot.log
```

```powershell
cd services\voice-bridge
py bridge.py --list-ports   # 语音模块串口
py bridge.py --probe        # HA 里的灯
py bridge.py                # 启动桥接（需 HA_TOKEN 环境变量）
```

## 调试工具

```powershell
py tools\ha_state_watch.py --match shuangxiangyuyin   # 看语音设备发出的帧（F4 F5 <cmd> FB）
py tools\lan_find_esphome.py               # mDNS + ARP 找 ESPHome 设备
py tools\port_scan.py --discover 192.168.31   # 扫网段，找 6053(ESPHome)/80/8123(HA)
py tools\pdf_extract.py "firmware\voice-snr991x\docs\厂商说明书-中文声控.pdf"
```

## 目录速览

```text
homeassistant\    HA 运行数据（容器挂载 /config）
mosquitto\        MQTT broker 的配置与数据（config\passwd 不入库）
services\         自研服务：voice-bridge（串口 → HA，备用）；
                  pc-media（2026-12-13 的轮询方案，已被 HASS.Agent 取代，留作历史/回退）
firmware\         嵌入式固件工程：voice-snr991x（SNR991X 离线语音）
tools\            启动/运维脚本（boot_ha、install_autostart、add_ha_local_hosts）+ 调试脚本
docs\             架构、路线图、参考数据、语音指南、测试方案、踩坑手册（SKILLS.md）、说明书截图
.clinerules\      给 AI 助手的项目规则摘要（每次会话自动加载，指向 docs\SKILLS.md）
logs\             脚本日志（boot.log / hosts_fix.log，不入库）
```

> 敏感文件（`.storage/auth`、`secrets.yaml`、`key.json`、`*.db`、日志）不要外传，
> 详见 `docs/ARCHITECTURE.md` 第 7 节。
