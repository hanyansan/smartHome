# 路线图与验收标准

结构设计见 `docs/ARCHITECTURE.md`，设备使用见 `docs/VOICE_MODULE_GUIDE.md`，
实测数据见 `docs/REFERENCE.md`，踩坑见 `docs/SKILLS.md`。

## ✅ P0 已完成（2026-12-08）：摸清设备与结构

- 读懂厂商说明书 PDF（截图逐张看过），确认设备是 **ESP8266(ESPHome) + SNR991X 双芯片**
- 目录迁移：`语音识别\` → `firmware\voice-snr991x\{projects\cn, sdk, docs}`
- 稳定层脚本：`homeassistant\config\scripts.yaml` 里 6 个 `script.voice_light_*`
- 工具链：`tools\pdf_extract.py`（读说明书）、`tools\ha_state_watch.py`（学语音值）、
  `tools\vmup_monitor.py`（抓串口帧）、`tools\lan_find_esphome.py` + `tools\port_scan.py`（找设备）
- 备用桥：原 `services\voice-bridge\` 已于 2026-12-13 清理；抓串口帧仍用 `tools\vmup_monitor.py`

## ✅ P0.5 已完成（2026-12-08 22:57）：恢复 HA 运行环境

发现本机 **Docker Desktop 早已被卸载、WSL 未启用**，`start.bat` 完全不可用。实际踩了 6 个坑（前 5 个细节见 `docs/REFERENCE.md` §1.1 / §1.3，第 6 个见本节末尾"小米集成已恢复"）：

- ✅ 启用 `Microsoft-Windows-Subsystem-Linux` + `VirtualMachinePlatform`（DISM）并重启 ——
  但**启用可选功能不等于有 WSL2 引擎**，`wsl.exe` 仍是桩，报 `must be updated`
- ✅ 重装 **Docker Desktop 4.102.0**（docker CLI 29.10.1）
- ✅ `tools\update_wsl.ps1` 装 WSL2 引擎（3.0.5.0）：`wsl --update`（Store 路径）与
  `winget install Microsoft.WSL` 在本机都会**永久挂死**（无网络无 CPU），改为下 GitHub 官方 MSI
  （350 MB，6 段并行 + `copy /b` 拼接 + 字节数校验）+ `msiexec /qn`
- ✅ 网络：本机直连 **Docker Hub 不通**、国际带宽仅 ~350 KB/s；开 **Clash Verge**
  （`127.0.0.1:7897`）后 3.5 MB/s，并把代理写进 Docker Desktop 设置
- ✅ 镜像源：`ghcr.nju.edu.cn` 返回 **502**，改回官方 `ghcr.io/home-assistant/home-assistant:stable`
- ✅ 网络模式：`host` → `bridge` + `8123:8123`（Docker Desktop 的 host networking 要在 GUI 里
  单独启用，重装后会重置；表现为容器内 8123 在听、Windows 访问不到）
- ✅ 计划任务 `SmartHome-BootHA` 实跑 `LastTaskResult = 0`，`logs\boot.log` 记录
  `Home Assistant is up: HTTP 200` → **开机自启已生效**

验收 ✅：`docker ps` 有 `homeassistant` 容器，http://localhost:8123 返回 200。

✅ **小米集成已恢复（2026-12-08 23:25，用户在 UI 里手动重新登录）**：564 个实体 / **32 个 light 全部注册成功**，
`home-assistant.log` 里除一条会自愈的证书 ERROR 外无报错，也没有 `Error setting up entry Xiaomi`。
这次踩到的第 6 个坑是「**登录成功也会失败**」：Docker Desktop 把容器**所有**出站流量在网络层转给
`127.0.0.1:7897`，Clash 没运行时容器连裸 TLS 都握不上手（`Cannot connect to host ha.api.io.mi.com:443
ssl:default [None]`），容器里的 `NO_PROXY` **无效** → `tools\boot_ha.ps1` 已改为**检测不到 7897 就自动
拉起 Clash Verge**。完整时间线与自查命令见 `docs/REFERENCE.md` §1.3 / §1.4。

## ✅ P1 已完成（2026-12-13）：语音真的控灯

**实际结果**（详见 `docs\REFERENCE.md` §3 / §7 / §10、`docs\SKILLS.md` S21–S23）：

- 设备：`shuangxiangyuyin`，ESP8266(ESPHome) + **SNR9902VR**，IP `192.168.31.188`，串口 `COM6`
- HA 接入：**手动**添加 ESPHome（Docker bridge 收不到 mDNS，没有"已发现"卡片）
- 烧录：用 `SnanerSpeechTools 2.3.0` 把 **17 条命令词**烧进模块（芯片选 `SNR9902VR`、
  声学模型 `CN-1.3-V00969`、授权音色）→ 上电播「启动」
- 触发：`sensor.shu_fang_shuangxiangyuyin_voice_command_string` 的值变化，
  值形如 `F4 F5 0D FB`；**工具按列表顺序重编号**（唤醒 `01`，命令 `02`–`12`）
- 已落地：`automation.yu_yin_kou_ling_dong_zuo` 把 17 个帧映射到
  书房 / 主卧（含衣帽间）/ 走廊 / 阅读模式 / 电影模式 / 睡觉 / 全屋关灯 / 电脑媒体与音量
- 电脑侧：媒体控制走 **HASS.Agent + Mosquitto**（2026-12-13 起），自研 `services\pc-media\`
  保留作回退

> 下面这段是 2026-12-08 写的原始计划与验收，**保留作历史对照**（其中"6 个按钮 + `HA Voice String`"
> 与实际不符，见 `REFERENCE.md` §3）。

前置：设备通电 + 配网。**其余全通了**（HA 启动、长期令牌、REST 控制链路
✅ 2026-12-08 23:54 实测：`bridge.py --probe` 拿到 **32 个 light 实体**，见 `docs\REFERENCE.md` §10）。

场景前提（2026-12-08 确认）：**回家开电脑 → 在书房用这个装置**；HA 也在这台 PC 上。
所以重点是把**书房**口令做实，模糊的"开灯/关灯"留给客厅小米助手。

验收：
1. HA「设备与服务」里出现 `homeassistantvoice`（ESPHome），设备页能看到 6 个按钮 + `HA Voice String` 传感器
2. 说「小肚小肚 → 最大音量」，`HA Voice String` 的值发生变化，且
   `py tools\ha_state_watch.py --match voice` 能抓到真实取值
3. 写一条自动化：值包含"最大亮度" → 调 `script.voice_light_all_bright`，客厅灯到 100%
4. 实测值、真实实体 ID 记入 `docs\REFERENCE.md`
5. ✅ **开机即用**：登录 Windows 后 20 秒内 HA 自动就绪（`tools\install_autostart.ps1`
   已注册计划任务 `SmartHome-BootHA`，2026-12-08 实跑 `LastTaskResult=0`，
   日志在 `logs\boot.log`；`boot_ha.ps1` 会先自动拉起 Clash Verge
   （容器出站全部经过它，不拉起就一个灯都读不到，见 `REFERENCE.md` §1.3））

若第 2 步发现固件没有"亮度/书房"类口令 → 转 P1'（唯一需要改固件的分支），
此时"必须开 PC"已不是代价（见 `docs\ARCHITECTURE.md` 4.1）。

## ✅ P1' 已完成（2026-12-13）：改固件加口令（路线 S）

**结果**：17 词词表已烧录成功，工程文件 `firmware\voice-snr991x\projects\cn-voice-v1\cn-voice-v1.sna`。
踩坑与正确做法固化在 `docs\SKILLS.md` **S21**（芯片型号 `SNR9902VR` + 声学模型 `CN-1.3-V00969` +
授权音色；底部开关与 BOOT 无关）和 **S22**（工具按列表顺序重编号，不按 `.sna` 的 `cmd_XXX`）。

> 原计划的步骤保留如下，作为**背景资料**（实际执行时的分支与它不同）。

- 拨底部开关到右侧 → 进烧录模式（PDF 第 5 页："右拨动再烧录"）
- 用 `firmware\voice-snr991x\sdk\SnanerSpeechTools\snaner-app.exe` 打开
  `firmware\voice-snr991x\projects\cn\cn.sna`，确认/补全 12 条命令，生成并烧录
- 烧完把开关拨回、重新上电；若 Wi-Fi 配置丢失就重新配网
- 若串口同时输出 VMUP 帧，可用 `py tools\vmup_monitor.py --port COM6 --raw` 抓帧验证（原串口桥 2026-12-13 已清理）

验收：口头说"最大亮度"时，HA 里出现可识别的值，或 `script.voice_light_all_bright` 被调用。

## 🚧 P5 语音入口改造：麦克风 + 本地 STT（2026-12-13 起，进行中）

**动机**：SNR9902 是 KWS 芯片，改词必须重烧（当天烧了两次才成功），且无法理解任意说法。
用户决定换方向：**麦克风只做输入，判断全部交给 HA（将来也可交给 DSH）**。

### 已打通（有实测）

> 2026-12-13~15 的演进记录（保留作历史）；当前设计以 `docs/VOICE_STACK.md` 为准——
> DTW/Whisper/SenseVoice 的旧代码与缓存已于 2026-12-15 清理，STT 现为 Qwen3-ASR。

| 环节 | 状态 | 证据 |
|---|---|---|
| 本地 STT | ✅ `whisper` 容器（`rhasspy/wyoming-whisper`，10300，模型 `small-int8`，带领域提示词） | 用样本 wav 转出「欢迎使用…唤醒我」 |
| HA 管道 | ✅ 「语音助手」pipeline：语言 `zh`、`stt.faster_whisper`、`conversation` 中文 | `assist_pipeline.pipelines` |
| 文字 → 意图 → 执行 | ✅ 内置中文意图 | 「打开书房灯」→ 氛围灯 off→on，回复「书房灯已打开」 |
| 浏览器麦克风 | ✅ | 识别 3 次里 2~3 次准 |
| 唤醒检测代码 | ✅ `services\pc-voice\{kws,enroll,satellite,wyoming_stt}.py` | 离线自检：模板 0.42~0.52 / 负样本 0.69~0.82，阈值 0.606 |
| 端到端（喊醒 → 说话 → HA 执行） | ✅ 2026-12-13 21:18 | 两次唤醒距离 **0.466 / 0.478**（阈值 0.606）；识别「打开书房灯」→ HA 回「书房灯已打开」。**未触发重录模板**（判据 0.58） |
| 场景口令（自定义意图） | ✅ 2026-12-13 21:22 | 「阅读模式」「电影模式」「我要睡觉了」「放首歌」各回自己的话并执行；电影模式顺带修掉色温 2700 越界（见 `SKILLS.md` S24） |
| 唤醒词换成「小豆豆」 | ✅ 2026-12-13 22:11 | 自然语速现场 **9/10**，距离 **0.379–0.471**（阈值 0.58、模板 5 个）。2 音节的「豆豆」实测 0.554 + 漏 1/8 被否（`SKILLS.md` S25） |
| 软门（DTW 粗筛 + STT 复核） | ✅ 2026-12-13 22:26 | 0.540 直接唤醒；0.616 进软门、whisper 听成「调到的」被拦下 |
| 场景口令扩展（17 个新意图，累计 23） | ✅ 2026-12-13 22:22 | 最亮/最暗/暖/冷/氛围灯开/关/游戏/影音/全屋关/主卧开/主卧关/书房状态问答，逐句 REST 实测 |
| 电脑音乐按键 | ✅ 2026-12-13 22:22 | 下一曲/上一曲/声音大/声音小/暂停 → 5 个 `button.pc_*` 时间戳同为 22:22:49 |
| 开机常驻（登录自启 + 崩溃拉起 + 日志） | ✅ 2026-12-13 22:33 | HKCU Run 值 `SmartHome-PCVoice` = `pythonw.exe tools\pc_voice_supervisor.py`；日志 `logs\pc-voice.log` 有「常听中…」；杀掉 satellite（code=9）→ **3 s 后新 pid 拉起**（测试日志里 29644 → 5888，见 `SKILLS.md` S27）；同晚 22:36 守护态现场两遍「小豆豆」距离 **0.523 / 0.514**（阈值 0.58，未走软门），日志有 `★ 唤醒` |
| 语音栈升级（sherpa KWS + piper TTS） | ✅ 2026-12-13 23:25 | 设计见 `docs\VOICE_STACK.md`；`piper` 服务（10200，zh_CN-huayan-medium）、`wyoming_tts.py`、`kws_sherpa.py`（开放词表）、satellite 双引擎 + **1 s 预缓冲（连说）**；**现场 6 喊 5 中**（小豆/豆豆/小豆豆 三种词条都触发）、一次说完被接住、同一轮 `播报 2.6s`；`wake_engine=sherpa` 已是默认，卫星跑 3.13 venv（`SKILLS` S28/S29） |
| 唤醒词换「棉花糖」+ 提示词同步 | ✅ 2026-12-15 | 候选迭代后定「棉花糖」；同步 `config.json` / `models\kws\keywords.txt` / `satellite.py` 的 `WAKE_WORDS` / whisper `--initial-prompt`；现场可唤醒；Whisper 对 TTS `棉花糖` 转写正确 |
| 唤醒后录音/门限修复 + 工具化 | ✅ 2026-12-15 | 预缓冲不再当命令已开口；说话门限改最近约 6 s 帧 RMS 的 20 分位滚动（下限 0.004）；`strip_wake` 拆 sherpa/DTW 词表；新增 `tools\restart_pc_voice.ps1`、`voice_check.py` F 段（Clash/HA/32 灯/只读查询）；22:35 启动日志 `环境噪声 rms=0.0013 → 说话门限 0.0040` |

### 下一步（2026-12-15 更新）

> **交接给新会话的当前优先项（2026-12-15 23:59）**
> - ✅ **PC 语音 STT 已收口（2026-12-15 23:50 现场实测）**：
>   - 方案：`docker-compose.yml` 用 **Qwen3-ASR**（`--stt-library qwen3-asr --language zh
>     --initial-prompt "<完整家名词表>"`，模型 `rhasspy/qwen3-asr-0.6b-onnx-int4-merged`
>     在 `whisper/data`）。Whisper 10–24s 是解码回退循环，`--vad-filter` 只解决静音/噪声空转；
>     A 矩阵（`logs\stt-matrix.txt`）证明调 prompt/beam 无效；SenseVoice 领域词错多已否决并清理。
>   - 离线复测：TTS 6/7（只错「暗一点」→「糖按一点」）、旧真人录音合计 3.03s（最慢 0.57s）；
>     静音/噪声输出「棉花糖。」会被 `strip_wake` 剥空。
>   - 现场：23:47「棉花糖」→停一下→「暂停」STT **0.69s**；关/开书房灯 0.42/0.39s；23:49 重启后
>     `clean_stt_text` 生效（识别带 `→` 清理结果），23:50「书房灯现在多亮」STT **0.44s**、
>     HA 回亮度状态。唤醒后停顿截断修复（`MIN_COMMAND_SEC=0.35s`）已一并验证。
> - **下一步（按用户既定顺序）**：① ✅ 缩短失败回复（`shorten_reply` 已生效：2026-12-15 23:51:14
>   实测 HA 兜底回复 → 口播「没听懂」0.9 s）→ ② TTS 语气/音色 → ③ 常用固定短回复缓存。
> - **下一阶段优先（用户 2026-12-15 提出）**：把「棉花糖」唤醒做得更好——目前没有量化基线。
>   先测：连喊 20 次成功率、不同距离/音量/环境噪声、播报中/电视声误唤醒；再评估 KWS 词条/阈值、
>   模型/引擎（Porcupine、openWakeWord 等）。**换引擎前先列取舍问用户**。
> - **2026-12-15 清理（已完成）**：删旧 DTW 链路（`kws.py`/`enroll.py`/`templates/`/`negatives/`、
>   `satellite.py` 的 `run_dtw`/`--wake-engine`/软门、`config.json` 旧键、`voice_check.py` 离线段、
>   `kws_sherpa.py --test-dir`）；删旧 Whisper 缓存（small-int8、whisper-tiny，约 245 MB；`whisper/data`
>   只剩 Qwen3）；文档同步（VOICE_STACK 重写、REFERENCE §12、README、services/README、AGENTS、SKILLS 标注）；
>   Docker 实测 4 容器/4 镜像全在用、0 dangling/0 卷/0 build cache，无需 prune。
> - 所有改动仍未提交（`git status`）——收尾时一起提交。约定：换方案先问、先列取舍（2026-12-15）。

0. ✅ **Docker 瘦身 + 压 vhdx（2026-12-14 实测收口）**：`docker system df -v` 显示 4 个镜像全在用
   （whisper 3.17 GB / HA 3.65 GB / piper 840 MB / mosquitto 42.4 MB；容器可写层合计 ~51 MB；
   卷 0、build cache 0）→ **无物可删**，`prune -a` 跳过。新增 `tools\compact_docker_vhdx.ps1`
   （`docker compose stop` → `docker desktop stop` → `wsl --shutdown` → `Optimize-VHD -Mode Full`），
   把 `docker_data.vhdx` 从 **9.01 GB 压到 9.00 GB（只回收 0.01 GB）**。昨天「空洞 4–6 GB /
   可到 3–4 GB」的估算不成立；要再小只能换小镜像（whisper / HA），另开话题。
   重启后 HA 8123=200、`py tools\voice_check.py` 全 ok（详见 `SKILLS.md` S30）
1. **回复的声音还难听**（用户 2026-12-13 原话「语气有点难听」）：三选一 ——
   ① Edge-TTS 晓晓（最自然，需联网）② Win11 神经语音包（全离线）③ sherpa 本地 MeloTTS（全离线，复用已装依赖）；
   现在跑的是 piper `zh_CN-huayan-medium`，`speak` 开关一行可关
2. ✅ **桌面 `智能家居语音功能清单.txt`**：2026-12-15 已按「棉花糖 + KWS/连说 + TTS + 新工具」重写
3. **音箱链路的音乐口令还没实测**：`automations.yaml` 的 02/03/04 帧已改指 `button.pc_music_*`
   （原来指向 unavailable 的 `script.pc_*`），但设备今天离线（4 个实体都 unavailable），上电后要喊一次验证
4. **可选（平台收尾）**：把主卧灯、衣帽间灯挂到区域（现在靠 `script.voice_light_bedroom_*` 绕开，
   内置「打开主卧灯」仍失败）；HASS.Agent 里启用 `media_player.pc` → 才能「放某首歌 / 现在放什么」
5. **可选（能力扩展）**：DSH 桥、LLM fallback（听不懂时交给大模型）；
   若远场仍不够，评估 **Porcupine**（中文自定义唤醒词，工业级误唤醒率）
6. **可选（架构）**：评估 go2rtc Wyoming satellite / openWakeWord 等现成方案，是否替换当前自制 PC 卫星胶水层（2026-12-15 讨论，未开始）
7. **常用固定短回复缓存**（STT 修好、TTS 语气选定后）：按文本缓存 PCM，只缓存固定短句；状态问答每次不同，不缓存

> 原卡点已关闭（2026-12-13）：① 现场距离贴阈值 —— 加"首尾静音裁剪"后实测 0.466 / 0.478，
> 低于重录判据 0.58，**无需重录**；② 端到端（21:18）—— `py satellite.py --once` →「小黑小黑」→
> 「打开书房灯」→「书房灯已打开」；③ 场景口令（21:22）—— 4 句自定义意图全部命中并执行。
> ④ 换词（22:11）——「小豆豆」自然语速 9/10；⑤ 软门（22:26）—— 边缘距离交给 whisper 投票。

### 已知限制（别重复踩）

- `sherpa-onnx` **没有 Python 3.14 轮子**（只有 cp37–cp313）；要用它得 conda 建 3.11 环境
- MFCC + **子序列** DTW 区分不出中文短词（正负样本重叠）→ 必须用**两端锚定 + 余弦 + 斜带**，
  且**模板要择优**（丢弃离群模板，本项目 keep=6 时 margin 从 -0.043 升到 +0.169）
- Blue Snowball 电平默认极低（rms 0.003），要调系统输入音量 + 背面开关拨到心形（非 −10 dB 档）
- **唤醒后 6 秒内必须开口**：超时就打印「没听到命令，回到常听」（2026-12-13 21:18:42 首轮即如此）
- **TTS 伪模板筛候选词不可用**（2026-12-13 实测；该脚本已在清理中删除，结论保留）：TTS 五档语速的
  `pos` 只有 **0.035–0.15**（真人 0.52，差一个数量级），`marginTTS` 实际上只反映"词 vs 30 条日常句"；
  与真人负样本那一列排序 **Spearman ≈ −0.19**（`皮卡皮卡` TTS 垫底、真人列第一）→ 只能筛掉明显不行的，
  **不能用来选词**。选词仍得真人各录 10 遍 + 现场距离
- **`enroll` 会把键盘声录进模板**（2026-12-13 实测）：按回车的"咔"先触发录音 → 模板变成
  「咔 + 停顿 + 词」，另一种语速整批被当离群。已修（丢 0.5 s + 连续 2 块才起录），细节 `SKILLS.md` S25
- **`on:` 不能当 YAML 键名**：YAML 1.1 解析成布尔 `true`，脚本返回的键变成 `"true"`，模板取不到
  （2026-12-13 书房状态问答踩到，改名 `is_on`）；intent 的 action 响应要经 `stop` 返回、speech 用 `action_response` 取

## P2 自动化完善与运维

- 与客厅小米助手**分工**：模糊的"开灯/关灯"不做，专注书房 + 精确亮度/氛围灯/场景
  （理由见 `docs\ARCHITECTURE.md` 4.1）
- 语音→场景扩展：回家/离家/观影，写进 `automations.yaml` 而不是每次手点
- 按实测结果把 `scripts.yaml` 里的 `entity_id: all` 收窄到明确灯具（否则会带上 2 个路由器指示灯）
- 未映射的语音值写进日志（`system_log.write`），便于后续补口令
- 开关机流程：已由计划任务 `SmartHome-BootHA` 自动化（`tools\install_autostart.ps1` -Remove 可撤销）

## P3 电脑音乐（后期 TODO，用户已明确延后）

- 方案 A：HASS.Agent（Windows 客户端 + MQTT），拿到 `media_player.pc`
- 解锁 `scripts.yaml` 里注释掉的 `voice_media_*`
- 语音口令 → 脚本 → 电脑播放/暂停/下一曲/音量

## P4 结构与安全收尾

- ✅ `firmware\voice-snr991x\key.json` 已确认吊销（2026-12-08 调 DeepSeek `/user/balance` 返回 **401**；
  文件从未入库，`.gitignore` 的 `**/key.json` 继续挡着）
- ✅ 2026-12-08 磁盘清理：删厂商压缩包 **938.3 MB** + `%TEMP%\wsl.3.0.5.0.x64.msi` **350.8 MB**
  + `%TEMP%` 里的 VS Code 更新包/VC_redist/.NET runtime/VLC 安装包 **396.4 MB** = 约 **1.69 GB**；
  `C:\ProgramData\Package Cache`（425 MB dotnet/EA app MSI）**故意保留**——删了对应软件的修复/卸载会坏
- ✅ 2026-12-08 已删除两个厂商原始压缩包（657 MB `中文语音识别开发.rar` + 281 MB
  `新纳捷科技语音识别开发平台V2.3.0.7z`，共 938 MB）：解压内容与 `sdk\SnanerSpeechTools\`
  逐路径比对一致（746 / 5973 条，0 条真实缺失），且磁盘 `vr.bin` 比包内新
  → `sdk\` 现在是厂商平台的唯一副本，勿删
- ✅ Git 已装（`tools\install_git.ps1` → 2.56.1）、`git init -b main`、首次提交 **`725403d`** 完成
  （2026-12-08，152 文件 / 61317 行 / 4.79 MB；身份 `hanyansan <hanyansan126@126.com>` 写在仓库**局部**配置）。
  敏感项实测 0 个入库（`.storage`/`key.json`/`sdk/`/`*.bin`/`logs/`）
- ✅ 远端已接 GitHub（2026-12-08）：`git remote add origin git@github.com:hanyansan/smartHome.git`，
  推上 `main` 的 `76df799`（152 文件 / 远端核对敏感项全 0）。认证用 **SSH ed25519**
  （`C:\Users\hanya\.ssh\id_ed25519`，无口令、注释为邮箱），并在 `~/.ssh/config` 里把 `github.com`
  指向 **`ssh.github.com:443`** —— 实测**国内 22 端口连不上、443 通**。
  HTTPS + GCM 那条路在本机走不通：从非交互 shell 启动时登录窗口不渲染，git 会回落到控制台让你输密码
- ✅ `PROJECT_OVERVIEW.md` 已于 2026-12-08 合并进 `docs\REFERENCE.md` §8 后删除（文档从 7 份收敛到 5 份）
- ✅ `config\themes` 空目录已补（含 `.gitkeep`），满足 `configuration.yaml` 的 `!include_dir_merge_named themes`
- 关注 Xiaomi 集成 2027.5.0 的实体域变化，届时只需改 `scripts.yaml`

## 维护记录

| 日期 | 动作 |
|---|---|
| 2026-12-08 | 删 `docker-compose.yml.bak`、`PROJECT_OVERVIEW.md`、`logs\` 下 6 个一次性安装日志、`voice-bridge.log`、`home-assistant.log.fault`；修 `REFERENCE.md` 过期行（host 网络 / 待重新登录）；`start.bat` 去掉乱码中文并指向 `boot_ha.ps1` |
| 2026-12-08 | 删厂商原始压缩包 `firmware\voice-snr991x\中文语音识别开发.rar`(657 MB) 与 `sdk\新纳捷科技语音识别开发平台V2.3.0.7z`(281 MB)，共 **938 MB**（解压内容已在 `sdk\` 且更新）；同步修正 `ARCHITECTURE` 迁移表、`VOICE_MODULE_GUIDE §7`、本节 P4 里 688 MB / 295 MB 的错误体积 |
| 2026-12-08 | 全盘清理安装包残留：`%TEMP%\wsl.3.0.5.0.x64.msi`(350.8 MB)、VS Code 自更新包(269.9)、VC_redist(24.4)、.NET desktop runtime(57.9)、VLC 安装包(44.1)、WSL `swap.vhdx`(36.0)、`pdfcheck\`(3.3)、`probe.part`(2.4)、`jusched.log` 等共 **789.9 MB**；**故意保留** `ProgramData\Package Cache`(425 MB，删了对应软件的修复/卸载会坏)、`Downloads\dsh-latest-windows-x64.exe`(276 MB，程序已装、 installer 待用户定)、两个被进程锁住的 `.tmp`；DeepSeek key 复验 **401 已吊销**；对远端 51 个文本文件做敏感扫描，密钥/JWT/WiFi 密码/家庭经纬度 **0** 命中 |
| 2026-12-08 | 修 hosts 回归：早前一次"整文件重写"抹掉了 Docker Desktop 的 3 条记录，且 `Set-Content` 被 Defender 锁、**hosts 被截成 0 字节**；`tools\add_ha_local_hosts.ps1` 改为「先备份 → 写 `.tmp-write` → 原子 `Move-Item` → 回读校验」，并把 4 条记录 + 代理旁路 `*.local` 一起维护（`<local>` 不匹配带点域名，`homeassistant.local:8123` 曾 502）。修完实测 hosts 1099 B / 4 条、`http://homeassistant.local:8123/` = **200** |
| 2026-12-08 | 装 **Git for Windows 2.56.1**（新增 `tools\install_git.ps1`：GitHub 直下 71.8 MB → Inno `/VERYSILENT`，提权 18 秒装完）；`git init -b main` + 首次提交 **`725403d`**（152 文件 / 61317 行；身份 `hanyansan <hanyansan126@126.com>` 仅局部配置）；盘点 Docker 安装遗留：`docker system df` 可回收 **0 B**、无 `.dmp`/残留安装包，清掉 `%TEMP%` 的 Git 安装包与 3 个空目录 |
| 2026-12-08 | **文档收口：新增 `docs\SKILLS.md`（踩坑卡片 S01–S20）+ `.clinerules\smarthome-ops.md`**（Cline 每次会话自动加载的六条红线）。内容是从 `ARCHITECTURE` §7/§8、`REFERENCE` §1.1/§1.3/§1.4/§1.6、本文件 P0.5/P4 里重复出现过的坑抽出来固化的：PS 5.1 纯 ASCII、变量名大小写、hosts 原子替换、`<local>` 不匹配带点域名、Git 走 443、PATH 继承、`.gitattributes`、敏感审计、WSL 官方 MSI、Docker 容器强制走代理、镜像源、令牌只放环境变量、小米集成「配置」入口、2.4G、清磁盘判据、401 实测吊销、数字来自命令、串口独占。README 入口表与 `ARCHITECTURE` 目录树已同步 |
| 2026-12-13 | **P1 / P1' 同时完成**：配网（热点 `shuangxiangyuyin`）→ HA **手动**添加 ESPHome → 实测帧 → 烧录 **17 词**（芯片 `SNR9902VR`、声学模型 `CN-1.3-V00969`、授权音色）→ 自动化 `voice_string_to_actions` 映射 17 条 → 电脑媒体改走 **HASS.Agent + Mosquitto**。新增 `SKILLS.md` **S21–S23**；`REFERENCE.md` §3/§5/§7/§9/§10 重写 |
| 2026-12-13 | **P5 端到端打通**：`py satellite.py --once` 两次「小黑小黑」距离 **0.466 / 0.478**（阈值 0.606），识别「打开书房灯」→ HA 回「书房灯已打开」；未触发重录模板。P5 剩场景口令（intent script）与开机常驻 |
| 2026-12-13 | **P5 场景口令打通**：新增 `custom_sentences/zh-CN/commands.yaml` + `intent_script.yaml`，4 句各回自己的话并执行；修 `scripts.yaml` 电影模式色温 2700→3500（越界会 500 中断，氛围灯不开）。新增 `SKILLS.md` S24 |
| 2026-12-13 | **P5 唤醒词 + 软门 + 12 个新意图**：唤醒词「小黑小黑」→「小豆豆」（现场 9/10，阈值 0.58）；定位并修掉 `enroll` 把回车键盘声录进模板（S25）；新增软门（0.58–0.66 由 whisper 复核「豆」）；意图扩到 16 个（书房色温/氛围灯/游戏/影音/全屋关/主卧/状态问答/PC 五键）；新增 `SKILLS.md` S25、S26 |
| 2026-12-13 | **P5 开机常驻**：新增 `tools\pc_voice_supervisor.py`（单实例锁 + 崩溃拉起 3 s 起 30 s 封顶 + `logs\pc-voice.log` UTF-8 轮转 + `--status/--stop`）与 `tools\install_pc_voice_autostart.ps1`（HKCU Run 值 `SmartHome-PCVoice`，写不进回退启动文件夹 `.lnk`，`-StartNow/-Remove`）。实测：22:32 起守护 → satellite 被 `TerminateProcess`（code=9）→ 3 s 后新 pid 恢复；22:33 注册成功后守护以 `pythonw.exe` 起在 `logs\` 落盘。`SKILLS.md` 新增 S27 |
| 2026-12-14 | **Docker 瘦身收口**：实测 `docker system df -v` 4 镜像全在用、卷 0、build cache 0 → 无物可删；新增 `tools\compact_docker_vhdx.ps1`，`Optimize-VHD -Mode Full` 后 vhdx **9.01→9.00 GB（-0.01）**；重启后 HA 8123=200、`voice_check.py` 全 ok。新增 `SKILLS.md` S30。**PC 语音自启修复**（21:44）：HKCU Run 值由系统 3.14 `pythonw.exe` 改指 venv `pythonw.exe`（回读校验一致） |
| 2026-12-15 | **PC 语音收口**：唤醒词定「棉花糖」并同步 KWS/config/Whisper prompt；修 prefill 被当命令开始（`WAKE_TIMEOUT` 失效）、说话门限被启动噪声一次锁定（改滚动 20 分位 + 下限 0.004）、`strip_wake` 历史词/短别名过度剥离；新增 `tools\restart_pc_voice.ps1`、`voice_check.py` F 段（Clash/HA/32 灯/只读查询）；`SKILLS` 新增 S31–S33；文档、桌面清单同步，清理 `logs\mic-check*` |
| 2026-12-15 | **STT 收口 + 清理**：STT 从 Whisper 换 **Qwen3-ASR**（10–24s 回退循环；SenseVoice 领域词错多已否决并清缓存；A 矩阵结果 `logs\stt-matrix.txt`，调 prompt/beam 无效）；修唤醒后停顿被截断（`MIN_COMMAND_SEC=0.35`）；加 `clean_stt_text`（去标点/emoji）+ `shorten_reply`（兜底口播「没听懂」）；删旧 DTW 链路（`kws.py`/`enroll.py`/`templates/`/`negatives/`/软门/config 旧键/`voice_check.py` 离线段）+ 旧 Whisper 缓存约 245MB；Docker 实测 4 容器/4 镜像全在用、无 dangling/卷/build cache；文档同步 |
