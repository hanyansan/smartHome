# 踩坑手册（可加载 Skill 集）

> **怎么用**：新会话开始，先扫「§1 索引表」找相关卡片编号，说「加载 docs/SKILLS.md 的 S05、S06」
> 即可只读需要的那几张；不确定就整篇读（约 1021 行 / 63 KB，读一次比踩一次坑便宜）。
> 每张卡固定五段：**症状 → 根因 → 做法 → 验证 → 别再这样做**。
> 硬数据（IP、实体 ID、版本号、灯清单）不写在这里，去 `docs/REFERENCE.md`，避免两处漂移。

## 0. 本机事实（先记这 8 条，能省一半时间）

| # | 事实 | 后果 |
|---|---|---|
| 1 | 项目根 `d:\projects\smarthome`；PowerShell **5.1**（`5.1.26100.9818`）、控制台 **GBK 936**、Python **3.14.4** | 见 S01 / S03，任何编码相关判断以此为准 |
| 2 | HA 跑在 Docker **bridge** 网络，`8123:8123` 端口映射（**不是** host 网络） | 容器内 mDNS 出不了容器 → `homeassistant.local` 必须靠 hosts（S05/S06） |
| 3 | **Clash Verge 必须一直开着**（`127.0.0.1:7897`） | 不只是下载：Docker Desktop 把容器**所有**出站流量转给它，关了连小米云握手都失败，32 个灯全 unavailable |
| 4 | HA 侧统一入口 `script.voice_*`；**不要**在自动化/桥/外部引用 `light.xiaomi_*` | 实体 ID 带设备号且 2027.5.0 后会变 |
| 5 | 长期令牌只活在环境变量 `HA_TOKEN`；`config.json` 里保持 `PUT_...` 占位 | 仓库是公开的，写进文件等于泄密 |
| 6 | Git 走 **SSH + `ssh.github.com:443`**（22 端口不通，HTTPS+GCM 不可用） | 见 S07，别再试账号密码 |
| 7 | 敏感红线：`.storage/`、`secrets.yaml`、`key.json`、`*.db`、`logs/`、`sdk/`、`*.bin` | `.gitignore` 已挡，别手工 `git add -f` |
| 8 | 同一事实只维护一份文档，其他地方写「见 X 节」 | 以前 7 份文档互相抄，数字天天对不上（S19） |

## 1. 索引表

| ID | 症状 / 你想干的事 | 关键词 |
|---|---|---|
| S01 | `.ps1` / `.bat` 里写中文 → 乱码、语法错、引号被吃 | PowerShell 5.1 / GBK / BOM |
| S02 | 想**不运行**就验证脚本语法对不对 | `Parser::ParseFile` |
| S03 | `py` 输出 `鍏?32 涓?` 这种乱码 | `chcp 65001` / `PYTHONIOENCODING` |
| S04 | 脚本末尾自检打到了别的目标 / 循环把外层变量改了 | 变量名大小写不敏感 |
| S05 | `hosts` 变成 0 字节；Docker 的 `*.docker.internal` 记录消失 | `Set-Content` / Defender / 原子替换 |
| S06 | 走 IP 是 200，走域名是 **502** | `<local>` / `ProxyOverride` / Clash |
| S07 | `git push` 卡住不动 / 要输密码 / 22 端口超时 | SSH 443 / GCM 不可用 |
| S08 | 刚装的 Git 在已开着的 VS Code 终端里"不是内部或外部命令" | PATH 继承 |
| S09 | 提交后整个文件换行全变 / 中文提交信息乱码 | `.gitattributes` / `commit -F` |
| S10 | 推之前怕带出密钥，不知道查什么 | 敏感扫描模板 |
| S11 | `wsl --update`、`winget install Microsoft.WSL` 永久挂死 | 可选功能 ≠ 引擎 / MSI / 分段下载 |
| S12 | 容器报 `Cannot connect to host ha.api.io.mi.com:443` | `NO_PROXY` 无效 / 代理 |
| S13 | `ghcr.nju.edu.cn` 返回 502、Docker Hub 直连超时 | 镜像源 |
| S14 | 长期令牌被写进了仓库 / 脚本里要传令牌 | `HA_TOKEN` / 环境变量 |
| S15 | 小米集成找不到"重新验证"；点完登录停在"登录出现错误" | 配置按钮 / OAuth 回跳写死 |
| S16 | 局域网扫不到音箱 / 没有 6053 | 2.4G / AP 隔离 / 网段 |
| S17 | 想清磁盘但怕删错 | `Package Cache` / 锁文件判据 |
| S18 | "这个密钥应该已经吊销了吧" | 用 API 实测 401 |
| S19 | 文档里的数字前后不一致 / 体积都是估的 | 数字必须来自命令输出 |
| S20 | 串口 `Access is denied` / `PermissionError(13)` | COM 口独占 |
| S21 | 烧录卡在 93% 报 `复位失败 / 型号不是 SNR9912VR`；或烧完设备不发声、串口 0 字节 | 芯片型号 / 声学模型 / 授权音色 |
| S22 | 明明写了 `cmd_015`，实际发出的帧却是 `0x0D` | 工具**按列表顺序重编号**（唤醒 1，命令从 2 起） |
| S23 | mosquitto 容器 `Restarting (13)`；HA 加 MQTT 报 `Failed to connect` / `not authorised` | passwd 权限 / `log_dest file` |
| S24 | 说「阅读模式」回"找不到名为 阅读模 的设备"；电影模式只暗不亮；`intent_script.reload` 400 | custom_sentences 语言码 / 色温越界 / 新集成键要重启 |
| S25 | （历史）DTW 模板包络是「咔+停顿+词」、快慢模板互斥 | 模板/DTW/enroll 已清理（2026-12-15）；仅留教训 |
| S26 | 句式对了仍"无法理解"；状态问答"意外错误" | `[一][点]` / `on:` 布尔 / stop+action_response |
| S27 | 装登录自启报 `SecurityException: Requested registry access is not allowed`；守护进程日志一行都写不出 | 沙箱挡 HKCU Run + `logs\` 子目录 / 判在跑别用进程列表 |
| S28 | `pip install sherpa-onnx` 报 no matching distribution；卫星跑在 3.14 上用不了新唤醒 | sherpa 只有 cp313 轮子 / 用 miniconda 3.13 建 venv / 沙箱 pip 无网 |
| S29 | （历史）切到 KWS 后离线模板 0/10、现场能唤醒；自己写的词条不触发 | 模板测试已删（2026-12-15）；词表/语速教训仍适用 |
| S30 | 压 Docker Desktop 的 vhdx 只回收 0.01 GB；以为 `docker system df` 的差值就是空洞 | Docker Desktop / vhdx / Optimize-VHD / docker system prune |
| S31 | 卫星运行时另开录音测试，MME 报错；门限被抬到 0.301 | PortAudioError / 两路麦克风 / 噪声校准 |
| S32 | 唤醒了却「没听到命令」；门限 0.0196 大于正常语音 | prefill 当 started / WAKE_TIMEOUT / 滚动门限 |
| S33 | 换唤醒词后 KWS 能唤醒但命令失败；strip_wake 误剥命令前缀 | 四处同步 / Qwen3 prompt / 短别名 |
| S34 | STT 偶发 10–24 s / 领域词错 / 标点惹 HA | Whisper 回退循环 / Qwen3-ASR / clean_stt_text / 换后端先问 |

## S01 `.ps1` / `.bat` 必须纯 ASCII

**症状**：脚本里写了中文注释或中文输出，运行时出现 `Unexpected token`、字符串被截断、引号消失、
或输出变 `?`；同一份脚本在别人的机器上却正常。

**根因**：PowerShell 5.1 读**无 BOM** 的 `.ps1` 时按系统 ANSI 代码页（本机 **GBK/936**）解码。
文件实际是 UTF-8 → 中文字节被拆成乱码，其中的 `0x22`、`0x60` 之类的字节还会破坏语法。
PowerShell 7 没这个问题，所以"我这里好的"是假象。`.bat` 同理（cmd 按 OEM 代码页读）。

**做法**
- 所有 `.ps1` / `.psm1` / `.bat` / `.cmd` **只用 ASCII**：注释、日志、Hint 全写英文。
- 中文只放在 `.md` / `.py` / `.json` / `.yaml` 里（Python 3 默认 UTF-8 读源码）。
- 非要在 PowerShell 里输出中文：文件必须存成 **UTF-8 with BOM**，并在脚本头写
  `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`。
- 本仓库现状：`tools\install_git.ps1`、`update_wsl.ps1`、`add_ha_local_hosts.ps1`、`install_autostart.ps1`
  全是纯 ASCII，别"顺手翻译成中文"。

**验证**
```powershell
$raw = Get-Content -LiteralPath tools\add_ha_local_hosts.ps1 -Raw
([regex]::Replace($raw, '[\x00-\x7F]', '')).Length    # 期望 0
```

**别再这样做**：把中文注释加进 `.ps1` 然后"在我这跑得好好的"；或把 `.ps1` 存成 UTF-8 无 BOM。

---

## S02 不运行也能验语法

**症状**：改完脚本不敢跑（有副作用，比如改 hosts、装软件），又不知道语法对不对。

**做法**：用 PowerShell 自带的解析器，纯静态检查，零副作用。

```powershell
$errs = $null
[void][System.Management.Automation.Language.Parser]::ParseFile(
    (Resolve-Path tools\add_ha_local_hosts.ps1).Path, [ref]$null, [ref]$errs)
Write-Output ('parse errors: ' + @($errs).Count)
$errs | ForEach-Object { Write-Output ('  L' + $_.Extent.StartLineNumber + ': ' + $_.Message) }
```

**验证**：`parse errors: 0`。还要跑一次幂等路径（脚本本身设计成可重复执行）才算真验过。

**别再这样做**：改完直接提权跑一遍，靠"没报错"判断正确（很多脚本中途 `exit` 或吞异常，
看起来成功其实写坏了文件 —— S05 就是这么把 hosts 写成 0 字节的）。

---

## S03 Python 输出中文乱码

**症状**：双击 `.bat` 正常；手动跑 `py tools\vmup_monitor.py` 这类脚本时中文变成 `鍏?32 涓?`、`鎴愬姛`。

**根因**：Windows 控制台代码页是 **936（GBK）**，而 Python 把中文按 UTF-8 写 stdout（或反过来），
两边编码不一致 → 字节被按错的编码解码成乱码。

**做法**
- `.bat` 启动器里写 `chcp 65001 > nul`（本仓库 `start.bat` 有）。
- 手动跑时先设环境变量：PowerShell `$env:PYTHONIOENCODING='utf-8'`，cmd `set PYTHONIOENCODING=utf-8`。
- 想让脚本自身更稳，可在入口写 `sys.stdout.reconfigure(encoding='utf-8', errors='replace')`
  ——**但本仓库不改 Python 源码**，统一靠环境变量/批处理解决（改了会和别的机器打架）。

**验证**：`py tools\vmup_monitor.py --list-ports` 或 `py tools\voice_check.py` 的中文显示正常。

**别再这样做**：把这当成"程序 bug"去改代码；或把输出改成英文来绕开（文档和播报都要中文）。

---

## S04 PowerShell 变量名大小写不敏感 → 循环变量会遮蔽外层变量

**症状**：脚本前面算了 `$Name = 'homeassistant.local'`，末尾自检却打到
`kubernetes.docker.internal:8123` 报 502；日志看起来"莫名其妙"。

**根因**：PowerShell 变量名**不区分大小写**，`$Name` 与 `$name` 是同一个变量。
`foreach ($name in $records.Keys)` 跑完，`$Name` 已经变成最后一个 key。

**做法**
- 循环变量 / 临时变量用**带前缀的具体名字**：`$hostName`、`$eachLine`、`$recName`。
- 只在脚本顶部定义一次"对外参数级"变量（`$Name`、`$LogPath`），中间不要复用。

**验证**：跑完看日志最后两行是否是**期望的那个目标**（`verify: homeassistant.local -> ...`
而不是别的域名）；这类 bug 不会报错，只会静默打错目标。

**别再这样做**：`foreach ($i ...)` 满天飞 + 顶上也有 `$I`；靠"我记得没重名"过关。

---

## S05 不要用 `Set-Content` 重写整个 `hosts`（会写成 0 字节）

**症状**：改完 hosts，`homeassistant.local` 解析不了；`Get-Item hosts`.Length = **0**；
或者 Docker Desktop 注入的 `host.docker.internal` / `gateway.docker.internal` /
`kubernetes.docker.internal` 三条凭空消失。

**根因**（两个，都踩过）
1. `Set-Content` 语义是"打开→截断→写入"。Windows Defender 对 `C:\Windows\System32\drivers\etc\hosts`
   有实时保护，写入被挡时**截断已经发生了** → 文件变 0 字节，异常还可能被上层吞掉。
2. 用"读全文→改→整文件写回"的方式改 hosts，会把**别人注入的记录一起抹掉**
   （Docker Desktop 每次启动都会写那三条）。

**做法**（`tools\add_ha_local_hosts.ps1` 已按此实现）
- **只做"确保某几条存在"的幂等编辑**：逐条正则查找 → 正确的跳过 / 过期的替换 / 缺失的追加；
  绝不重建整个文件。默认要维护的 4 条：`homeassistant.local` + Docker 的 3 条。
- **先备份**：`Copy-Item hosts hosts.bak-yyyyMMdd-HHmmss`。
- **原子替换**：写 `hosts.tmp-write` → `Move-Item -Force` 覆盖（同卷 rename，要么成功要么原文件不动），
  失败重试 3 次、每次间隔 600 ms。
- **写完回读校验**：逐条确认目标行在文件里，缺了就报 `verify FAIL`。
- 改完 `ipconfig /flushdns`。

**验证**
```powershell
Get-Content C:\Windows\System32\drivers\etc\hosts | Where-Object { $_.Trim() -and $_ -notmatch '^\s*#' }
(Get-Item C:\Windows\System32\drivers\etc\hosts).Length      # 期望 ~1099 B，绝不为 0
```

**别再这样做**：`Set-Content hosts -Value $newContent`；或在没有管理员权限的 shell 里"试一下"。

## S06 Windows 的 `<local>` 代理旁路不匹配带点域名 → 502

**症状**：`http://192.168.31.212:8123/` = **200**，但 `http://homeassistant.local:8123/` = **502 Bad Gateway**。
浏览器、`Invoke-WebRequest`、HA 的 OAuth 回跳全中招。

**根因**：系统代理（Clash `127.0.0.1:7897`）开着，`ProxyOverride` 里只有 `<local>`。
Windows 的 `<local>` 只表示**不带点的主机名**（`nas`、`router`），
`homeassistant.local` 带点 → 仍被送进代理 → 代理不认这个域名 → 502。
注意 `192.168.*` 本来就在旁路里，所以"走 IP 好、走域名坏"是这条卡的**特征指纹**。

**做法**（`tools\add_ha_local_hosts.ps1` 已自动维护）
1. `HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings` 的 `ProxyOverride`
   追加 `*.local`（必要时再加具体域名 `homeassistant.local`），只在 `ProxyEnable=1` 时做。
2. 改完必须通知 WinINET，否则**已运行的浏览器**仍用旧设置：
```powershell
Add-Type -Namespace Win -Name INet -MemberDefinition @'
[DllImport("wininet.dll", SetLastError = true)]
public static extern bool InternetSetOption(IntPtr hInternet, int dwOption, IntPtr lpBuffer, int dwBufferLength);
'@
[void][Win.INet]::InternetSetOption([IntPtr]::Zero, 39, [IntPtr]::Zero, 0)  # SETTINGS_CHANGED
[void][Win.INet]::InternetSetOption([IntPtr]::Zero, 37, [IntPtr]::Zero, 0)  # REFRESH
```

**验证**
```powershell
$p = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
($p.ProxyOverride -split ';') -contains '*.local'          # True
Invoke-WebRequest http://homeassistant.local:8123/ -UseBasicParsing -TimeoutSec 8 | % StatusCode   # 200
```
诊断技巧：`$r = [System.Net.HttpWebRequest]::Create($url); $r.Proxy = $null` 直连测试 →
直连 200、默认 502，立刻锁定是代理。

**别再这样做**：把 502 当 HA 挂了去重启容器；或直接改 Clash 的规则文件（换个网络就失效，
而且会影响正常上网）。只加旁路，不动代理本体。

---

## S07 Git：22 端口被封 → 走 `ssh.github.com:443`；不要用 HTTPS+GCM

**症状**：`git push` 一直卡着没有任何输出；或弹不出登录窗口最后停在
`Username for 'https://github.com':`；`ssh -T git@github.com` 超时。

**根因**（2026-12-08 实测）
1. 本机到 `github.com:22` **不通**，`443` 通 → 必须用 SSH over 443。
2. HTTPS + Git Credential Manager：从**非交互 shell**（脚本/agent）启动时 GCM 的窗口不渲染，
   git 回落到控制台输账号密码 → 永久挂起。**这条路在本机不可用**。

**做法**
`~/.ssh/config`（`C:\Users\hanya\.ssh\config`）：
```
Host github.com
    HostName ssh.github.com
    Port 443
    User git
    IdentityFile ~/.ssh/id_ed25519
```
密钥用 ed25519、无口令（`ssh-keygen -t ed25519 -C "邮箱"`），公钥贴到 GitHub → SSH keys。
远程用 SSH 形式：`git remote add origin git@github.com:hanyansan/smartHome.git`。

**验证**
```powershell
ssh -T git@github.com          # 期望 "Hi hanyansan! You've successfully authenticated"
git ls-remote origin refs/heads/main     # 有输出且不卡 = 通
```

**别再这样做**：`git config --global credential.helper manager` 后再试；或在 agent/脚本里
跑任何会弹 GCM 的 HTTPS 操作（会挂到超时，白等 10 分钟）。仓库身份是**局部**配置
（`git config user.name` 不带 `--global`），别覆盖用户全局设置。

---

## S08 新装的软件对已开着的 VS Code / 终端不可见

**症状**：`tools\install_git.ps1` 装完 Git，同一个 VS Code 终端里敲 `git` 仍报
"不是内部或外部命令"；新开一个独立 PowerShell 窗口就正常。

**根因**：Windows 进程在启动时拷贝一份环境变量（PATH）。已运行的 `Code.exe` 及其所有
终端子进程继承的是**旧 PATH**，系统后来改的 PATH 它看不到。

**做法**：装完系统级工具（Git / Python / Docker CLI）后**重启 VS Code**（关掉所有窗口再开，
或 `Developer: Reload Window` 之后仍然要新开终端 —— 更稳的是完全退出）。
脚本里要给用户提示：最后一行输出 "restart your editor to pick up the new PATH"。

**验证**：新开终端 `where.exe git`、`git --version` 有输出。

**别再这样做**：在旧终端里 `refreshenv` / 手拼完整路径 `"C:\Program Files\Git\cmd\git.exe"`
继续干（后面所有脚本、agent 调用都会踩同一个坑）。

---

## S09 换行符与中文提交信息

**症状**：提交后 diff 显示"整个文件都改了"；或提交信息里的中文变成 `??`。

**根因**：Windows 上编辑器写 CRLF，Linux 侧/其他人用 LF；提交信息经 PowerShell 传参时
编码不可控（PS 5.1 用 UTF-16 传 argv，git 按本地代码页解释）。

**做法**
- `.gitattributes`（仓库已建）：
```gitattributes
* text=auto
*.bat  text eol=crlf
*.cmd  text eol=crlf
*.ps1  text eol=crlf
*.psm1 text eol=crlf
*.py   text eol=lf
*.md   text eol=lf
*.json text eol=lf
*.yaml text eol=lf
*.sh   text eol=lf
*.png binary
*.zip binary
*.exe binary
```
- 中文提交信息：写进 UTF-8 文件，再 `git commit -F <file>`（本仓库一直这么做）。
- 想少看噪音：`git config core.autocrlf false`（仓库局部），靠 `.gitattributes` 定规矩。

**验证**：`git check-attr -a docs/SKILLS.md`；`git status` 里不应反复出现
`CRLF will be replaced by LF`（出现说明文件还没被正常化，提交一次即消）。

**别再这样做**：`git commit -m "中文"` 在 PS 5.1 里直接敲；或删掉 `.gitattributes` 图省事。

---

## S10 推之前做敏感信息审计（固定模板）

**症状**：想确认"仓库里到底有没有敏感信息"，但不知道查什么；或者只看 `.gitignore` 求心安。

**做法**：审计**已提交树**（不是工作区，工作区干净≠历史干净），排除第三方组件与二进制。

```powershell
cd d:\projects\smarthome
$all   = @(git ls-tree -r --name-only HEAD)
$files = @($all | Where-Object {
    $_ -notmatch '^homeassistant/config/custom_components/' -and
    $_ -notmatch '\.(png|jpg|jpeg|gif|ico|pdf|zip|bin)$' })
$pats = [ordered]@{
  '经纬度'      = '(?i)\b(latitude|longitude)\b\s*:\s*-?\d'
  'WiFi/SSID'  = '(?i)(ssid|wifi[_-]?password|\bpsk\b)\s*[:=]'
  'token=值'   = '(?i)\b(token|passwd|password|api[_-]?key|secret|appsecret)\b\s*[:=]\s*["'']?[A-Za-z0-9_\-\.]{12,}'
  'JWT/sk-/PAT'= '(eyJ[A-Za-z0-9_\-]{20,}|sk-[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{20,})'
  '内网IP'      = '192\.168\.\d{1,3}\.\d{1,3}'
  'MAC'        = '([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}'
  '个人信息'    = '(?i)(用户名|邮箱|主机名，按需填)'
}
foreach ($k in $pats.Keys) { ... }   # 命中的打印 file:line + 首行片段
```

**判定标准**：密钥/令牌/WiFi 密码/家庭经纬度 = **必须 0**；
内网 IP、设备 MAC、主机名、邮箱属于"低危 PII"，可以选择性脱敏（脱敏要重写历史，代价要提前说清）。

**验证**：再跑一次 `git ls-files | Select-String 'key\.json|\.storage|\.db$'` 应为空；
远端单独核一遍：`git ls-tree -r --name-only origin/main | Select-String ...`。

**别再这样做**：只 `git status` 看一眼就推；或 `git add -f` 绕过 `.gitignore`（
`**/key.json`、`.storage/`、`*.db`、`logs/`、`sdk/`、`*.bin` 这些红线永远不要绕）。

## S11 WSL2 安装：`wsl --update` / winget 会永久挂死 → 用官方 MSI

**症状**：`wsl --update` 或 `winget install Microsoft.WSL` 卡住，CPU 0%、无网络流量，等十分钟也不动；
`wsl.exe` 报 `must be updated to the latest version`（此时它只是个"桩"）。

**根因**（两个认知错误）
1. **启用可选功能 ≠ 有 WSL2 引擎**。`DISM /Enable-Feature Microsoft-Windows-Subsystem-Linux` +
   `VirtualMachinePlatform` 只打开开关，`wsl.exe` 仍是旧桩，必须单独装引擎包。
2. 本机网络对 Store/winget 的下载路径不可用 → 无限等待（不是超时，是挂死）。

**做法**（`tools\update_wsl.ps1` 已封装）
- 从 GitHub releases 取官方 MSI：`wsl.<ver>.x64.msi`（本机 3.0.5.0，350 MB）。
- 大文件走**分段并行**：`curl -x http://127.0.0.1:7897 -r a-b -o partN`，6 段并行
  （单连接 ~170 KB/s → 6 段约 1.3 MB/s），`cmd /c copy /b` 拼接，校验总字节数。
- `msiexec /i <msi> /qn /norestart`，提权执行（`Start-Process -Verb RunAs -Wait`）。
- 装完 `wsl --status` 应显示版本号而不是 `must be updated`。

**验证**：`wsl --version`；`wsl -l -v`；`docker info` 能返回 Server 段。

**别再这样做**：反复重试 `wsl --update`；或只看"可选功能已启用"就以为 WSL 好了。
另外：`Enable-WindowsOptionalFeature` 之后要**重启**才生效，重启前所有 docker 操作都无意义。

---

## S12 Docker Desktop：容器所有出站都走系统代理，`NO_PROXY` 无效

**症状**：Clash 一关，HA 日志刷
`Cannot connect to host ha.api.io.mi.com:443 ssl:default [None]`，**32 个灯全部 unavailable**；
容器里连裸 TLS socket 都 `SSLEOFError`；明文 HTTP 直接回
`HTTP Error 500: ... via app settings HTTP proxy http://127.0.0.1:7897`。

**根因**：Docker Desktop 在**网络层**把容器的**所有**出站流量转发给
`%APPDATA%\Docker\settings-store.json` 里配的代理（`ProxyHTTPMode=manual` +
`OverrideProxyHTTP/HTTPS=http://127.0.0.1:7897`）。这是网络层劫持，**不是**环境变量代理，
所以容器里的 `NO_PROXY` 完全绕不过去。

**做法**
- 把"代理必须开着"当成硬前提：`tools\boot_ha.ps1` 启动前探测 `127.0.0.1:7897`，
  没监听就 `Start-Process` 拉起 `clash-verge.exe` 并最多等 30 s，结果写 `logs\boot.log`。
- 任何"灯全挂了"的排查，**第一步先看 Clash 在不在**，再看容器。
- 需要改 Docker 代理时改 `settings-store.json`（改前备份），Docker 重启后会把键名规范化大小写。

**验证**
```powershell
Test-NetConnection 127.0.0.1 -Port 7897            # TcpTestSucceeded = True
docker exec homeassistant python3 -c "import socket,ssl;s=socket.create_connection(('ha.api.io.mi.com',443),10);print(ssl.create_default_context().wrap_socket(s,server_hostname='ha.api.io.mi.com').version())"
```
第二条打印 `TLSv1.2` 才算容器能出网。若连 `baidu.com` 也失败 → 代理没开，不是小米的问题。

**别再这样做**：在 compose 里加 `NO_PROXY`、`HTTP_PROXY` 环境变量试图绕开；
或怀疑是小米账号/token 过期（token 过期的报错是 `unauthorized(401)`，长得完全不同）。

---

## S13 镜像源 / 国际带宽

**症状**：`docker compose up` 拉不动；`ghcr.nju.edu.cn` 返回 **502**；`registry-1.docker.io`
10 s 超时（`status=000`）。

**根因**：本机国际出口仅 ~350 KB/s（Cloudflare 20 MB 实测 354 KB/s），个别镜像站已停服；
Docker Hub 直连不通。开代理后同一文件 3.5 MB/s。

**做法**
- 用**官方源 + 代理**：`ghcr.io/home-assistant/home-assistant:stable`。
  国内镜像站（`ghcr.nju.edu.cn` 等）不要依赖，2026-12-08 起已 502。
- 判断"通不通"看 HTTP 码：`401` = 可达（需要认证），`000`/超时 = 不通，`502` = 站点挂了。
- 大文件（安装包/镜像层）用分段并行下载（见 S11）。

**验证**
```powershell
curl.exe -s -o NUL -w "%{http_code}" -x http://127.0.0.1:7897 https://ghcr.io/v2/    # 401 = 可达
docker compose config | Select-String image
```

**别再这样做**：为了"加速"把 compose 里的镜像改成各种第三方镜像站；出问题时你分不清是
"网络"还是"镜像坏了"。要改就一次只改一处，并记进 `REFERENCE.md`。

---

## S14 长期令牌只放环境变量

**症状**：想把 HA 令牌写进 `config.json` 图方便；或担心"环境变量重启就丢了吗"。

**根因**：本仓库会推到公开 GitHub。令牌进文件 = 进历史 = 永久泄露
（删掉文件也没用，`git log` 里还在，除非重写历史）。

**做法**
- `setx HA_TOKEN "eyJ..."`（**用户级**，持久化，重开终端生效）。
- 代码只读环境变量：`os.environ.get("HA_TOKEN")`；缺了就报错并提示怎么设。
- 配置文件里**不出现令牌**（历史遗留的 `config.local.json` 已随 `voice-bridge` 一起删除）。
- 每个脚本/工具都"令牌优先从环境变量取"，不要把令牌作为命令行参数（会进历史记录/日志）。

**验证**：注入 `$env:HA_TOKEN` 后
`(Invoke-RestMethod http://127.0.0.1:8123/api/states -Headers @{Authorization="Bearer $env:HA_TOKEN"} -NoProxy).Count`
→ 600 上下（2026-12-13 实测 632）；`git grep "eyJ"` → 无命中。

**别再这样做**：`config.local.json` 里存令牌后忘了它没被 gitignore（当前已 ignore，
但别依赖"刚好被忽略"）；或把令牌贴进聊天/日志/提交信息。

---

## S15 小米集成：没有"重新验证"按钮，登录还会"成功也失败"

**症状 A**：OAuth 过期后，HA 集成页翻遍也找不到「重新验证 / 重新配置」。
**症状 B**：点完登录链接，页面停在「登录出现错误」，或登录成功后灯依然 unavailable。

**根因**
- v0.4.7 的 `config_flow.py` **没有** `async_step_reauth` / `async_step_reconfigure` → 界面不会出现那两个按钮。
  真正入口是集成卡片上的 **「配置」** 按钮（`async_get_options_flow`）；
  进去第一件事是 `refresh_oauth_info_async()`，失败才弹出「请点击此处重新登录」。
- 回跳地址在 `const.py` 里写死为 `http://homeassistant.local:8123`，表单是
  `vol.In([OAUTH_REDIRECT_URL])` → **用户改不了**。而 HA 在 bridge 网络里，mDNS 出不来 →
  本机解析不了这个域名 → 登录必然报错。必须先用 S05/S06 修 hosts + 代理旁路。

**做法**
1. `powershell -ExecutionPolicy Bypass -File tools\add_ha_local_hosts.ps1`（修 hosts + 代理旁路，幂等）。
2. HA → 设置 → 设备与服务 → Xiaomi Home 卡片 → **配置** → Next → 点「请点击此处重新登录」
   → 登录 → 选家庭 → 选设备 → 提交。
3. 判定"真的好了"只看三条硬指标，不用盯着 UI 猜（命令见 `REFERENCE.md` §1.4）：
   注册表里 `32 lights, disabled: 0`；容器内 TLS 握手成功；`home-assistant.log` 里没有
   `Error setting up entry Xiaomi`。
4. 会看到两条无害 ERROR：`cert is not valid`（用户证书过期，会自动重签）、
   `Flow aborted: already_configured`（token 已保存）。**别去删集成重建**。

**验证**：`/api/states` 里 32 个 `light.xiaomi_*` 都在，且 `script.voice_light_*` 能调用。

**别再这样做**：删掉集成重新添加（会丢 `entity_id` 和区域映射）；
或去改 `config_flow.py` 里的回跳地址（升级会被覆盖，且属于改第三方代码）。

## S16 局域网扫不到音箱 / 没有 6053

> **2026-12-13 补充**：本项目这台设备的配网热点是 **`shuangxiangyuyin`**（不是 `shengkong`，
> 两台是不同版本），IP `192.168.31.188`；另外**沙箱里 `ping`/`Test-Connection` 被拒**，
> `port_scan.py --discover` 的 ping 阶段在这台机器上无效，改用纯 TCP connect 扫 `6053/80/8123`。

**症状**：音箱已配网（`shengkong…` 热点消失、有欢迎语），但
`py tools\port_scan.py --discover 192.168.31 -t 0.4` 扫不到 6053，`lan_find_esphome.py` 也没结果。

**根因**（按概率排序，2026-12-08 实测踩的是第 1 条）
1. 音箱连的是**另一个 SSID / 另一个频段**（小米路由器 2.4G 与 5G 常用同一个名字，
   或连到了 5G-only 的 SSID）。ESP8266 **只支持 2.4G**。
2. 路由器开了 **AP 隔离 / 访客网络**，或设备被放进 IoT VLAN。
3. 设备其实回到了配网模式（又出现 `shengkong…` 热点）＝密码错/连不上。
4. 看错端口：**6053 = ESPHome API**，8123 = HA，80 = 路由器/摄像头。

**做法**
- 先登录路由器管理页（`http://192.168.31.1`）看**这台设备此刻连的是哪个 SSID / 频段 / IP**，
  这一步比继续扫网段快 10 倍。
- 是 5G → 重新配网选 **2.4G**；有雷同名字的 SSID，建议在路由器上把 2.4G/5G 名字分开。
- 关掉 AP 隔离；把音箱和 PC 放同一网段。
- 找到后记 IP/MAC 进 `REFERENCE.md` §6，并把 `6053` 是否开放记下来。

**验证**
```powershell
py tools\port_scan.py --discover 192.168.31 -t 0.4      # 期望出现 <ip> 6053 open（MAC 前缀 A4:CF:12）
py tools\lan_find_esphome.py                            # mDNS 兜底
```

**别再这样做**：反复重扫网段并怀疑是防火墙；或在 Windows 上装 mDNS 工具折腾 ——
先看路由器客户端列表。设备没出现在目标网段，扫一万遍也没有。

---

## S17 清磁盘：哪些安装包能删、哪些删了就出事

**症状**：想清 `%TEMP%` / `Downloads`，但怕删坏软件；或者删完发现某个软件"修复/卸载"报找不到安装源。

**判据表**

| 位置 / 类型 | 能不能删 | 理由 |
|---|---|---|
| `%TEMP%` 里已装完软件的安装包（`*.msi`、`*-setup.exe`） | ✅ 能删 | 程序已装好，安装包只是残留；丢了可重下 |
| VS Code / Edge 自更新缓存（`%TEMP%\vscode-stable-user-x64\`、`EdgeUpdate\Download`） | ✅ 能删 | 只是下一版安装包的暂存 |
| 已终止 WSL 实例的 `%TEMP%\<GUID>\swap.vhdx` | ✅ 能删（**运行中的删不掉**，会报"正在被使用"） | WSL 会按需重建 |
| `C:\ProgramData\Package Cache` | ❌ **别删** | 这是 MSI 的**修复/卸载源**（本机 425 MB），删了以后改/修/卸对应软件会要你重新提供源 |
| `C:\Windows\Installer` | ❌ 别动 | Windows 自己管 |
| 被进程打开的 `*.tmp`（`BITFB27.tmp` 之类） | ⚠️ 先跳过 | 删不掉说明还在用；重启后再看 |
| 用户自己的 `Downloads` / 桌面压缩包、游戏安装器 | ❓ 问过再删 | 不是"系统垃圾"，可能是他特意留的 |

**做法**
- 先盘点再删：按扩展名 + 大小列出 `%TEMP%`、`Downloads`、`ProgramData\Package Cache`，
  过滤 `>1 MB`，人工确认哪些属于"已装软件的安装器"。
- 删除前用 `Remove-Item -WhatIf` 或先打印大小；删完报告**释放了多少 MB**（数字来自测量，见 S19）。
- 占用中的文件不要强删：`try { Remove-Item -ErrorAction Stop } catch { 记录 }`。

**验证**：目标文件不在；`Get-PSDrive C` 可用空间上升；对应软件仍能正常启动。

**别再这样做**：`Remove-Item -Recurse -Force` 扫整个 `%TEMP%` / 整个 `C:\`；
或用 `cmd /c rd /s /q` 拼路径（引号一错就删到别的目录）。

---

## S18 "密钥应该已经吊销了吧" → 用 API 实测

**症状**：文档里写着"建议吊销"，过几天就变成"应该已经吊销了"；没人能证明。

**做法**（不用登录控制台，一条请求出结论）
```powershell
$raw = Get-Content -LiteralPath firmware\voice-snr991x\key.json -Raw
$k   = [regex]::Match($raw, 'sk-[A-Za-z0-9]{16,}').Value
Write-Output ($k.Substring(0,6) + '...' + $k.Substring($k.Length-4))   # 只回显首尾
try { Invoke-RestMethod 'https://api.deepseek.com/user/balance' -Headers @{ Authorization = "Bearer $k" } -TimeoutSec 20 }
catch { Write-Output ('HTTP ' + [int]$_.Exception.Response.StatusCode) }   # 401/403 = 已失效
```
- 只调**只读**接口（余额查询），不产生费用。
- **永远不要回显完整密钥**：打印首 6 位 + 末 4 位 + 长度即可。
- 结论写进文档要带**证据 + 日期**（"2026-12-08 调 /user/balance 返回 401"），不要写"应该/大概"。

**验证**：`HTTP 401` = 已吊销；`200` + 有余额 = **还活着，立刻去平台删**（并在文档里标红）。

**别再这样做**：把"我已经去后台删了"当成已验证；或为了"验证"把密钥贴进聊天窗口。

---

## S19 文档里的数字必须来自命令输出

**症状**：同一份体积一会儿 688 MB、一会儿 657 MB；Package Cache 一会儿 412 MB、一会儿 425 MB；
文件数一会儿 152 一会儿 153。读者（包括未来的你）不知道该信哪个。

**根因**：靠记忆/估算写数字；或者数字写死在多处文档里，改一处忘另一处。

**做法**
- 任何数字先跑命令拿到，再粘贴：
```powershell
(Get-Item -LiteralPath $p).Length                                   # 单文件字节
(Get-ChildItem -LiteralPath $d -Recurse -File | Measure-Object Length -Sum).Sum   # 目录总量
@(git ls-tree -r --name-only HEAD).Count                            # 入库文件数
git rev-parse --short HEAD                                          # 提交号
```
- 换算统一用 `[math]::Round($x/1MB,1)`，别心算。
- **同一事实只写一处**：体积/清单写进 `REFERENCE.md` 或维护记录，别在 3 份文档里各写一遍。
- 数字必须带日期（"425.1 MB（2026-12-08 实测）"），因为环境会变。

**验证**：文档里每个数字都能追溯到一个命令 + 一个日期；抽查任意 3 个能复现。

**别再这样做**：改完文档"顺手"调整个数字让它看起来一致（那是在制造第二个错误）。

---

## S20 串口 `Access is denied` / `PermissionError(13)`

**症状**：`py tools\vmup_monitor.py --port COM4` 报 `could not open port 'COM4': PermissionError(13)`,
或者串口列表里有 COM4 但打不开。

**根因**：Windows 串口是**独占**句柄。占用者常见：串口助手、`snaner-app.exe`（厂商上位机）、
IDE 的串口插件、上一次没退干净的自写脚本、某些 USB 转串口驱动工具。

**做法**
- 先列口：`py tools\vmup_monitor.py --list-ports`（只列不打开）。
- 找占用进程：`Get-CimInstance Win32_SerialPort` 看设备，配合关掉 GUI 工具；
  必要时 `Get-Process | Where-Object { $_.Name -match 'snaner|putty|bridge' }`。
- 烧录前**必须先关掉所有占串口的程序**，串口句柄释放后才能烧。
- 设备没插上时 COM4 可能是**别的设备**（本机 2026-12-08 就是这种情况）：
  对比插拔前后的 `--list-ports` 输出，确认哪一个是语音模块。

**验证**：`--list-ports` 能列出 → `--port COMx --raw` 能打开并打印帧（如 `F4 F5 0B FB`）。

**别再这样做**：反复重试打开；或改代码加 `try/except` 把错误吞掉假装成功。

## S21 烧录：芯片型号 / 声学模型 / 授权音色（2026-12-13）

**症状**：工具跑到 `93%` 报 `找不到设备，可能原因1:复位失败,重新操作一 2:接入设备型号不是 SNR9912VR`。
拨底部小开关（左/右）、拔插电源、换数据线**全部无效**；把型号错的固件烧进去之后，设备**不发声、
串口 0 字节**（看起来像砖）。

**根因**（四个叠在一起，缺一条都不成）：
1. **芯片型号选错**：模板工程是 `SNR9912VR`，这台实际是 **`SNR9902VR`** → 分区表对不上，93% 收不了尾。
2. **声学模型要跟着芯片走**：9902 配 **`CN-1.3-V00969`**（9912 是 `V00874`）。
3. **音色未授权**：`voice_settings.selected_voice` 若选了带红色 `NEW` 标记的音色，TTS 合成失败 →
   固件没有播报音，表现为“哑巴”。选**不带 NEW** 的基础音色。
4. **底部开关与 BOOT 无关**（实测：拨动时串口 0 字节、HA 不掉线、照常播「欢迎使用」）→
   别指望拨开关进烧录模式。

**做法**：工具 → 设置 → **工程设置**：芯片 `SNR9902VR` + 声学模型 `CN-1.3-V00969` → 确定 →
（发音人换授权音色）→ **生成/编译** → **下载**。成功后拔插 USB（开关拨回左边）。

**验证**：① 上电听 **「启动」**（不是「欢迎使用」）；② 说唤醒词，HA 里出现 `F4 F5 01 FB`
（新固件唤醒帧是 `01`，旧的是 `03`）。

**别再这样做**：型号/音色没确认就反复烧；或靠“拨开关 + 拔插”去满足工具的复位步骤
（这台设备的运行固件**不实现** VMUP v2 的 `0x95 复位` / `0x97 进升级`，发了无响应）。

## S22 厂商工具会重编号，不按 `.sna` 里的 `cmd_XXX`

**症状**：工程文件里写的是 `cmd_015 阅读模式`，实际说「阅读模式」发出的帧却是 **`0x0D`**。

**根因**：SnanerSpeechTools **按列表顺序重新编号**：唤醒词占 `1`，命令从 **`2`** 开始。
`.sna` 里写的 `cmd_XXX` 只是标识，不是最终帧号。

**做法**：以「列表顺序 + 2」为准。本项目实测（2026-12-13）：
`播放歌曲 02 / 下一曲 03 / 上一曲 04 / 电脑大声点 05 / 电脑小声点 06 / 书房开灯 07 /
书房关灯 08 / 主卧开灯 09 / 主卧关灯 0A / 走廊开灯 0B / 走廊关灯 0C / 阅读模式 0D /
电影模式 0E / 我要睡觉啦 0F / 更亮 10 / 更暗 11 / 全屋关灯 12`，唤醒 `01`。

**验证**：说一条看一帧（`py tools\ha_state_watch.py --match shuangxiangyuyin`），和上表对照。

**别再这样做**：把 `.sna` 的 `cmd_XXX` 当帧号直接写进自动化。

## S23 Mosquitto 在 Docker Desktop（Windows 挂载）下起不来

**症状**：`docker ps` 里 `mosquitto` 状态 `Restarting (13)`；`docker logs` 只反复打印
`Info: running mosquitto as user: mosquitto` 和 `Restored 0 ...`；HA 添加 MQTT 集成报
`Failed to connect`，broker 日志 `Client ... disconnected: not authorised`。

**根因**：
1. `passwd` 是容器内**以 root** 创建的（`-rw-------`），而 broker 以 `mosquitto`（uid 1883）运行 →
   `password-file: Error: Unable to open pwfile`。
2. `log_dest file /mosquitto/log/mosquitto.log` 把**真正的错误**写进挂载文件，stdout 只剩启动几行，
   排错全靠猜。

**做法**
```powershell
# 建账号时显式指定 entrypoint（否则参数会被镜像 entrypoint 吞掉）
docker run --rm -it --entrypoint mosquitto_passwd -v "${PWD}\mosquitto\config:/m" eclipse-mosquitto:2 -c /m/passwd hasha
# 补权限
docker exec mosquitto sh -c "chmod 644 /mosquitto/config/passwd"
```
`mosquitto.conf` 里用 **`log_dest stdout`**（不要写文件）。

**验证**：`docker logs mosquitto` 出现 `Opening ipv4 listen socket on port 1883`；
`docker exec homeassistant python -c "import socket;socket.create_connection(('mosquitto',1883),3)"` 不报错；
HA 里 MQTT 集成提交成功。

**别再这样做**：用 `log_dest file` + Windows 挂载的组合；或在 `passwd` 600 权限下反复重启容器。

> 新卡片追加到 `S20` 之后、附录 A 之前。

## S24 Assist 场景口令：自定义中文句子 + 色温越界（2026-12-13）

**症状**：对 Assist 说「阅读模式」，回「抱歉，找不到名为 **阅读模** 的设备」（内置意图去猜实体名，
自定义句子完全没生效）；「电影模式」只把灯调暗、氛围灯不亮；往 `configuration.yaml` 新加
`intent_script:` 后 `intent_script.reload` 一直 **400**。

**根因**：
1. `config/custom_sentences/<语言>` 的目录名必须是 intents 仓库的语言码 **`zh-CN`**（不是 `zh`），
   文件里的 `language` 也要写 `zh-CN`。对不上就整份被忽略，文本掉到内置 `HassTurnOn` 的 `{name}`。
2. 书房灯（`light.leishi_cn_2028314155_fgl_s_2_light`）色温范围 **3500–5000 K**：写 2700 时
   `light.turn_on` 直接 **500**，脚本在这一步中止 → 后面的「开氛围灯」不执行（表现为"只暗不亮"）。
3. 新加一个**从未加载过**的集成键，`homeassistant.reload_core_config` 顶不上（实测 2026-12-13：
   重载后 `intent_script.reload` 仍 400）；必须重启 HA 一次，之后才能热重载。

**做法**
```yaml
# config/custom_sentences/zh-CN/commands.yaml
language: "zh-CN"
intents:
  VoiceReadingMode:
    data:
      - sentences:
          - "[打开|进入|切换到]阅读模式"
```
```yaml
# configuration.yaml
intent_script: !include intent_script.yaml
```
`intent_script` 里只调 `script.voice_*` 或 `button.pc_*`（红线 4）；暖端用 **3500 K**。

**验证**（改完不用重启，`conversation.reload` 即可）
```powershell
$env:HA_TOKEN = [Environment]::GetEnvironmentVariable('HA_TOKEN','User')
$h = @{Authorization="Bearer $env:HA_TOKEN";'Content-Type'='application/json'}
Invoke-RestMethod http://127.0.0.1:8123/api/services/conversation/reload -Method Post -Headers $h -Body '{}'
# 再 POST /api/services/conversation/process?return_response {"text":"阅读模式","language":"zh-CN"}
```
预期回「已切换到阅读模式」。灯的状态要等 **10–15 秒**小米云回写，立刻读会读到**上一条命令**的值
（曾因此误判电影模式没生效）。

**别再这样做**：把句子放 `custom_sentences/zh/`；写 `color_temp_kelvin: 2700`；
用 `media_player.pc`（HASS.Agent 只给 `button.pc_media_*`）；用 `script.pc_play_pause`
（旧方案残留的 `restored` 空壳，没有动作）。

## S25 唤醒模板被"回车键声"污染（2026-12-13）

> 2026-12-15：DTW 链路（`kws.py`/`enroll.py`/`templates/`/`negatives/`）已清理，本条只留作历史教训。

**症状**：`enroll.py` 录了 10~12 遍，标定 margin 尚可，但现场**一半说法唤不醒**；把模板 wav 的 RMS 打出来，
慢的那几遍是 `咔（0.1 s）→ 静 0.28 s → 词（0.2 s）`；快的那几遍连续，于是快慢两批的距离 0.65–0.84，
`keep_best` 把整批快音当离群丢掉 → 换语速就哑。用 whisper 抽查模板，还能转出「好 来吧」「」这种压根不是唤醒词的东西。

**根因**：
1. `input("按回车开始录")` 一返回就开流，**回车键的敲击声先被当成"开口"**，紧接着是停顿，再才是词；
2. 起录条件只看"单块超阈值"，一个键盘瞬态就够；
3. `enroll` 不校验录进来的内容，插话/噪音都能变成模板。

**做法**（本项目已改 `enroll.py`）
- 开流后先丢 **0.5 s**（`skip_sec`），并要求**连续 2 块**超阈值才算开口（`start_hits`）；
- **录完用 whisper 过一遍**：`py wyoming_stt.py templates\wake_XX.wav`，转不出唤醒词的直接删；
- 只按**自然语速**录一档，别刻意放慢/加快凑"多档模板"（实测刻意慢的那批反而让 `pos_max` 从 0.36 抬到 0.51）。

**验证**：模板包络应**连续无长静音**（`#`/`+` 一路到底）；`calibrate` 的 `pos_max ≤ 0.40`；
现场自然语速 10 次至少 9 次唤醒（实测 0.379–0.471，阈值 0.58）。

**别再这样做**：按回车后立刻开口；录完不抽查就直接标定；用"慢版/快版"两批人为制造多档模板。

## S26 Assist 自定义意图的四个细节（2026-12-13）

**症状**：句式写对了却回「抱歉，我无法理解您的意思」；状态问答回「发生了一个意外错误」。

**根因**：
1. `"暗[一]点"` 里 **`点` 是必需字符**，只能匹配「暗点」和「暗一点」，匹配不到「把书房灯调暗」——
   要写成 `[一][点]`（两个独立可选项）；
2. `custom_sentences` 的子目录必须是 **`zh-CN`**（不是 `zh`），文件里 `language` 也写 `zh-CN`；
3. YAML 1.1 里 **`on:` / `off:` / `yes:` / `no:` 会被解析成布尔**，当 dict 键会变成 `"true"`，
   模板 `r.on` 取不到 → 改 `is_on`；
4. intent 的 action 响应**必须经 `stop: ""` + `response_variable` 返回**，`speech` 里用
   `action_response` 取（官方写法），直接用 action 里的 `response_variable: r` 在 `speech` 中不可见。

**做法**
```yaml
VoiceStudyStatus:
  action:
    - action: script.voice_light_study_status   # 脚本里 light.* + stop 返回 dict（红线 4）
      response_variable: r
    - stop: ""
      response_variable: r
  speech:
    text: "{% if action_response.is_on %}开着，亮度 {{ action_response.pct }}%{% else %}是关的{% endif %}"
```
句子：`"把书房灯[调]暗[一][点]"`、`"书房[灯][调到]最亮"`。

**验证**：`POST /api/services/conversation/process?return_response` 逐句打，看 `speech.plain.speech`；
改完按 `script.reload` → `conversation.reload` → `intent_script.reload` 顺序重载。

**别再这样做**：只数中文字面、不看 `[]` 包住了几个字；用 `on/off` 当 YAML 键名；在 intent 的 `action`
里直接引用响应变量。

## S27 装"开机常驻"踩到沙箱三件事（2026-12-13）

**症状**：`tools\install_pc_voice_autostart.ps1` 在 DSH 里跑，`Set-ItemProperty`
`HKCU:\Software\Microsoft\Windows\CurrentVersion\Run` 抛 `SecurityException: Requested registry access is not allowed`；
测试时守护进程的 `logs\pc-voice.log` 一行都写不出来（Python 报 `PermissionError: [Errno 13]`）；
想知道"进程起来没有"，`Get-Process`/`tasklist` 又看不到。

**根因**：DSH 的 `workspace-write` 沙箱**只放行工作区根目录**的文件写（子目录 `logs\` 也拒）并**挡掉注册表写**；
进程枚举被过滤（见项目 AGENTS.md 红线 7）。这三条都不是脚本 bug。

**做法**
- 安装这一步**一次**提权跑（`danger-full-access`），或让用户在真终端自己跑：
  `powershell -ExecutionPolicy Bypass -File tools\install_pc_voice_autostart.ps1 -StartNow`
- 沙箱内先验证逻辑时用 `--log-dir <工作区根>`，把日志/锁/pid 放到能写的地方，测完删掉：
  `py tools\pc_voice_supervisor.py --log-dir D:\projects\smarthome`
- 判断"在不在跑"只看**单实例锁**（`--status` 拿得到锁 = 没在跑）+ **日志尾**，别碰进程列表

**验证**：`Get-ItemPropertyValue 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' SmartHome-PCVoice`
回读到 `"pythonw.exe" "…\tools\pc_voice_supervisor.py"`；`logs\pc-voice.log` 里有「常听中…」；
杀掉 satellite（`TerminateProcess`）后日志出现 `code=9 → 3s 后拉起` 和新的 `satellite pid=`。

**别再这样做**：在沙箱里反复重试写 Run 键 / 写 `logs\`；靠"看到 python 进程"证明守护还活着；
用 `taskkill` 判断效果（沙箱里同样被拦，`--stop` 走的是停止文件 + 锁）。

## S28 换唤醒引擎：sherpa-onnx 只有 cp313 轮子（2026-12-13）

**症状**：想给卫星换 sherpa-onnx 的 KWS 唤醒，`py -m pip install sherpa-onnx` 直接
`ERROR: No matching distribution found`；就算装上，卫星进程跑在 3.14 上也 import 不到。

**根因**（两条，缺一不可解）：
1. sherpa-onnx 官方 Python 轮子只到 **cp37–cp313**，本项目默认解释器是 **3.14.4**；
2. DSH 沙箱里 **pip 无网**（子进程出站被拒，`curl` 回 `http=000`）→ 装包必须用户在真终端跑。

**做法**（项目已固化成脚本）
- 本机有 **miniconda 3.13.12**（`C:\ProgramData\miniconda3\python.exe`，自带 pip 26.0.1）→
  `python -m venv services\pc-voice\.venv`，依赖装在 venv 里；
- `tools\pc_voice_supervisor.py` 起 satellite 时**优先用 venv 的 python**（`child_python()`），
  `tools\install_pc_voice_autostart.ps1` 也优先 venv 的 `pythonw.exe`；
- 一键装：`powershell -ExecutionPolicy Bypass -File tools\setup_voice_stack.ps1`
  （piper 容器 → venv+pip → 38 MB 模型 + 词表 → 自检；幂等，`-Force` 重下模型）。

**验证**：`services\pc-voice\.venv\Scripts\python.exe -c "import sherpa_onnx"` 不报错；
`py tools\voice_check.py` 的 C 段显示 `[ok] sherpa-onnx`、模型三项齐、`keywords.txt` 存在。

**别再这样做**：在 3.14 里硬装 sherpa（conda 建 3.11 也行，但没必要——本机已有 3.13）；
把 `.venv\` 提交进库（`.gitignore` 已有 `.venv/`）；在沙箱里反复试 `pip install`。

## S29 换 KWS 后「离线模板一个都不认」，但现场能唤醒（2026-12-13）

> 2026-12-15：离线模板测试（`--test-dir`、`voice_check.py --offline`）与 templates/negatives 已清理；
> 本条的词表/语速教训仍适用。

**症状**：切到 sherpa-onnx KWS，`kws_sherpa.py --test-dir templates` 是 **0/10**、`negatives` 0/12；
换 int8/fp32 × chunk-8/16 四种组合仍然 0/10。但**同一套词表**：真人现场 6 喊 5 中，
piper 合成的「小豆豆」（0.89 s）也稳定命中。

**根因**
1. 那 10 段模板是**被压得极快的**（0.44–0.54 s 说完 3 个音节），而这个模型按自然语速训练；
2. 三音节重复词条 `x iǎo d òu d òu` 在干净音频上同样不触发，**换成两音节 `x iǎo d òu` 才稳**
   （beam search 对连续相同音节不友好）；三种词条一起放，现场才 5/6；
3. 词表本该用 `sherpa-onnx-cli text2token --tokens-type phone+ppinyin --lexicon en.phone` 生成，
   但该 CLI 依赖 `click`（未装时直接 `ModuleNotFoundError`）→ 只能手写：
   `x iǎo d òu d òu :2.0 #0.25 @小豆豆`（`:` 越大越易触发，`#` 越小越易触发）。

**做法**
- **离线 templates 不能当 KWS 的验收判据**，只能当"有没有明显坏掉"的粗筛；验收一律现场喊 10 次。
- 词表同时放 3 音节 + 2 音节（`x iǎo d òu d òu`、`x iǎo d òu`、`d òu d òu`），阈值 `#0.25` 起步。
- 改 `models\kws\keywords.txt` 后**必须重启守护进程**（启动时加载）。
- 想让官方 CLI 可用：`services\pc-voice\.venv\Scripts\python.exe -m pip install click`（需联网）。

**验证**：日志出现 `★ 唤醒（…，预缓冲 1.0s）`；离线模板测试已删除，验收只看现场喊 10 次。

**别再这样做**：用 templates 命中率给 KWS 打分；只写 3 音节词条；以为离线不行就是模型不能用。

## S30 Docker Desktop 的 vhdx 压不动：`docker system df` 不等于空洞（2026-12-14）

**症状**：按「9 GB → 3–4 GB」瘦身：`docker system prune -a` 没东西可删；停掉 Docker 后
`Optimize-VHD -Mode Full` 只把 `docker_data.vhdx` 从 **9.01 GB** 压到 **9.00 GB**（回收 0.01 GB）。
`docker system df -v`：whisper 3.17 GB、HA 3.65 GB、piper 840 MB、mosquitto 42.4 MB，全都在用；
容器可写层合计 ~51 MB；卷 0；build cache 0。

**根因**：`docker system df` 的镜像是解压后的层大小，vhdx 里还有压缩 blob / 文件系统 / 元数据
（Docker Desktop 4.102，WSL2，containerd 镜像存储）。两者差 ~1.4 GB，不是空洞；按 df 反推
「空洞 4–6 GB」的旧估算不成立。

**做法**
- 一次性压缩：管理员终端跑 `powershell -ExecutionPolicy Bypass -File tools\compact_docker_vhdx.ps1`
  （`docker compose stop` → `docker desktop stop` → `wsl --shutdown` → `Optimize-VHD -Mode Full`）。
- 压完用普通终端 `powershell -ExecutionPolicy Bypass -File tools\boot_ha.ps1` 拉起。
- 真要再小，只能换小镜像（whisper 3.17 GB / HA 3.65 GB），不是压 vhdx 能解决的。

**验证**：2026-12-14：`docker_data.vhdx` 9.01 → 9.00 GB；重启后 `http://localhost:8123/` = 200，
端口 10200/10300/1883 都通，`py tools\voice_check.py` 全 ok；`pc-voice` 守护 pid 25652 未受影响。

**别再这样做**：拿 `docker system df` 的差值当可回收空间；为了几百 MB 反复 `Optimize-VHD`；
在镜像全被容器使用时指望 `docker system prune -a`。

## S31 satellite 运行时另开录音测试：MME 崩、门限污染（2026-12-14）

**症状**：PC 卫星常驻监听时，又起一个 `sounddevice.InputStream` 录同一只 Blue Snowball。
随后日志出现 `PortAudioError: Unanticipated host error [PaErrorCode -9999]: 'There is no driver installed on your system.' [MME error 6]`；
重启后 `环境噪声 rms=0.1003 → 说话门限 0.3010`，之后十分钟里的 KWS/Whisper 结果（`小哈声`/`小发声` 等）全不能当真。

**根因**：两路同时抓同一个 MME 输入，驱动/共享资源被搞崩；卫星启动 1.5 s 的噪声校准正好撞上脏状态，
门限被抬到远高于正常说话（正常 30 ms 帧峰值约 0.009）。

**做法**
- 测麦克风/唤醒前先停守护：`py tools\pc_voice_supervisor.py --stop`；测完用
  `powershell -ExecutionPolicy Bypass -File tools\restart_pc_voice.ps1` 重启并自检。
- 只读健康检查用 `py tools\voice_check.py`（不做麦克风录音）。

**验证**：2026-12-14 停卫星后干净测试：正常音量整体 RMS 0.0030–0.0036，Whisper 仍正确转写
`今天天气怎么样` / `打开书房灯`，KWS 命中 `小花生`；启动日志恢复 `环境噪声 rms=0.0012 → 说话门限 0.0040`。

**别再这样做**：一边让 satellite 常驻监听，一边另开进程抓同一麦克风做长录音；把并发测试里的乱转写/低电平当作麦克风结论。

## S32 唤醒了却「没听到命令」：prefill 当命令开始 + 启动噪声锁高门限（2026-12-15）

**症状**：KWS 命中正常，日志先 `★ 唤醒`，随即 `…没听到命令，回到常听`；或只转出唤醒词/乱码。
启动行 `环境噪声 rms=0.0065 → 说话门限 0.0196`，而正常说话 30 ms 帧峰值只有约 0.009；
21:57 连续三次唤醒都没录到命令。

**根因**：`record_from_stream` 用 `started = bool(prefill)` 把 1 s 预缓冲当成“命令已经开口”，
于是 `WAKE_TIMEOUT=6s` 永远走不到，0.7 s 静音就结束录音；说话门限又只在启动时用 90 分位算一次并锁死，一次瞬态就能把整场门限抬爆。

**做法**
- `prefill` 只用于回填音频、`started=False`，等真正命令语音（最多 6 s）；
- sherpa 循环维护最近约 6 s 的 30 ms 帧 RMS，取 **20 分位**估算底噪，
  门限 `max(0.004, p20*3)` 滚动更新；唤醒日志打印 `门限 x.xxxx`；
- 唤醒词自身的尾音会立刻越过门限：要求唤醒后语音累计 ≥ `MIN_COMMAND_SEC=0.35 s` 才允许静音收尾，
  否则继续等（「棉花糖」停一下再说「暂停」不再只剩唤醒词；2026-12-15 现场验证）；
- 静音结束仍 0.7 s、最长 5 s；别在卫星运行时另开录音（S31）。

**验证**：模拟输入流：唤醒后停顿 0.9 s 仍能录到命令；不开口会完整等满 6 s 再返回 None。
2026-12-15 22:35 重启日志 `环境噪声 rms=0.0013 → 说话门限 0.0040`；23:47 现场
「棉花糖」停一下→「暂停」识别成功，STT 0.69 s。

**别再这样做**：用 `bool(prefill)` 判断命令开始；用启动时一次的噪声值决定整场门限；把门限调低当万能解（先确认麦克风电平与噪声）。

## S33 换唤醒词四处没同步 + `strip_wake` 把命令开头剥掉（2026-12-14~15）

**症状**：KWS 认得新词，但 STT 转成 `小发声`/`小哈声`/`小化身`/`绵滑腾`，`strip_wake` 不认，
HA 收到「这位管家…」之类；或自定义命令开头被吃掉：`小花生 花生多少钱` → `多少钱`、
`小花生 小花盆怎么养` → `盆怎么养`。

**根因**：当前唤醒词分散在 `config.json`、`models\kws\keywords.txt`、`satellite.py` 的 `WAKE_WORDS`、
`docker-compose.yml` 的 whisper `--initial-prompt` 四处；换词漏一处就会“醒得了、听不懂”。
`WAKE_WORDS` 曾混入历史词和「小花/花生」这种短别名，`strip_wake` 遍历整个表继续剥。
TTS 合成有随机性，同一词多跑命中率波动很大，不能单独拿来选词。

**做法**
- 当前 `WAKE_WORDS` 只留当前词 + 观察到的完整误听（如 `棉花糖`/`绵花糖`/`绵滑腾`）；
  `docker-compose.yml` 的 `--initial-prompt` 同步当前词；换词后用
  `tools\restart_pc_voice.ps1`（compose 变了会重建 whisper 容器并重启卫星）。
- 用 `strip_wake` 单测确认命令开头不被误剥；最终以现场 10 次和日志为准，不靠 TTS。

**验证**：2026-12-15：`棉花糖 打开书房灯` → `打开书房灯`；`绵滑腾 放首歌` → `放首歌`；
`棉花糖 花生多少钱` → `花生多少钱`（不再误剥）；Qwen3-ASR 对 TTS `棉花糖` 转写正确。

**别再这样做**：只改 keywords 不改 prompt；把短别名/历史词混在当前剥离表里；拿 TTS 命中率决定唤醒词。

## S34 STT 选型：Whisper 偶发 10–24 s、SenseVoice 领域词错（2026-12-15）

**症状**：现场/离线部分真人短录音 STT 偶发 10–24 s（`satellite.py` 有 `耗时 STT` 日志）；
静音/噪声空转 20+ s。`--vad-filter` 后静音/噪声降到 0.03–0.23 s，真人短句仍慢
（旧真人录音 wake_06 3.3 s / wake_09 4.3 s / wake_12 10.8 s / neg_09 13.7 s，同文件稳定复现）。
换镜像自带 SenseVoice 后速度 0.07–0.17 s，却把「打开书房灯」听成「打开树房凳」、
「暗一点」→「案一点」、「棉花糖」→「棉华糖/棉花塘」，还带标点/emoji（`暂停。😊` 让 HA 报错）。

**根因**
1. 慢是 faster-whisper 的温度回退循环（长提示词/短音频触发，幻觉里会冒出提示词词条）。
   wyoming 服务端没有关回退的开关；A 矩阵（`logs\stt-matrix.txt`）证明：
   去掉提示词能压到 2.7–2.8 s 但 TTS 识别 1/7～0/7；短提示词与完整提示词同为 5/7，
   但最坏仍 8.7–8.9 s；beam 1 无帮助（full_beam1 最慢 17.75 s）。
2. 镜像 `rhasspy/wyoming-whisper:latest` 里显式 `--model small-int8` 会固定 faster-whisper；
   `--stt-library auto` 对中文会选 funasr/SenseVoice（无提示词偏置，领域词错多）；
   要 Qwen3 必须显式 `--stt-library qwen3-asr`（支持 `--initial-prompt`）。
3. ASR 输出带标点；HA 对内嵌逗号/emoji 不友好（「棉花糖。书房灯，现在多亮。」→ 旧代码只剥首尾标点）。

**做法**
- 定稿：`docker-compose.yml` 的 whisper 容器 `--stt-library qwen3-asr --language zh
  --initial-prompt "<家名词表>"`；模型 `rhasspy/qwen3-asr-0.6b-onnx-int4-merged` 缓存在
  `whisper\data`（约 749.5 MB blobs；旧 Whisper 缓存已清）。
- 卫星：识别后先 `clean_stt_text`（`re.sub(r"[\W_]+", "", text)`）再 `strip_wake`；
  HA 兜底回复用 `shorten_reply` 口播「没听懂」（4.6 s → 0.9 s）。
- 评估新后端用同一批音频：7 条 TTS 命令 + 9 条旧真人录音（原在
  `services\pc-voice\templates|negatives`，2026-12-15 已随 DTW 清理删除）；看耗时分布 + TTS 命中数，
  别用单条或纯 TTS 下结论；切换前先列取舍问用户。
- 判活在跑用 `127.0.0.1:10300` 的 wyoming `describe` 收到回包；端口开不代表模型加载完
  （首次启动下载 785 MB 时 docker-proxy 会接受连接后立刻断开）。

**验证**（2026-12-15）
- Qwen3：TTS 6/7（只错「暗一点」→「糖按一点」）、旧真人录音合计 3.03 s（最慢 0.57 s）；
  现场暂停 0.69 s、关/开书房灯 0.42/0.39 s、状态查询 0.44 s。
- 3 s 静音 0.90 s、3 s 噪声（rms 0.01）0.38 s → 都出「棉花糖。」，被 `strip_wake` 剥空、不触发动作。
- 对照：Whisper full prompt 37.91 s / 最慢 15.06 s、TTS 5/7；SenseVoice TTS 多数领域词错。

**别再这样做**：只加 `--vad-filter` 就以为慢修好了；用 `--model small-int8` 却想走 auto 后端；
为省下载直接用无提示词的后端；用 TTS 结果代替现场真人验证；静音/噪声结果不去 `strip_wake` 里看。

## 附录 A 命令速查（本项目每天都在用）

```powershell
# 起 HA（自动拉 Clash → Docker → 容器 → 等 8123）
powershell -ExecutionPolicy Bypass -File tools\boot_ha.ps1

# 修 homeassistant.local（hosts 4 条 + 代理旁路 *.local，幂等，自提权）
powershell -ExecutionPolicy Bypass -File tools\add_ha_local_hosts.ps1

# 验 HA / 验链路
(Invoke-WebRequest http://homeassistant.local:8123/ -UseBasicParsing -TimeoutSec 8).StatusCode   # 200
py tools\voice_check.py                                                                         # 语音栈自检（TTS/KWS/端口）

# 找设备
py tools\port_scan.py --discover 192.168.31 -t 0.4     # 6053=ESPHome / 8123=HA / 80=路由器
py tools\lan_find_esphome.py
py tools\ha_state_watch.py --match voice                # 学 HA Voice String 的真实取值

# 静态检查脚本（不运行）
$e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path tools\boot_ha.ps1).Path,[ref]$null,[ref]$e); @($e).Count

# 编码检查（.ps1/.bat 必须 0）
([regex]::Replace((Get-Content -LiteralPath tools\boot_ha.ps1 -Raw),'[\x00-\x7F]','')).Length

# Git
git status --short; git log --oneline -5
ssh -T git@github.com                                   # 走 ssh.github.com:443
@(git ls-tree -r --name-only HEAD).Count                # 入库文件数

# 系统事实
chcp                                                    # 936（GBK）
$PSVersionTable.PSVersion                               # 5.1.x
docker ps; docker exec homeassistant cat /config/.HA_VERSION
```

## 附录 B 文档地图与维护约定

| 文档 | 只放什么 | 不要放什么 |
|---|---|---|
| `README.md` | 一页纸入口索引 + 最常用命令 | 细节、历史 |
| `docs\ARCHITECTURE.md` | 分层设计、目录规范、为什么这么选 | 逐日进度 |
| `docs\ROADMAP.md` | 阶段状态、验收标准、**维护记录表** | 硬数据明细 |
| `docs\REFERENCE.md` | **核对过的硬数据**：版本、IP、实体 ID、代理参数、报错原文 | 计划、想法 |
| `docs\VOICE_MODULE_GUIDE.md` | 语音设备说明书解读 + 使用步骤 | 测试步骤（去 TEST_PLAN） |
| `docs\SKILLS.md` | **踩坑卡片**：症状/根因/做法/验证/别再这样做 | 硬数据（引用 REFERENCE 的节号） |

维护四条规矩：
1. **同一事实只写一处**，别处写「见 `REFERENCE.md` §1.3」。发现两处副本 → 合并掉一处。
2. **数字带日期**，且来自命令输出（S19）。
3. **改完文档跑一次里面的命令**，确认复制粘贴就能用（可验证才算写完，见 S02 的思路）。
4. 新增踩坑 → 在 §1 索引表加一行，并在附录 A 之前追加一张新编号卡（五段齐全）；
   卡里必须写「别再这样做」，否则下次还是会犯。

## 附录 C 变更记录

| 日期 | 变更 |
|---|---|
| 2026-12-08 | 首版：从 `ARCHITECTURE.md` §7/§8、`REFERENCE.md` §1.1/§1.3/§1.4/§6、`ROADMAP.md` P0.5/P4 的维护记录里抽出重复踩过的 20 个坑，固化为 S01–S20 卡片；同时把 `.clinerules\smarthome-ops.md` 指向本文（新会话自动加载"红线 6 条"） |
| 2026-12-13 | 新增 S21（烧录：芯片型号/声学模型/授权音色 + 开关与 BOOT 无关）、S22（工具按列表顺序重编号）、S23（Mosquitto 在 Windows 挂载下的 passwd 权限 + `log_dest` 坑）；索引表补 3 行 |
| 2026-12-13 | 新增 S24（Assist 场景口令：`custom_sentences/zh-CN` 语言码、书房灯色温 3500–5000 K / 2700 报 500、新集成键需重启才能热重载）；索引表补 1 行 |
| 2026-12-13 | 新增 S25（唤醒模板被回车键声污染）、S26（自定义意图四细节：`[一][点]`、`on:` 布尔键名、stop+action_response）；索引表补 2 行 |
| 2026-12-13 | 新增 S27（开机常驻的沙箱坑）、S28（sherpa 要 3.13 venv）、S29（KWS 词表/语速/离线评估），索引表补 3 行 |
| 2026-12-14 | 新增 S30（Docker Desktop vhdx 压缩实测收口） |
| 2026-12-15 | 新增 S31–S33（并发麦克风污染、prefill/说话门限、唤醒词四处同步与 strip_wake 过度剥离）；索引范围改 S01–S33 |
| 2026-12-15 | 新增 S34（STT 选型：Whisper 回退循环 / SenseVoice 领域词错 / Qwen3-ASR 定稿、`clean_stt_text`、换后端先问）；S32 补唤醒后停顿 `MIN_COMMAND_SEC`；S25/S29 标注为 DTW 历史、相关代码/录音已清理；索引范围改 S01–S34 |
