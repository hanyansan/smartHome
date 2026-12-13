# 参考数据（实测/核对记录）

本文件只放**核对过的硬数据**：实体 ID、设备参数、协议细节、实测值。
更新时请注明日期和来源。

## 1. 运行环境（2026-12-08 核对）

| 项 | 值 |
|---|---|
| Home Assistant | `2026.7.4`（`homeassistant\config\.HA_VERSION`） |
| Xiaomi Home 集成 | `v0.4.7`（custom_components\xiaomi_home） |
| 容器状态 | ✅ **运行中**（2026-12-08 22:57 重建，`http://localhost:8123` 返回 HTTP 200；23:25 小米集成重新登录成功）；上一份停机日志停在 `2026-08-01 16:35` |
| 端口 | HA `8123`，compose 用 **bridge + `"8123:8123"` 端口映射**（**不是** host 网络，原因见 §1.1 最后两行） |
| MQTT | 未安装（P2 再考虑） |
| Music Assistant | 未安装（P3） |
| `automations.yaml` / `scenes.yaml` | 空 |
| `scripts.yaml` | 6 个 `script.voice_light_*`（稳定层，语音/外部只引用这些） |
| `config\themes` | ✅ 2026-12-08 补空目录 + `.gitkeep`。`configuration.yaml` 里有 `!include_dir_merge_named themes`，之前目录不存在（当前日志里未见报错，但补齐最稳妥） |
| **复验（2026-12-13 15:05）** | 32 个 light **全部在线、0 个 unavailable**（`py bridge.py --probe`：3 盏亮 / 29 盏灭）；`GET /` → **200**、`GET /api/` → `API running.`（令牌有效）；容器 `Up 2h`、重启 0 次 |

### 1.1 宿主机容器环境（2026-12-08 实测，重要）

| 项 | 值 |
|---|---|
| Windows | Windows 11 Pro 26H2（`10.0.26300.9818`），主机名 `DESKTOP-GDULQ8U`，用户 `hanya`（本地管理员） |
| 网卡 / IP | Ethernet `192.168.31.212`（2.5 Gbps 有线，Wi-Fi 未连接），网关 `192.168.31.1`（小米路由器） |
| 系统代理 | Clash `127.0.0.1:7897`（`ProxyEnable=1`）。`ProxyOverride` 已补 **`*.local`** —— Windows 的 `<local>` **不匹配带点**的主机名，不补的话 `http://homeassistant.local:8123/` 会被送进代理返回 **502**（走 IP 是 200）。`tools\add_ha_local_hosts.ps1` 会自动维护这条旁路 |
| hosts | `tools\add_ha_local_hosts.ps1`（自提权、幂等、写完回读）维护 4 条：`homeassistant.local` + Docker Desktop 的 `host.docker.internal` / `gateway.docker.internal` / `kubernetes.docker.internal`。**不要用 `Set-Content` 重写整个 hosts**：Defender 锁文件时写入失败会把 hosts 截成 **0 字节**（2026-12-08 事故，已修复） |
| **Docker** | 原状态 ❌ 不存在（已卸载）。**2026-12-08 22:14 已重装 Docker Desktop 4.102.0 + docker CLI 29.10.1** |
| WSL | 原状态 ❌ 未启用。2026-12-08 22:11 用 DISM 启用 `Microsoft-Windows-Subsystem-Linux` + `VirtualMachinePlatform` 并重启 → 但**启用可选功能 ≠ 有 WSL2 引擎**：`wsl.exe` 仍是"桩"，报 `must be updated to the latest version`。`wsl --update`（Store）与 `winget install Microsoft.WSL` 在本机都会**无网络、无 CPU 地永久挂死**。最终方案：`tools\update_wsl.ps1` 从 GitHub 下官方 MSI（`wsl.3.0.5.0.x64.msi`，350 MB）→ `msiexec /qn` 安装 |
| Hyper-V | ✅ 完整运行（`vmms`=Running/Automatic、`vmcompute`=Running、`vEthernet (Default Switch)`=Up） |
| 一键脚本 | `tools\install_docker_ha.ps1`（提权装 Docker）；`tools\update_wsl.ps1`（提权装 WSL2 引擎，自带下载/分段拼接/校验）；`tools\install_git.ps1`（提权装 Git）；`tools\boot_ha.ps1`（起 Docker → `docker compose up -d` → 等 8123，可选 `-Bridge COMx`）；`tools\install_autostart.ps1`（注册登录自启计划任务 `SmartHome-BootHA`，**已注册，日志 `logs\boot.log`**） |
| **Git** | 原状态 ❌ 不存在。**2026-12-08 23:41 已装 Git for Windows 2.56.1**（`tools\install_git.ps1`：GitHub 直下 71.8 MB，实测 965 KB/s，Inno `/VERYSILENT` + UAC 提权，全程 18 秒；`C:\Program Files\Git\cmd` 已进系统 PATH）。仓库 `git init -b main` + 3 次提交，已推到 **`git@github.com:hanyansan/smartHome.git`** 的 `main`（152 文件 / 61317 行 / 4.79 MB，远端 HEAD `76df799`）。身份 `hanyansan <hanyansan126@126.com>`（**仓库局部**配置，全局仍为空）。认证走 **SSH ed25519**：`~/.ssh/config` 把 `github.com` 指向 **`ssh.github.com:443`**（实测国内 **22 端口不通 / 443 通**）；HTTPS+GCM 本机不可用——非交互 shell 启动时 GCM 窗口不渲染，git 会回落到控制台输密码 |
| 后续状态 | ✅ 2026-12-08 22:57 已跑通（`tools\boot_ha.ps1` 输出 `Home Assistant is up: HTTP 200`）；小米集成 OAuth 也已在 23:25 由用户在 UI 重新登录修好（时间线见 §1.4） |
| 网络模式 | compose 用 **bridge + `"8123:8123"` 端口映射**。Docker Desktop 下 `network_mode: host` 需要 GUI 开关（Settings → Resources → Network → Enable host networking），**重装后默认关闭**，表现为"容器内 `netstat` 能看到 0.0.0.0:8123，但 Windows 上访问不到" |
| 已确认的报错 | 未重启前 `docker info` 返回 `Docker Desktop is unable to start`（WSL 未生效）；重启后变成 `must be updated`（引擎包缺失，见上） |
| 已确认的报错2 | 镜像相关：原 compose 用国内源 `ghcr.nju.edu.cn`，2026-12-08 起返回 **502**（已改回官方 `ghcr.io`，直连即 401=可达）；另 **Docker Hub 直连不通**（`registry-1.docker.io` 超时），以后若要用 Docker Hub 镜像必须靠代理，见 §1.3 |

## 1.2 使用场景前提（2026-12-08 用户确认）

| 项 | 内容 |
|---|---|
| HA 在哪 | 这台 Windows 主机的 Docker 里 → **PC 关机就没有 HA** |
| 什么时候用语音装置 | 回家 → 开电脑 → 在书房用（与 PC 开机时间完全重合） |
| 什么时候用小米助手 | 日常简单开关灯，用客厅的小米语音助手（但离书房远） |
| 因此分工 | 小米助手管"开灯/关灯"；本项目管**书房灯、精确亮度、氛围灯、场景**、以后电脑音乐 |
| 选型影响 | 路线 W 的"PC 可关"优势无效；两条路都要求 PC 开着，只看口令能否自定义 |

## 1.3 网络与代理（2026-12-08 实测，必须满足）

| 项 | 实测 |
|---|---|
| 线路 | 有线 2.5 Gbps 到路由器，但**国际出口只有 ~350 KB/s**（Cloudflare 20 MB 实测 354 KB/s）；`ping 223.5.5.5` 29 ms、`8.8.8.8` 266 ms |
| PMTU | 路径 MTU ≈ 1448（`ping -f -l 1420` 通、`-l 1464` 不通），PPPoE 正常现象 |
| Docker Hub | 直连 ❌ `registry-1.docker.io/v2/` 10 s 超时（`status=000`）→ **不开代理就拉不到 `homeassistant` 镜像** |
| 代理软件 | `C:\Program Files\Clash Verge\clash-verge.exe`（**必须处于运行状态**），混合端口 `127.0.0.1:7897`（7890 / 10808 均不开） |
| 代理效果 | Cloudflare 20 MB：直连 354 KB/s → **走代理 3.5 MB/s**；Docker Hub：超时 → `401`（= 可达）；GitHub 单连接 ≈ 170–500 KB/s |
| Docker 用代理 | `%APPDATA%\Docker\settings-store.json`：`ProxyHTTPMode=manual`、`OverrideProxyHTTP/OverrideProxyHTTPS=http://127.0.0.1:7897`、`OverrideProxyExclude=localhost,127.0.0.1`（原文件备份 `settings-store.json.bak-20261208`；Docker 启动后会把键名规范化成这种大小写） |
| 大文件下载 | GitHub releases 单连接被限速 → 用 `curl -x http://127.0.0.1:7897 -r a-b` **分段并行**（6 段实测 ~1.3 MB/s，单段 ~170 KB/s），`cmd /c copy /b` 拼接后校验总字节数；`tools\update_wsl.ps1` 已封装 |
| 容器出口 | **Docker Desktop 把容器所有出站流量在网络层转给上面那个代理**（不只影响拉镜像）：2026-12-08 23:20 实测，停掉 Clash 后容器内连**裸 TLS socket** 都抛 `SSLEOFError`，**`NO_PROXY` 绕不过去**（容器里明文 HTTP 会直接回 `HTTP Error 500: ... via app settings HTTP proxy http://127.0.0.1:7897`）。表现就是 `Cannot connect to host ha.api.io.mi.com:443 ssl:default [None]` → 32 个灯全部不可用 |
| 启动自检 | `tools\boot_ha.ps1` 探测 `127.0.0.1:7897`，**没开就自动 `Start-Process clash-verge.exe` 并最多等 30 s**（实测 0.7 s 就监听），结果写 `logs\boot.log` |

## 1.4 小米集成重新登录（2026-12-08 卡点与解法）

当前版本：`custom_components/xiaomi_home` **v0.4.7**（见其 `manifest.json`）。
OAuth token 过期后的日志特征：

```
ERROR [custom_components.xiaomi_home.miot.miot_client] refresh oauth info error (3207539731, cn),
      invalid http response, {"code":-6,"message":"{\"error\":96009,\"error_description\":\"invalid refresh token\"...}"}
ERROR [custom_components.xiaomi_home.miot.miot_storage] load_pem_x509_certificate failed, cert is not valid
ERROR [homeassistant.config_entries] Error setting up entry Xiaomi: 3207539731 [中国大陆] for xiaomi_home
      MIoTHttpError: mihome api get failed, unauthorized(401)
```

### 入口是「配置」按钮，不是「重新验证」

- v0.4.7 的 `config_flow.py` **没有** `async_step_reauth` / `async_step_reconfigure`
  → HA 界面**不会**出现「重新验证 / 重新配置」按钮，找不到是正常的，不是你看漏了
- 真正的入口是集成卡片上的 **「配置」**按钮：
  `async_get_options_flow` 定义在 `config_flow.py:969`；
  OptionsFlow 的 `async_step_init`（`config_flow.py:1108`）第一件事就是
  `refresh_oauth_info_async()`（`miot/miot_client.py:536`，内部 `except … return False`，
  **不抛异常**）→ 返回 False → `async_step_auth_config` → `async_step_oauth`
  → 页面出现「请点击此处重新登录」（文案键 `options.progress.oauth`）
- 之后依次：家庭选择 → 设备筛选 → 确认提交
- 集成本来还会用 `persistent_notification` 弹一条
  「认证信息已过期。请进入集成页面，点击"配置"按钮重新认证。」（`invalid_oauth_info`）

### 必须先把 homeassistant.local 解析到本机

`const.py:135` 把回跳地址写死为 `http://homeassistant.local:8123`，
`config_flow.py:274` 拼成 `f'{OAUTH_REDIRECT_URL}/{webhook_path}'`，
而表单里是 `vol.In([OAUTH_REDIRECT_URL])` —— **用户改不了**。
本机实测该域名 `DNS name does not exist`（HA 跑在 bridge 网络里，mDNS 广播出不了容器），
不修就会在点完登录后停在「登录出现错误」。

修复脚本（幂等、自提权、带日志）：

```powershell
powershell -ExecutionPolicy Bypass -File tools\add_ha_local_hosts.ps1
```

做的事：把默认路由网卡的 IPv4 写进 hosts → `192.168.31.212  homeassistant.local`，
原文件备份为 `hosts.bak-<时间戳>`，刷新 DNS 缓存，并自检
`http://homeassistant.local:8123/` 是否返回 200；过程写 `logs\hosts_fix.log`。
**换 IP 或换网卡后重跑一次即可。**

### 2026-12-08 23:25 成功登录的时间线（用来判断"是不是真的好了"）

| 时刻 | 现象 | 含义 |
|---|---|---|
| 23:25:23 | `.storage\xiaomi_home\miot_config\3207539731_cn.dict` 被改写 | **新 token 已落盘**（auth_info 就存在这个文件里） |
| 23:25:23 | `ERROR [xiaomi_home.config_flow] task_oauth exception, Flow aborted: already_configured` | **无害**：OAuth 走完后发现同账号条目已存在而 abort，token 已经保存 |
| 23:25:40 | `load_pem_x509_certificate failed, cert is not valid` | token 有效，但**用户证书**过期（这条 ERROR 出现后会自动修复，别被吓到） |
| 23:25:42 | `cert\3207539731_cn.cert`（664 B）被改写 | 证书已从云端重签，**无需人工处理** |
| 23:25:44 | `miot_devices\3207539731_cn.dict`（19 KB）被改写 | 云端设备清单拉取成功 |
| 23:25:46–48 | `miot_specs\*.dict` 全刷 + 大批 `xiaomi_home ... sets an entity ID` WARNING | 平台开始建实体 = **setup 成功**；这些 WARNING 是 v0.4.7 与 HA 2026.x 的兼容性噪音，可忽略 |

判定"真的好了"的三条硬指标（不必登录 UI）：

```powershell
# 1) 注册表里 32 个 light 都在，且没被禁用（期望输出：32 lights, disabled: 0）
py -c "import json,io;d=json.load(io.open(r'homeassistant/config/.storage/core.entity_registry',encoding='utf-8'));L=[e for e in d['data']['entities'] if e.get('platform')=='xiaomi_home' and e['entity_id'].startswith('light.')];print(len(L),'lights, disabled:',len([e for e in L if e.get('disabled_by')]))"

# 2) 容器能连小米云（期望 TLSv1.2；连 baidu 也失败 = Clash 没开，见 §1.3）
docker exec homeassistant python3 -c "import socket,ssl;s=socket.create_connection(('ha.api.io.mi.com',443),10);print(ssl.create_default_context().wrap_socket(s,server_hostname='ha.api.io.mi.com').version())"

# 3) 本次启动的日志里没有 setup 失败
docker exec homeassistant sh -c "grep -c ERROR /config/home-assistant.log; grep 'Error setting up entry Xiaomi' /config/home-assistant.log"
```

「看不到齿轮/描边按钮，只有 Xiaomi Home 卡片，点一下就进去」是**正常的**：
点卡片进的是集成详情页，条目那一行上才有「配置」；实在找不到时
`⋮` → `删除` → `+ 添加集成` → Xiaomi Home（区域选 **中国大陆**）效果等价
（`homeassistant\config\scripts.yaml` 用 `entity_id: all`，条目 ID 变了也不影响那 6 条脚本）。

## 2. 灯具清单（32 个 light 实体）

按区域排序；`all` 目标会把「指示灯」也算进去（路由器指示灯），所以脚本要显式列灯具。

| 区域 | 设备名 | entity_id |
|---|---|---|
| 客厅 | 客厅主灯 | `light.leishi_cn_2004474030_fgl_s_2_light` |
| 客厅 | 客厅主灯（氛围） | `light.leishi_cn_2004474030_fgl_s_4_ambient_light` |
| 客厅 | 客厅筒灯1 | `light.xiaomi_cn_2142207189_btlm2_s_2_light` |
| 客厅 | 客厅筒灯2 | `light.xiaomi_cn_2103072966_btlm2_s_2_light` |
| 客厅 | 客厅筒灯3 | `light.xiaomi_cn_2141770447_btlm2_s_2_light` |
| 客厅 | 客厅筒灯4 | `light.xiaomi_cn_2103015006_btlm2_s_2_light` |
| 客厅 | 客厅筒灯5 | `light.xiaomi_cn_2142110638_btlm2_s_2_light` |
| 客厅 | 客厅筒灯6 | `light.xiaomi_cn_2103120603_btlm2_s_2_light` |
| 客厅 | 客厅筒灯7 | `light.xiaomi_cn_2103124232_btlm2_s_2_light` |
| 客厅 | 客厅筒灯8 | `light.xiaomi_cn_2141772579_btlm2_s_2_light` |
| 客厅 | 客厅筒灯9 | `light.xiaomi_cn_2141590232_btlm2_s_2_light` |
| 客厅 | 郁三山（路由器指示灯） | `light.xiaomi_cn_1174974870_rn04_s_5_indicator_light` |
| 餐厅 | 餐厅灯 | `light.leishi_cn_2027482729_eps126_s_2_light` |
| 餐厅 | 餐厅灯（氛围） | `light.leishi_cn_2027482729_eps126_s_4_ambient_light` |
| 餐厅 | 餐厅筒灯1 | `light.xiaomi_cn_2142110643_btlm2_s_2_light` |
| 餐厅 | 餐厅筒灯2 | `light.xiaomi_cn_2142213822_btlm2_s_2_light` |
| 餐厅 | 餐厅筒灯3 | `light.xiaomi_cn_2141768177_btlm2_s_2_light` |
| 餐厅 | 餐厅筒灯4 | `light.xiaomi_cn_2142213852_btlm2_s_2_light` |
| 餐厅 | 餐厅筒灯5 | `light.xiaomi_cn_2142208535_btlm2_s_2_light` |
| 餐厅 | 餐厅筒灯6 | `light.xiaomi_cn_2103124168_btlm2_s_2_light` |
| 走廊 | 走廊筒灯1 | `light.xiaomi_cn_2141588574_btlm2_s_2_light` |
| 走廊 | 走廊筒灯2 | `light.xiaomi_cn_2103017148_btlm2_s_2_light` |
| 走廊 | 走廊筒灯3 | `light.xiaomi_cn_2103083684_btlm2_s_2_light` |
| 走廊 | 走廊筒灯4 | `light.xiaomi_cn_2103050811_btlm2_s_2_light` |
| 卧室 | 主卧5 | `light.xiaomi_cn_2148768229_thin02_s_2_light` |
| 卧室 | 筒灯衣帽间 | `light.xiaomi_cn_2142166577_btlm2_s_2_light` |
| 次卧 | 次卧灯 | `light.leishi_cn_2025861302_fgl_s_2_light` |
| 次卧 | 次卧灯（氛围） | `light.leishi_cn_2025861302_fgl_s_4_ambient_light` |
| 书房 | 书房灯 | `light.leishi_cn_2028314155_fgl_s_2_light` |
| 书房 | 书房灯（氛围） | `light.leishi_cn_2028314155_fgl_s_4_ambient_light` |
| 书房 | rn01_minet_4578（路由器指示灯） | `light.xiaomi_cn_2039182459_rn01_s_5_indicator_light` |
| 门口 | 筒灯门口 | `light.xiaomi_cn_2103090328_btlm2_s_2_light` |

> 来源：`.storage\core.entity_registry` + `core.device_registry` + `core.area_registry`（2026-12-08 解析）
> 这 4 个雷士设备每个暴露 2 个 light（主灯 + 氛围灯），别当成两盏不同的灯。

## 3. 语音设备（厂商说明书截图 + HA 设备页）

| 项 | 值 |
|---|---|
| HA 集成 | ESPHome（`homeassistantvoice`） |
| 设备名 / 型号 | `Homeassistantvoice` / `d1_mini`（ESP8266） |
| 固件 | ESPHome `2026.3.3 (2026-04-19)` |
| MAC | `A4:CF:12:C6:A0:4E` |
| 配网热点 | `shengkong…`（2.4G only） |
| 默认唤醒词 | 小肚小肚 / 小肚你好 / 肚肚你好 |
| 暴露实体 | 按钮：Full volume、Lowest volume、Volume up、Volume down、Send Reminder、Send Warning；传感器：`HA Voice String` |
| 触发方式 | `HA Voice String` 状态变化（说明书："每次声控的时候这个值会变动"） |
| 烧录模式 | 音箱底部小开关**向右拨**再烧录，烧完拨回 |

## 4. 固件工程侧（SNR991X / `projects\cn`）

| 项 | 值 |
|---|---|
| 工程文件 | `firmware\voice-snr991x\projects\cn\cn.sna`（JSON，5.6 KB，无绝对路径） |
| 固件产物 | `projects\cn\Firmware_2.0.0.bin`（1.6 MB，2026-06-07） |
| 芯片 / 分区 | CI1302（`config.ini`），ASR 模型 / 命令词 / DNN / 用户代码 / 语音 / 模块 / NVRAM |
| 串口 | UART0，9600 8N1，无校验 |
| 帧（工程配置） | `F4 F5 <cmd_id> FB` |
| 帧（SDK 生成代码） | `F4 06 <cmd_id> FB`（第二字节是长度） |
| 命令 ID 1–12 | 见 `firmware\voice-snr991x\README.md` 第 3 节 |

## 5. 本机串口（2026-12-08）

| 项 | 值 |
|---|---|
| 现有串口 | `COM4 — USB Serial Device`（`Win32_SerialPort.Status = OK`） |
| 打开结果 | `PermissionError(13) / Access to the port 'COM4' is denied`（被占用） |
| 结论 | 语音设备当时**未连接**；COM4 属于其它设备，抓包/烧录前要关掉占用它的程序 |

## 6. 局域网扫描（2026-12-08 22:0x）

工具：`py tools\port_scan.py --discover 192.168.31 -t 0.4`、`py tools\lan_find_esphome.py`

| 结果 | 值 |
|---|---|
| 网段 | `192.168.31.0/24`（网关 = 小米路由器 `192.168.31.1` / `d4-53-2a-40-50-a0`） |
| ping 在线 | 18 台；ARP 表 34 条 |
| 开放 80 的 | `192.168.31.1`（路由器）、`192.168.31.170`（另一台小米设备） |
| **开放 6053（ESPHome API）** | **无** |
| **开放 8123（HA）** | **无** |
| mDNS（`_esphomelib/_http/homeassistantvoice`） | 0 条响应（可能被 Windows 防火墙挡，或设备不在网段） |
| 结论 | ① 局域网里没有正在运行的 HA；② **语音音箱当时还没有出现在这个网段**（用户已配网、热点已消失，但扫不到） |

> 音箱找不到时的排查顺序见 `docs\VOICE_MODULE_GUIDE.md` 第 10 节。

## 7. 实测记录（待填，设备到手后按顺序补）


| 日期 | 口令 | `HA Voice String` 取值 | 备注 |
|---|---|---|---|
| | 小肚小肚（唤醒） | | |
| | 最大音量 | | |
| | 最小音量 | | |
| | 增大音量 | | |
| | 减小音量 | | |
| | 最大亮度 | | 若没有此口令 → 走路线 S 改固件 |
| | 最小亮度 | | |
| | UART 抓帧 | | `vmup_monitor.py --raw` 原始字节 |

## 8. Xiaomi 集成参数与实体统计（2026-12-08 核对）

> 本节内容原在根目录 `PROJECT_OVERVIEW.md`，该文件已于 2026-12-08 合并到此处并删除。

| 项 | 值 |
|---|---|
| 域 / 名称 | `xiaomi_home` / Xiaomi Home |
| 版本 | `v0.4.7`（`custom_components\xiaomi_home\manifest.json`） |
| 云区域 / 账号 | 中国大陆 `cn` / `3207539731` |
| 集成语言 | `zh-Hans` |
| 控制模式 | `auto`（云端 HTTP 与本地 MQTT/MIPS 之间自动选择） |
| 区域命名规则 | `room`（按米家房间名建 HA area） |
| 非标准实体隐藏 | 关闭（所以实体总数偏多） |
| 二进制实体布尔模式 | 开启 |

规模（`.storage\core.device_registry` / `core.entity_registry`）：

| 项 | 数量 |
|---|---|
| 小米设备 | 29 台 |
| 实体总数 | 564 |
| switch / number / button / notify | 155 / 137 / 73 / 92 |
| sensor / light / select | 35 / **32** / 25 |
| event / text / media_player | 7 / 7 / 1 |

设备按区域：客厅 12、餐厅 7、走廊 4、卧室 2、书房 2、门口 1、次卧 1（合计 29）。
**实体多 ≠ 设备多**：MIoT 标准属性与自定义属性会同时映射到多个平台。

长期风险：v0.4.7 拿 `xiaomi_home.*` 当实体域，日志里那批
`sets an entity ID ... which is not a valid entity domain` 的 WARNING 就是这个原因，
HA **2027.5.0** 之后会失效。届时只需要改 `scripts.yaml` 内部的 `light.*` 引用，
外部（语音、自动化、桥）只认 `script.voice_*`，不受影响。
