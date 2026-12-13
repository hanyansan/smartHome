# SmartHome 项目规则（DSH 每次会话自动加载）

项目：`D:\projects\smarthome` —— 以 Home Assistant 为中枢，语音模块（ESP8266/ESPHome + SNR991X）
控 32 个小米灯。**文档索引见 `README.md`，踩坑方案见 `docs/SKILLS.md`。**

> 本文件迁移自 `.clinerules/smarthome-ops.md`（2026-12-13），规则内容等价。
> DSH 以 `.git` 作为项目根标记，自动加载根目录的 `AGENTS.md` / `CLAUDE.md`；
> `.clinerules/` 原样保留，继续给 Cline 用。两份若冲突，以本文件为准。

## 六条红线（违反过，代价很大）

1. **`.ps1` / `.bat` / `.cmd` 只写纯 ASCII**（中文→乱码/语法错，PS 5.1 按 GBK 读无 BOM 文件）。`SKILLS.md` S01
   > 项目脚本由 `powershell.exe`（5.1）执行，与 AI 工具侧使用的 PowerShell 7 无关，这条**继续有效**。
2. **绝不用 `Set-Content` 重写整个 hosts**。只能"确保某几条存在"的幂等编辑：
   备份 → 写 `.tmp-write` → `Move-Item -Force` 原子替换 → 回读校验。`S05`
3. **HA 令牌只放环境变量 `HA_TOKEN`**；`config.json` 保持 `PUT_...` 占位；不写进任何入库文件。`S14`
4. **不要引用 `light.xiaomi_*`**（实体 ID 会变）。稳定层只有 `script.voice_*`。
5. **敏感红线不许 `git add -f`**：`.storage/`、`secrets.yaml`、`key.json`、`*.db`、`logs/`、`sdk/`、`*.bin`。`S10`
6. **PowerShell 变量名不分大小写**：循环变量加前缀（`$hostName`），别用 `$name` 遮蔽外层 `$Name`。`S04`

## 环境事实

- Windows 11 + 控制台 **GBK 936** + Python **3.14.4**（`py`）+ Git **2.56.1**
- PowerShell 两个都在：**5.1**（`C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe`，项目脚本与 `.bat` 用它）
  和 **7.6.11**（`C:\Program Files\PowerShell\7\pwsh.exe`，AI 工具侧用它，原生 UTF-8）
- **分工（2026-12-13 实测）**：交互终端与 AI 工具侧用 `pwsh` **7**（`where pwsh` 能解析到
  `C:\Program Files\PowerShell\7\pwsh.exe`）；项目脚本仍由 `powershell.exe` **5.1** 执行——
  `start.bat:9` 与 `install_autostart.ps1:42` 写死了它，把终端默认换成 7 不改变任何脚本行为。
- **沙箱内这些命令必被拒，别再逐条试探**（2026-12-13 实测）：`docker`（命名管道
  `permission denied`）、`wsl -l -v`（`Access denied`）、`schtasks` / `Get-ScheduledTask`（`Access denied`；
  枚举出 0 个任务是**被拦**，不等于任务不存在）、子进程出站 HTTP（`curl` 返回 `http=000`，连 npmjs 也不通）。
  需要根信息就**一次**提权；需要联网用 harness 的 `web_fetch`。
- HA `2026.7.4` 在 Docker **bridge** 网络，`8123:8123`（不是 host 网络）
- **Clash Verge（`127.0.0.1:7897`）必须开着**：Docker Desktop 把容器所有出站流量转给它，
  关了 32 个灯全部 unavailable，`NO_PROXY` 无效。`S12`
- `homeassistant.local` 依赖 hosts + 代理旁路 `*.local`（`<local>` 不匹配带点域名 → 502）。`S05` `S06`
- Git 走 SSH：`~/.ssh/config` 把 `github.com` 指向 `ssh.github.com:443`（22 不通，HTTPS+GCM 不可用）。`S07`
- 语音设备是双芯片，HA 自动发现为 ESPHome `homeassistantvoice`；触发点是
  `sensor.homeassistantvoice_ha_voice_string` 的状态变化。ESP8266 **只支持 2.4G**。`S16`

## 干活方式

- 改脚本前先静态解析（`Parser::ParseFile`，见 `S02`）；改完**跑一次幂等路径 + 回读校验**才算完成。
- 文档里的每个数字来自命令输出并带日期（`S19`）；同一事实只维护一处，别处写「见 X 节」。
- 不确定就查 `docs/SKILLS.md` 的索引表（S01–S20：编码、hosts、代理、Git、WSL、Docker、令牌、
  小米集成、扫不到设备、清磁盘、串口独占…），别凭记忆猜。
- **新逻辑优先 Python**（`tools\` 惯例：标准库 + 可选 pyserial）；`.ps1` 只做系统层
  （提权 / hosts / 计划任务 / 等端口），保持 5.1 + 纯 ASCII。只有交互层需要 7。

## 常用入口（别重新发明）

```powershell
powershell -ExecutionPolicy Bypass -File tools\boot_ha.ps1   # 起 Clash → Docker → 容器 → 等 8123
py tools\ha_state_watch.py --match voice                      # 看语音设备在 HA 里发了什么
py tools\port_scan.py --discover 192.168.31                   # 扫网段找 6053/80/8123
cd services\voice-bridge; py bridge.py --probe                # 探灯；不带参数则启动桥（需 HA_TOKEN）
```

长驻进程（桥、监视脚本、等 8123）用后台任务方式跑并读输出，不要阻塞对话。
