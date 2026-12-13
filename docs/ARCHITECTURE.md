# SmartHome 目标架构（以 Home Assistant 为中枢）

> ⚠️ **2026-12-13 状态更新**：本文写作时设备还是“HA 自动发现的 `homeassistantvoice`（6 个按钮 +
> `HA Voice String`）”，实际那台是 `shuangxiangyuyin`（4 个实体，触发值是 UART 帧 `F4 F5 <cmd> FB`），
> 且已换烧 17 词固件。**当前事实以 `docs/REFERENCE.md` §3/§7/§10/§11 与 `docs/SKILLS.md` S21–S23 为准**；
> 本文的**分层设计仍有效**，涉及具体实体名/口令的部分请对照上述文档。

本文档定义项目的长期结构与分层，回答"什么东西放在哪里"。这是设计基线，
实施进度以 `docs/ROADMAP.md` 为准。**踩过的坑与排障动作集中在 `docs/SKILLS.md`
（S01–S23：编码、hosts、代理 502、Git 443、WSL、Docker 代理、令牌、小米集成、
扫不到设备、清磁盘、串口独占…），本文不复述具体命令。**

## 1. 设计原则

1. **唯一中枢**：Home Assistant 是唯一的状态与决策中心。灯、PC 音乐、场景、自动化
   全部由 HA 编排，其他组件只做"输入"或"执行"。
2. **语音不直连云端设备**：语音模块只负责离线唤醒 + 命令词识别，输出一个**命令 ID**。
   它不知道小米、不知道 HA 令牌，换设备只改 HA 侧。
3. **稳定层隔离易变层**：Xiaomi 集成生成的 `entity_id` 带设备号
   （如 `light.xiaomi_cn_2103015006_btlm2_s_2_light`），而且已知在 2027.5.0 后会变。
   因此语音/外部调用**一律不直接引用这些 ID**，只引用我们自己的 `script.*` / `scene.*`
   稳定层。
4. **厂商 SDK 只读**：Snaner SDK 与工具链是黑盒二进制，单独隔离，不在里面做业务改动；
   业务代码只在"工程目录 + 桥接程序"里。
5. **可回退**：每一步都有备份，配置变更前先复制。

## 2. 目标目录结构

```text
D:\projects\smarthome\
├─ README.md                     # 项目入口索引（一页纸，指向各子文档）
├─ docker-compose.yml            # HA 服务编排（后续加入 mosquitto）
├─ start.bat / stop.bat / logs.bat   # 简易快捷方式（完整启动用 tools\boot_ha.ps1）
├─ .gitignore                    # 排除运行数据与密钥
│
├─ homeassistant\                # HA 运行数据（容器挂载 /config）
│   └─ config\
│       ├─ configuration.yaml
│       ├─ automations.yaml      # 自动化：语音脚本调用、PC 媒体联动
│       ├─ scripts.yaml          # ★ 稳定层：voice_light_* 等
│       ├─ scenes.yaml
│       ├─ themes\               # 空目录（.gitkeep），configuration.yaml 有 include
│       ├─ secrets.yaml          # 不入库
│       └─ custom_components\xiaomi_home\
│
├─ services\                     # 自研服务（PC 侧运行，可以后 Docker 化）
│   ├─ pc-voice\                 # ★ PC 麦克风语音卫星（小豆豆）：satellite / kws* / wyoming_*
│   │   ├─ models\kws\           # sherpa-onnx KWS 模型 + keywords.txt（不入库）
│   │   └─ .venv\                # Python 3.13（sherpa 只有 cp313 轮子，不入库）
│   ├─ pc-media\                 # 媒体控制：media.ps1 + music_*.ps1（HASS.Agent 自定义命令调用）
│   └─ voice-bridge\             # 备用链路（路线 S）：串口 → HA/MQTT
│       ├─ bridge.py
│       ├─ config.json
│       ├─ requirements.txt
│       └─ run-bridge.bat
│
├─ firmware\                     # 嵌入式固件工程（只放固件相关）
│   └─ voice-snr991x\            # ✅ 已从 "语音识别\" 迁移（2026-12-08）
│       ├─ projects\cn\          # 用户工程：cn.sna + Code\* + Firmware_*.bin
│       ├─ sdk\                  # SnanerSpeechTools + SDK/工具链（大体积，不入库）
│       ├─ docs\                 # 厂商说明书 PDF
│       └─ key.json              # 敏感：已 gitignore，建议吊销重建
│
├─ tools\                        # 启动/运维 + 调试脚本（Python 脚本只用标准库+可选 pyserial）
│   ├─ boot_ha.ps1               # ★ 首选启动：起 Clash → 起 Docker → compose up → 等 8123
│   ├─ install_autostart.ps1     # 注册登录自启计划任务 SmartHome-BootHA
│   ├─ add_ha_local_hosts.ps1    # 把 homeassistant.local 写进 hosts（小米 OAuth 必需）
│   ├─ update_wsl.ps1            # 提权装 WSL2 引擎（分段下载 + msiexec）
│   ├─ install_docker_ha.ps1     # 提权启用 WSL 功能 + 装 Docker Desktop（一次性）
│   ├─ install_git.ps1           # 提权装 Git for Windows（GitHub 直下 + Inno 静默装）
│   ├─ port_scan.py / lan_find_esphome.py   # 扫网段 / mDNS 找 ESPHome 设备
│   ├─ vmup_monitor.py           # 串口抓帧（验证语音模块 UART 输出）
│   ├─ ha_state_watch.py         # 盯 HA 实体状态变化（学习语音值的取值）
│   ├─ pc_voice_supervisor.py    # ★ 卫星守护：单实例锁 + 崩溃拉起 + logs\pc-voice.log
│   ├─ install_pc_voice_autostart.ps1  # 登录自启（HKCU Run，写不进回退启动文件夹）
│   ├─ setup_voice_stack.ps1     # 一键装：piper 容器 + 3.13 venv + KWS 模型 + 自检
│   ├─ voice_check.py            # 语音栈自检（端口 / TTS 合成 / KWS 依赖 / 配置与日志）
│   └─ pdf_extract.py            # 导出 PDF 文字层与截图（无 OCR 也能读说明书）
│
├─ docs\                         # 项目文档
│   ├─ ARCHITECTURE.md           # 本文件
│   ├─ ROADMAP.md                # 阶段与验收
│   ├─ VOICE_MODULE_GUIDE.md     # ★ 语音设备说明书解读 + 使用步骤
│   ├─ VOICE_STACK.md            # ★ PC 语音栈设计（KWS + Whisper + HA + Piper）与实测
│   ├─ SKILLS.md                 # ★ 踩坑卡片 S01–S28（症状/根因/做法/验证/别再这样做）
│   ├─ voice-manual\             # 说明书文字层 + 33 张截图（3.3 MB 证据留档）
│   └─ REFERENCE.md              # 环境实测、32 个灯实体 ID、集成参数、协议记录
│
├─ .clinerules\                  # Cline 每次会话自动加载的项目规则（红线 6 条 → 指向 docs\SKILLS.md）
│
└─ logs\                         # 脚本日志：boot.log / hosts_fix.log（不入库）
```

### 迁移对照表（✅ 已于 2026-12-08 执行）

| 原位置 | 现位置 | 状态 |
|---|---|---|
| `语音识别\` | `firmware\voice-snr991x\` | ✅ 已移动 |
| `语音识别\cn\` | `firmware\voice-snr991x\projects\cn\` | ✅ 已移动（`cn.sna` 内无绝对路径，安全） |
| `语音识别\开发平台软件\` | `firmware\voice-snr991x\sdk\` | ✅ 已移动（内含 `SnanerSpeechTools\snaner-app.exe`） |
| `语音识别\中文声控使用说明 副本.pdf` | `firmware\voice-snr991x\docs\厂商说明书-中文声控.pdf` | ✅ 已移动并提取截图 |
| `语音识别\key.json` | 原地保留 + `**/key.json` 已 gitignore | ⚠️ 待吊销（移入 `backups\secrets\` 时按需建目录） |
| `语音识别\中文语音识别开发.rar` (657 MB) | — | ✅ 已删除（2026-12-08），见下注 |
| `PROJECT_OVERVIEW.md` | `docs\REFERENCE.md` §8（集成参数与实体统计） | ✅ 已合并并删除（2026-12-08） |

> 两个厂商原始压缩包（657 MB `中文语音识别开发.rar` + 281 MB `新纳捷科技语音识别开发平台V2.3.0.7z`，
> 共 938 MB）已于 2026-12-08 删除。判据：746 / 5973 条路径逐条比对，解压内容与
> `sdk\SnanerSpeechTools\` 一致（唯一差异是压缩包内中文文件名被存成 `_` 占位）；
> 且磁盘上的 `vr.bin`（10304 B）比包内（2732 B）新，说明 `sdk\` 才是活副本。
> `.gitignore` 的 `*.rar` / `*.7z` 规则**保留**，防止再次下载时误入库。

> 建议用 ASCII 目录名（`voice-snr991x`）：Snaner 的 Makefile/GCC 在 Windows 下对
> 中文路径与空格容易出错，现有中文路径能编译属于运气。

## 3. 分层与数据流

设备是**双芯片**（2026-12-08 由厂商说明书截图确认）：ESP8266 跑 ESPHome + SNR991X 跑离线识别。
因此有两条数据链路，**优先用路线 W**。

### 路线 W（首选：Wi-Fi → ESPHome 原生集成，不需要 PC）

```text
[感知层]  SNR991X 离线识别（唤醒词 + 命令词）
             ↓ 芯片间 UART（厂商固件内部处理，我们不碰）
[联网层]  ESP8266 / ESPHome（设备名 homeassistantvoice, d1_mini）
             ├─ button.*                  全音量/最低音量/音量±/提醒/警告
             └─ sensor.*_ha_voice_string  ★ 每句口令都改值
                  ↓ ESPHome 原生 API（局域网，双向）
[中枢层]  Home Assistant
             ├─ automation（trigger: state on HA Voice String + 值判断）
             ├─ script.voice_*      稳定层（唯一对外入口）
             └─ 集成：esphome / xiaomi_home / mqtt（P2）
                  ↓
[执行层]  小米灯 / 开关 /（未来）PC 音乐
```

### 路线 S（备用：串口 → PC 桥 → HA）

```text
[感知层]  SNR991X UART0 9600 8N1，帧 F4 F5 <cmd_id> FB（待抓包确认）
             ↓ USB 串口
[适配层]  services\voice-bridge\bridge.py
             ├─ 帧解析 → cmd_id → 去重 → 查 mapping
             └─ REST 直连 HA | MQTT 发布
                  ↓
[中枢层]  Home Assistant（同上，仍然只调 script.voice_*）
```

区别只在**适配层放在哪里**：路线 W 由厂商 ESPHome 固件完成（PC 可关机），
路线 S 由我们的 Python 程序完成（PC 必须开机，串口独占）。
HA 侧配置完全一致——这正是"稳定层只暴露 `script.*`"的价值。

**为什么语音只调 `script.*`**：`script` 是我们自己的实体，名字由我们固定；
内部再调 `light.*`。Xiaomi 集成升级导致实体 ID 变化时，只改 script 内部一行，
语音映射表不用动。

## 4. 传输方式选择

### 4.1 前提：这套系统只在"你在电脑前"时工作（2026-12-08 用户确认）

用户的实际场景：

- 回家 → 开电脑 → 在书房用这个小语音装置控灯；
- 日常简单开关灯用**客厅的小米语音助手**，它离书房远，所以才买了这个装置。

HA 本身跑在**这台 Windows 机器的 Docker 里**，于是：

| 时间 | PC | 客厅小米助手 | 本项目（HA + 语音装置） |
|---|---|---|---|
| 回家、开电脑、在书房 | 开 | 可用（但远） | **可用**（HA 容器 + 桥都在跑） |
| 不在书房 / PC 关机 | 关 | 可用 | 不可用 |

结论：**"PC 必须常开"这条劣势对路线 W 和路线 S 是同等的**——因为 HA 就在这台 PC 上。
路线 W 原本的硬优势是"PC 可关"，但那要求 HA 跑在常开设备上（HA Green / NAS / 树莓派）；
在家用场景下两条路线的运行前提**完全重合**，取舍只看两件事：

1. 口令能不能自定义（能不能说"书房""调到一半亮"）；
2. 要不要担烧录风险。

**与小米助手的分工**（很重要，别做重复功能）：日常"开灯/关灯"交给客厅小米助手；
这个装置负责小米助手做不到的：**书房灯、精确亮度、氛围灯、回家/离家场景**，以后的电脑音乐。

> 落地方式：开机自启见 `tools\install_autostart.ps1`（登录 20 秒后自动
> `tools\boot_ha.ps1`），所以"开电脑→能说话"应该是自动的，不用手点三个东西。

### 4.2 传输对比

| 阶段 | 传输 | 优点 | 缺点 |
|---|---|---|---|
| **路线 W（现有能力）** | 设备自带 **ESPHome → HA 原生 API** | 零代码、零风险、局域网直连，不用 PC 上的额外进程 | 只能用出厂固件里已有的口令；值格式需实测 |
| 路线 S-1（串口） | 串口 → Python 桥 → **HA REST API** | 口令完全自定义（12 条）；改动可见可控 | 桥必须在跑，串口独占；要烧录一次固件 |
| 路线 S-2（串口） | 串口 → Python 桥 → **MQTT** → HA | 可重试/去重/多订阅者，HA 重启不丢事件 | 要加 mosquitto 容器 + MQTT 集成 |
| P3 独立硬件 | 串口 → ESP32/网桥 → MQTT | 彻底脱离 PC | 需要额外硬件与固件 |

推荐顺序（按这个场景改过）：

1. **先花 30 分钟做路线 W 的验证**（不烧录、零风险）：设备出现在 HA 后，
   说几句看 `HA Voice String` 到底给什么值。够用就停在 W。
2. 一旦发现缺口令（大概率：没有"书房"，也没有"亮度调到 50%"）→ **直接转路线 S-1**。
   反正 PC 和语音装置的使用时间本来就重合，"必须开 PC"不再是成本。
3. S-2 的 MQTT 只在 HA 频繁重启/事件丢失时才值得加；P3 与当前场景无关（PC 开着才有意义）。


## 5. PC 音乐播放方案对比（**后期 TODO，不阻塞当前进度**）

> 2026-12-08 用户确认：电脑音乐是后期任务，先专注语音模块控灯。以下保留备选。

| 方案 | 做法 | 语音"播放音乐/上一曲/音量"如何实现 | 评价 |
|---|---|---|---|
| A. HASS.Agent | Windows 装 HASS.Agent，通过 MQTT 暴露 `media_player`（Windows 媒体会话）+ 传感器 + 命令 | 直接 `media_player.media_play_pause` / `volume_set` | **最快**，控制的是你电脑上正在用的播放器（QQ 音乐/网易云/Spotify）；需要 MQTT |
| B. Music Assistant | `ghcr.io/music-assistant/server` 容器 + HA 集成；Windows 上跑 Squeezelite/Snapclient 当播放器 | 语音可"播放某歌/某歌单"，HA 侧统一媒体库 | 目标形态最好，但组件多、需要音乐库/流媒体账号 |
| C. 自研 Python 代理 | `services\pc-media\` 用 python-mpv/pygame 播本地目录，暴露 MQTT `media_player` | 完全可控 | 维护成本最高，播放器体验差 |

推荐：**先 A 打通"语音→HA→电脑出声"，等 B 有明确需求（点歌、多房间）再上**。
C 只在 A/B 都不满足时考虑。

## 6. 命名与配置约定

- 稳定层脚本命名：`script.voice_light_all_on` / `script.voice_light_all_off`
  / `script.voice_light_all_bright` / `script.voice_light_all_dim`
  / `script.voice_media_play_pause` / `script.voice_media_next` / `script.voice_media_volume`
- 区域：HA 的 `core.area_registry` 已有 客厅/餐厅/走廊/卧室/书房/门口/次卧，
  后续给设备补 `area_id`，script 才能按区域执行。
- 响应播报：语音模块自带 TTS 播报（`cn.sna` 里已配置唤醒回复/命令回复），
  P1 阶段不做 HA 回传；P2 可让 HA 通过 MQTT 回发一句话给模块播放。
- 端口占用：HA `8123`（compose 里是 bridge + `"8123:8123"` 端口映射，**不是** host 网络）、
  Mosquitto `1883`（P2 再加）、
  桥程序串口 `COMx` 独占（不能和串口助手同时开）。

## 7. 安全与版本管理

1. **仓库已于 2026-12-08 初始化并完成首次提交**：`git init -b main` + 提交 `725403d`
   （Git 2.56.1，用 `tools\install_git.ps1` 装的；身份 `hanyansan <hanyansan126@126.com>` 只写在仓库局部配置）。
   **只用根目录那一份 `.gitignore`**（已经写好），不要在这里再抄一份——两份必然漂移。
   首次提交实测：入库 **152 个文件 / 61317 行 / 4.79 MB**，`.storage`、`key.json`、`sdk/`、`*.bin`、`logs/`、`themes/`（除 `.gitkeep`）全为 0 个。
   它挡住的类别：

   - HA 运行数据：`homeassistant/config/` 下的 `.storage/`、`*.db`、`*.log*`、`secrets.yaml`、`deps/`、`.cache/`、`tts/`、`.cloud/`
   - 厂商 SDK 与固件产物：`firmware/**/sdk/`、`firmware/**/*.bin`、`firmware/**/*.7z`、`firmware/**/output/`、`*.rar`
     （原始压缩包已于 2026-12-08 删除，规则保留以防再次下载；`sdk/` 现在是厂商平台的**唯一副本**，别删）
   - 凭据：`**/key.json`、`*.pem`、`*.crt`、`services/voice-bridge/config.local.json`
   - 日志与备份：`logs/`、`*.log`、`backups/`
   - Python：`__pycache__/`、`*.pyc`、`.venv/`

2. 真实密钥处理：`firmware\voice-snr991x\key.json` 里曾是**已暴露的 DeepSeek 密钥** ——
   ✅ 2026-12-08 用该密钥调 `api.deepseek.com/user/balance` 返回 **401 Unauthorized**，
   确认已吊销（文件保留作 SDK 示例，`.gitignore` 用 `**/key.json` 挡住，从未入库）。
   桥程序需要 HA 令牌时用环境变量 `HA_TOKEN` 覆盖 `config.json`，不要把长期令牌写进入库文件。
   `.gitignore` 已用 `**/key.json` 把它挡在仓库外。

3. **`homeassistant.local` 依赖的两处本机设置**（2026-12-08 踩过坑，`tools\add_ha_local_hosts.ps1`
   一次性搞定：幂等、自提权、写完回读校验）：
   - **hosts 4 条记录**：`homeassistant.local` + Docker Desktop 的 `host.docker.internal` /
     `gateway.docker.internal` / `kubernetes.docker.internal`。后三条曾被"整文件重写"抹掉过，
     脚本现在一起补齐。**别再用 `Set-Content` 直接重写整个 hosts**：Defender 会锁 hosts，
     写入失败时文件已被截断 —— 实测把 hosts 写成了 **0 字节**；脚本改成"先备份 → 写 `.tmp-write`
     → `Move-Item -Force` 原子替换"，失败可重试且原件不丢。
   - **系统代理旁路加 `*.local`**：Windows 的 `<local>` 只匹配**不带点**的主机名，
     `homeassistant.local` 带点仍会发给 Clash（`127.0.0.1:7897`）→ 返回 **502**，OAuth 回调必挂。
     症状特征：走 IP `http://192.168.31.212:8123/` 是 200，走域名就是 502 → 就是代理问题。

## 8. 关键问题清单（2026-12-08 更新）

### 已解决

| # | 问题 | 结论 |
|---|---|---|
| 1 | 语音设备到底是什么？ | **ESP8266(ESPHome) + SNR991X 双芯片**，HA 自动发现为 `homeassistantvoice`/`d1_mini`，见 `docs\VOICE_MODULE_GUIDE.md` |
| 2 | 识别结果怎么进 HA？ | 不用串口！设备自己发 ESPHome 事件：`button.*` 按下 + `sensor.*_ha_voice_string` 状态变化 |
| 3 | 是否同意迁移目录？ | ✅ 已执行：`语音识别\` → `firmware\voice-snr991x\`（内部再分为 `projects\cn`、`sdk`、`docs`） |
| 4 | 电脑音乐何时做？ | 后期 TODO，不阻塞；方案 A（HASS.Agent）优先 |

### 待验证（需要设备通电 + HA 运行）

| # | 问题 | 影响 |
|---|---|---|
| 1 | `HA Voice String` 的取值格式（中文口令 / 数字 ID） | 决定自动化怎么写（`tools\ha_state_watch.py` 实测） |
| 2 | 固件自带口令表是否含"最大亮度/最小亮度" | 没有就只能走路线 S（改固件烧录） |
| 3 | 串口是否同时输出 `F4 xx id FB` 帧 | 决定 `voice-bridge` 能不能作为第二条链路 |
| 4 | 设备放哪个房间、谁供电、是否要 PC 常开 | 决定后续是否做 MQTT/独立硬件 |
| 5 | 语音控制"全部灯"还是先指定一两盏 | script 粒度（当前 6 个脚本含 `all` 和客厅） |
| 6 | 是否要设备断网可用（纯局域网） | ESPHome 本身是局域网，但要断网实测确认 |
