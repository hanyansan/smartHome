# SmartHome 项目规则（DSH 每次会话自动加载）

项目：`D:\projects\smarthome` —— 以 Home Assistant 为中枢，语音模块（ESP8266/ESPHome + SNR991X）
控 32 个小米灯。**文档索引见 `README.md`，踩坑方案见 `docs/SKILLS.md`。**

> 2026-12-13 由 Cline 的 `.clinerules/smarthome-ops.md` 迁来（该目录已于 2026-12-13 清理删除）。
> DSH 以 `.git` 作为项目根标记，自动加载根目录的 `AGENTS.md` / `CLAUDE.md`——本文件是唯一规则源。

## 七条红线（违反过，代价很大）

1. **`.ps1` / `.bat` / `.cmd` 只写纯 ASCII**（中文→乱码/语法错，PS 5.1 按 GBK 读无 BOM 文件）。`SKILLS.md` S01
   > 项目脚本由 `powershell.exe`（5.1）执行，与 AI 工具侧使用的 PowerShell 7 无关，这条**继续有效**。
2. **绝不用 `Set-Content` 重写整个 hosts**。只能"确保某几条存在"的幂等编辑：
   备份 → 写 `.tmp-write` → `Move-Item -Force` 原子替换 → 回读校验。`S05`
3. **HA 令牌只放环境变量 `HA_TOKEN`**；`config.json` 保持 `PUT_...` 占位；不写进任何入库文件。`S14`
   > **DSH 的 pwsh 进程里它是空的**（2026-12-13 实测 `proc_len=0`、`user_len=183`），
   > 每次用 REST 前先注入当前进程：
   > `$env:HA_TOKEN = [Environment]::GetEnvironmentVariable('HA_TOKEN','User')`
4. **外部只引用 `script.voice_*`**。`light.*` 实体引用**只允许出现在 `scripts.yaml` 内部且集中一处**
   （`light.xiaomi_*` 会随小米集成升级变名；主卧灯只有小米实体，躲不开）。
5. **敏感红线不许 `git add -f`**：`.storage/`、`secrets.yaml`、`key.json`、`*.db`、`logs/`、`sdk/`、`*.bin`。`S10`
6. **PowerShell 变量名不分大小写**：循环变量加前缀（`$hostName`），别用 `$name` 遮蔽外层 `$Name`。`S04`
7. **状态判断只用"有出处的证据"**：沙箱里进程列表被过滤、`ping` 被拒、输入注入无效（见下节），
   所以"某程序在不在跑 / 某设备在不在线"**不能靠推测**，只能用工具自己的输出
   （`media.ps1 status`、HA REST API、路由器 `devicelist`、串口帧）。

## 环境事实

- Windows 11 + 控制台 **GBK 936** + Python **3.14.4**（`py`）+ Git **2.56.1**；
  另有 **miniconda 3.13.12**（`C:\ProgramData\miniconda3\python.exe`）——
  语音卫星的 venv 用它（sherpa-onnx 只到 cp313，`SKILLS.md` S28）
- PowerShell 两个都在：**5.1**（`C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe`，项目脚本与 `.bat` 用它）
  和 **7.6.11**（`C:\Program Files\PowerShell\7\pwsh.exe`，AI 工具侧用它，原生 UTF-8）
- **分工（2026-12-13 实测）**：交互终端与 AI 工具侧用 `pwsh` **7**（`where pwsh` 能解析到
  `C:\Program Files\PowerShell\7\pwsh.exe`）；项目脚本仍由 `powershell.exe` **5.1** 执行——
  `start.bat:9` 与 `install_autostart.ps1:42` 写死了它，把终端默认换成 7 不改变任何脚本行为。
- **沙箱内这些命令必被拒，别再逐条试探**（2026-12-13 实测）：`docker`（命名管道
  `permission denied`）、`wsl -l -v`（`Access denied`）、`schtasks` / `Get-ScheduledTask`（`Access denied`；
  枚举出 0 个任务是**被拦**，不等于任务不存在）、子进程出站 HTTP（`curl` 返回 `http=000`，连 npmjs 也不通）。
  需要根信息就**一次**提权；需要联网用 harness 的 `web_fetch`。
- **沙箱还会让"判断状态"的常用手段失效**（2026-12-13 三条实测，都害我误判过）：
  - **`ping` / `Test-Connection` 被拒**（`An exception occurred during a Ping request`）→ `lan_find_esphome.py --sweep`
    和 `port_scan.py --discover` 的 ping 阶段**全部无效**（ARP 只填到 14 条）。改用纯 TCP connect 扫端口。
  - **进程枚举被过滤**：`Get-Process` 只看到约 **49** 个（连 `explorer.exe` 都没有），`tasklist` 直接 `Access denied`。
    **不能用它判断某程序在不在跑。**
  - **输入注入无效**：`WScript.Shell.SendKeys`、`keybd_event` 发出去没有任何效果 → 按键类操作必须由**用户在真终端**执行。
- **PowerShell 7 没有 WinRT**：`Windows.Media.Control` 一类调用会报
  `Operation is not supported on this platform`。**媒体会话（SMTC）只能由 `powershell.exe`（5.1）跑。**
- HA **`2026.12.1`** 在 Docker **bridge** 网络，`8123:8123`（不是 host 网络）
- **Clash Verge（`127.0.0.1:7897`）必须开着**：Docker Desktop 把容器所有出站流量转给它，
  关了 32 个灯全部 unavailable，`NO_PROXY` 无效。`S12`
- **对局域网/路由器的 HTTP 请求必须加 `-NoProxy`**：否则 Clash 会把 `http://192.168.31.x/` 送进代理，
  返回 **502**（`Invoke-WebRequest` / `Invoke-RestMethod` 默认读系统代理）。2026-12-13 踩到。
- `homeassistant.local` 依赖 hosts + 代理旁路 `*.local`（`<local>` 不匹配带点域名 → 502）。`S05` `S06`
- Git 走 SSH：`~/.ssh/config` 把 `github.com` 指向 `ssh.github.com:443`（22 不通，HTTPS+GCM 不可用）。`S07`
- **语音设备（2026-12-13 已换烧新固件）**：ESP8266(ESPHome) + **SNR9902VR**，
  MAC `F4:CF:A2:F8:7B:AA`、IP `192.168.31.188`、配网热点 **`shuangxiangyuyin`**、串口 **COM6**（9600 8N1）。
  HA **不会自动发现**（Docker bridge 收不到 mDNS），必须手动「添加集成 → ESPHome → 填 IP:6053」。
  暴露 4 个实体，触发点是 **`sensor.shu_fang_shuangxiangyuyin_voice_command_string`**，
  值是 **`F4 F5 <cmd> FB` 的 hex 帧**：**唤醒 `01`**（旧固件是 `03`）、开机播 **「启动」**、
  17 条命令帧 `02`–`12`（完整表见 `docs/REFERENCE.md` §7）。
  ESP8266 **只支持 2.4G**。详细实测见 `docs/REFERENCE.md` §3、§5、§7、§11。
- **烧录三要素（缺一条就失败，`SKILLS.md` S21）**：芯片型号 **`SNR9902VR`** + 声学模型
  **`CN-1.3-V00969`** + **授权音色**（带红色 `NEW` 的会合成失败→固件哑巴）。
  **底部小开关与 BOOT 无关**，拨它无效；运行固件也不实现 VMUP v2 的 `0x95/0x97`。
- **MQTT（2026-12-13 起）**：`mosquitto` 容器（`eclipse-mosquitto:2`，1883），与 HA 同网络；
  HA 集成里 Broker 填 **`mosquitto`**（不是 127.0.0.1），Windows 侧 HASS.Agent 填 `127.0.0.1`。
  两个坑见 `SKILLS.md` S23（`passwd` 权限、`log_dest` 必须 stdout）。
- **PC 卫星唤醒/STT**：唤醒用 **sherpa-onnx KWS**（开放词表；`config.json` 只有 `wake_word` /
  `speak` / `tts_port`；词表是 `services\pc-voice\models\kws\keywords.txt` 里的
  `m ián h u ā t áng :2.0 #0.25 @棉花糖`，**改词表要重启守护进程**）。唤醒词是「棉花糖」
  （2026-12-15 起，`services\pc-voice\config.json`），与 ESP8266 固件里的「小黑小黑」不是同一个词。
  **STT 是 Qwen3-ASR**（`docker-compose.yml` 的 whisper 容器：`--stt-library qwen3-asr --language zh
  --initial-prompt "<家名词表>"`，模型 `rhasspy/qwen3-asr-0.6b-onnx-int4-merged`，缓存 `whisper\data`）；
  唤醒词、Qwen3 提示词、`strip_wake` 要同步（S33）。旧 DTW 链路（`kws.py`/`enroll.py`/模板/负样本）
  已于 2026-12-15 清理。
- **PC 卫星录音/门限**：唤醒后最多等 6 s 开口；语音累计 ≥ `MIN_COMMAND_SEC=0.35 s` 才允许用
  0.7 s 静音收尾（唤醒词后停一下再说命令也行，连说也支持，2026-12-15 实测）。预缓冲不算命令已开口；
  说话门限按最近约 6 s 帧 RMS 的 20 分位滚动、下限 0.004（S32）。`strip_wake` 前先用
  `clean_stt_text` 去标点/emoji/空白；HA 默认兜底回复口播换成「没听懂」。设计与实测见
  `docs\VOICE_STACK.md`。
- **PC 卫星运行中不要另开进程录同一麦克风**（2026-12-14 实测 MME 报 `PortAudioError`，
  现场门限被抬到 0.3010，结果全污染；`SKILLS` S31）。测麦克风先停 supervisor。
- **PC 卫星开机常驻（2026-12-13 22:33 起）**：自启是 **HKCU Run 值 `SmartHome-PCVoice`**
  = `pythonw.exe <repo>\tools\pc_voice_supervisor.py`（守护：单实例锁 + 崩溃拉起 + `logs\pc-voice.log`）。
  装/卸用 `tools\install_pc_voice_autostart.ps1`（`-StartNow` / `-Remove`）。
  **卫星必须跑在 `services\pc-voice\.venv\Scripts\python.exe`（3.13）里**——sherpa 只装在 venv；
  守护会自动挑 venv 的解释器，自启脚本也优先 venv 的 `pythonw.exe`（`SKILLS.md` S28）。
  沙箱里**写不进 HKCU Run、也写不进 `logs\` 子目录**，装这一步要一次提权或用户在真终端跑（`SKILLS.md` S27）；
  判在跑看 `py tools\pc_voice_supervisor.py --status` 的锁 + 日志，**别用进程列表**。
- **路由器**：`.1` = RN04 主节点（`青三山`），`.170` = RN01 无线子节点，**mesh 正常**（子节点下设备仍是 `192.168.31.x`）。
  设备列表/拓扑/频段用路由器 API 读，别猜；用法见 `docs/REFERENCE.md` §9。

## 干活方式

- 改脚本前先静态解析（`Parser::ParseFile`，见 `S02`）；改完**跑一次幂等路径 + 回读校验**才算完成。
- **换方案先问**：排查中要换后端 / 组件 / 参数路线（尤其要下大模型的），先把选项、代价和取舍
  列出来，等 user 点头再改，不要先改了再说；等长操作（如模型下载）开始前先说明要等多久
  （2026-12-15 约定）。
- 文档里的每个数字来自命令输出并带日期（`S19`）；同一事实只维护一处，别处写「见 X 节」。
- 不确定就查 `docs/SKILLS.md` 的索引表（S01–S34：编码、hosts、代理、Git、WSL、Docker、令牌、
  小米集成、扫不到设备、清磁盘、串口独占、烧录型号/音色、工具重编号、mosquitto、
  Assist 场景口令（语言码/色温/`[一][点]`/`on:` 布尔）、唤醒模板污染、常驻安装的沙箱坑、
  换唤醒引擎要 3.13 venv、KWS 词表与语速、Docker vhdx 压缩实测、并发麦克风污染、
  prefill/说话门限、唤醒词四处同步/strip_wake、STT 选型/回退循环…），别凭记忆猜。
- **新逻辑优先 Python**（`tools\` 惯例：标准库 + 可选 pyserial）；`.ps1` 只做系统层
  （提权 / hosts / 计划任务 / 等端口），保持 5.1 + 纯 ASCII。只有交互层需要 7。
  **例外**：Windows 媒体会话（SMTC / WinRT）只能用 `powershell.exe` 5.1 跑，PowerShell 7 不支持。

## 常用入口（别重新发明）

```powershell
powershell -ExecutionPolicy Bypass -File tools\boot_ha.ps1   # 起 Clash → Docker → 容器 → 等 8123
$env:HA_TOKEN = [Environment]::GetEnvironmentVariable('HA_TOKEN','User')  # 调 REST 前先注入
py tools\ha_state_watch.py --match shuangxiangyuyin           # 看语音设备发出的帧
py tools\vmup_monitor.py --port COM6 --raw                     # 直接抓音箱 UART（9600 8N1）
py tools\port_scan.py --arp                                    # 列 ARP（--discover 的 ping 在沙箱里无效）
powershell -ExecutionPolicy Bypass -File services\pc-media\media.ps1 status   # PC 媒体会话（SMTC，须 5.1）
py tools\voice_check.py                                       # 语音 + Clash + HA + 32 灯 + 只读意图查询自检
powershell -ExecutionPolicy Bypass -File tools\restart_pc_voice.ps1  # 重启 PC 语音栈（含 whisper 重建）并自检
```

长驻进程（卫星守护、监视脚本、等 8123）用后台任务方式跑并读输出，不要阻塞对话。

## 维护记录

| 日期 | 动作 |
|---|---|
| 2026-12-13 | 六条红线 → **七条**：红线 4 收紧为"外部只引用 `script.voice_*`，`light.*` 只在 `scripts.yaml` 内"；新增红线 7（状态判断只用有出处的证据）。环境事实重写：HA `2026.12.1`、语音设备改手动添加 ESPHome / `shu_fang_shuangxiangyuyin_*` / hex 帧、热点 `shuangxiangyuyin`、串口 `COM6`、`-NoProxy`、沙箱三项"状态判断失效"、PowerShell 7 无 WinRT、路由器 mesh 与 API 位置 |
| 2026-12-13 | 烧录成功后补：芯片 `SNR9902VR` + 声学模型 `CN-1.3-V00969` + 授权音色三要素、开关与 BOOT 无关、新固件唤醒帧 `01` / 17 条 `02`–`12`、开机播「启动」；新增 MQTT（`mosquitto` 容器）事实；`SKILLS` 索引范围改 S01–S23 |
| 2026-12-13 | P5 场景口令落地：新增 `custom_sentences/zh-CN` + `intent_script.yaml` 事实（热重载 `conversation.reload`、新集成键首次需重启）；`SKILLS` 索引范围改 S01–S24 |
| 2026-12-13 | P5 语音链路收尾：PC 卫星唤醒词改「小豆豆」（阈值 0.58、软门 0.66）、`enroll` 修掉回车键声污染（S25）、意图扩到 23 个（S26）；`SKILLS` 索引范围改 S01–S26 |
| 2026-12-13 | P5 开机常驻：新增 `tools\pc_voice_supervisor.py`（守护）+ `tools\install_pc_voice_autostart.ps1`（HKCU Run，回退启动文件夹），实测崩溃拉起；环境事实补常驻事实；`SKILLS` 新增 S27、索引范围改 S01–S27 |
| 2026-12-13 | P5 语音栈升级开跑：设计 `docs\VOICE_STACK.md`；新增 `piper` 服务、`wyoming_tts.py`、`kws_sherpa.py`、`tools\voice_check.py`（自检）、`tools\setup_voice_stack.ps1`（一键装）；satellite 双引擎 + 1 s 预缓冲连说；环境事实补 miniconda 3.13；`SKILLS` 新增 S28、索引范围改 S01–S28 |
| 2026-12-13 | P5 语音栈升级落地：sherpa KWS 现场 6 喊 5 中 + 连说 + piper 播报（`VOICE_STACK.md` §8）；默认引擎切 `wake_engine=sherpa`，卫星跑 3.13 venv；`SKILLS` 新增 S29（KWS 词表/语速/离线评估陷阱）；**项目清理**：删 voice-bridge、.clinerules、media agent、VOICE_TEST_PLAN、旧录音备份，修 `boot_ha`/`install_autostart` 的 -Bridge 与 format bug，音箱链路音乐帧改指 `button.pc_music_*`；索引范围改 S01–S29 |
| 2026-12-14 | Docker 瘦身实测收口：prune 无物可删 + `tools\compact_docker_vhdx.ps1` 压 vhdx **9.01→9.00 GB**（-0.01）；`SKILLS` 新增 S30、索引范围改 S01–S30；PC 语音自启 Run 值改指 venv `pythonw.exe`（修掉 2026-12-13 安装时的系统 3.14 路径） |
| 2026-12-15 | PC 语音收口：唤醒词定「棉花糖」，同步 KWS 词表 / Whisper prompt；修 `record_from_stream` 把 prefill 当命令开始（`WAKE_TIMEOUT` 失效）、说话门限被启动噪声一次锁定（改滚动 20 分位 + 下限 0.004）、`strip_wake` 历史词/短别名过度剥离；新增 `tools\restart_pc_voice.ps1`、`voice_check.py` F 段（Clash/HA/灯/只读查询）；`SKILLS` 新增 S31–S33、索引范围改 S01–S33；文档与桌面清单同步，清理 `logs\mic-check*` 测试录音 |
| 2026-12-15 | PC 语音 STT 收口：换 **Qwen3-ASR**（Whisper 10–24s 回退循环、SenseVoice 领域词错多已否决并清理）；修唤醒后停顿被截断（`MIN_COMMAND_SEC=0.35`）；`clean_stt_text`（去标点/emoji）+ `shorten_reply`（兜底口播「没听懂」）；**清理旧 DTW 链路**（`kws.py`/`enroll.py`/`templates/`/`negatives/`/`wake_engine`/软门/配置旧键）+ 未用模型缓存（small-int8、whisper-tiny，约 245 MB）；`voice_check.py` 去掉离线模板段；`SKILLS` 新增 S34、索引范围改 S01–S34；文档同步；**唤醒质量待优化＝下一阶段优先 todo** |
