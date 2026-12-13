# voice-snr991x —— SNR991X 离线语音工程

> ⚠️ **2026-12-13**：本项目实际在用的工程是 **`projects\cn-voice-v1\`**（17 词，
> 芯片 **SNR9902VR** + 声学模型 **CN-1.3-V00969** + 授权音色），烧录/回滚要点见
> `docs\REFERENCE.md` §11 与 `docs\SKILLS.md` S21/S22。下文里的 `projects\cn\` 是厂商示例工程（芯片 `SNR9912VR`）。

> 2026-12-08 从 `D:\projects\smarthome\语音识别\` 迁入，目录已改 ASCII 名。
> 设备用法（配网、烧录、HA 里怎么出现）见 `docs\VOICE_MODULE_GUIDE.md`。

## 1. 目录

```text
firmware\voice-snr991x\
├─ projects\cn\                # 上位机工程（入库）
│   ├─ cn.sna                  # 工程文件（JSON，唤醒词/命令词/串口/播报配置都在里面）
│   ├─ Firmware_2.0.0.bin      # 2026-06-07 编译产物（可能与 cn.sna 不一致，以重新生成为准）
│   └─ Code\                   # 业务代码片段，由 GUI 合并进 SDK 的 init\system_hook.c
│       ├─ user-function.c     # AppMain() 主循环，目前是空转
│       ├─ wake-word.c         # 唤醒回调（空）
│       ├─ command-word.c      # 命令词回调：发 UART 帧 + 音量分支
│       ├─ serial0/1/2.c       # 三个 UART 接收回调（占位）
│       ├─ timeout.c           # 超时回调（占位）
│       └─ user-header.h
├─ sdk\                        # 厂商 SDK 与工具（只读，不入库）
│   ├─ SnanerSpeechTools\
│   │   ├─ snaner-app.exe              # ★ 上位机 GUI（改唤醒词/命令词、生成、烧录）
│   │   └─ src-tauri\sdk\              # GUI 自带的 SDK 与工具
│   │       ├─ ALG_PRO_V2.3.18\        # SDK 主体（工程示例 offline_asr_alg_pro_sample）
│   │       ├─ PRO_02\                 # 另一版 SDK（工具链/分区不同，不要混用）
│   │       ├─ gcc\                    # RISC-V GCC 9.2.0 交叉编译链
│   │       ├─ UPDATE TOOL.exe         # 固件升级/烧录工具
│   │       └─ ota\ ota_9902\          # OTA 工具
├─ docs\厂商说明书-中文声控.pdf   # 厂商随箱说明书（Wi-Fi 语音控制器，7 页截图）
├─ key.json                    # 敏感：DeepSeek API key（已 gitignore，建议吊销重建）
└─ README.md                   # 本文件
```

> `sdk\` 是厂商平台的**唯一副本**：2026-12-08 已删除两个原始压缩包（657 MB
> `中文语音识别开发.rar` + 281 MB `新纳捷科技语音识别开发平台V2.3.0.7z`，共 938 MB）——
> 逐路径比对确认解压内容与 `sdk\` 一致，且磁盘上的 `vr.bin` 比包内新。
> 升级/重装前请先整目录备份 `sdk\`。

## 2. 代码是怎么生效的（重要）

`Code\*.c` **不是**一个能单独编译的工程：它们是 GUI 里的代码片段，生成时被拼进
SDK 工程 `ALG_PRO_V2.3.18\projects\offline_asr_alg_pro_sample\init\system_hook.c`
（已核对：`init\system_hook.c` 里就是 `command-word.c` + `serial0.c` + `timeout.c`
等片段按顺序拼起来的），再由 RISC-V GCC 编成 `Firmware_x.y.z.bin` 烧进芯片。

所以**改业务逻辑的正确姿势**：改 `projects\cn\Code\*.c` → 打开 GUI 打开 `cn.sna`
→ 生成/编译 → 烧录。不要直接改 `sdk\...\init\system_hook.c`（下次生成会被覆盖）。

## 3. 当前工程里已有的命令

`command-word.c` 里的 `switch` 与 `cn.sna` 的配置一致，识别到命令后通过
`vmup_port_send_char()` 发帧：

```text
F4 | <id> | FB              # cn.sna 的 uart_config
F4 | 06 | <id> | FB         # SDK 现存生成代码（第二个字节是长度）
```

| id | 口令 | id | 口令 |
|---|---|---|---|
| 1 | 巴乐巴乐（唤醒） | 7 | 减小音量 |
| 2 | 冬瓜冬瓜（唤醒） | 8 | 最大音量 |
| 3 | 播放音乐 | 9 | 中等音量 |
| 4 | 停止播放 | 10 | 最小音量 |
| 5 | 上一曲 | 11 | 最大亮度 |
| 6 | 增大音量 | 12 | 最小亮度 |

UART0 参数：**9600 / 8N1**，无校验。
真实帧格式必须实机抓包确认（`py tools\vmup_monitor.py --port COMx --raw`），
`services\voice-bridge\bridge.py` 对两种格式都兼容。

## 4. 编译与烧录

- 工程构建脚本：`sdk\SnanerSpeechTools\src-tauri\sdk\ALG_PRO_V2.3.18\projects\offline_asr_alg_pro_sample\project_file\build.bat` /
  `rebuild.bat`（会把自带 GCC 与 make 临时加进 PATH）
- 推荐流程：用 GUI 一键生成+烧录，脚本方式只在排查编译错误时用
- **烧录前把音箱底部小开关拨到右边**（说明书第 5 页："右拨动再烧录"），
  烧完拨回、重新上电
- 串口被占用时会失败：先关掉 `voice-bridge`、串口助手、IDE 的串口插件

## 5. 与 Home Assistant 的关系

两条链路，优先第一条（详见 `docs\ARCHITECTURE.md` 第 3 节）：

1. **ESPHome 直连**：设备里的 ESP8266 跑 ESPHome，HA 自动发现为
   `homeassistantvoice`，识别结果体现为 `button.*` 与 `sensor.*_ha_voice_string`。
   这条链路不需要本仓库的任何代码。
2. **串口 → PC 桥**：`services\voice-bridge\bridge.py` 解析上面的帧，
   调 HA 的 `script.voice_*`。只在需要自定义口令并让 PC 参与时用。

注意：这个芯片**不联网**，也没有 HA 令牌，任何鉴权信息都不该写进固件。

## 6. 安全

- `key.json` 含真实第三方 API 密钥：不要提交、不要贴日志/截图，建议吊销重建
- 原始压缩包已于 2026-12-08 删除（见开头说明）；`.gitignore` 的 `*.rar` / `*.7z` 规则保留，防止再次下载误入库
- 厂商 SDK 是黑盒二进制，升级前先备份整个 `sdk\` 目录
