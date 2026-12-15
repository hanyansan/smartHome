# 参考数据（实测/核对记录）

本文件只放**核对过的硬数据**：实体 ID、设备参数、协议细节、实测值。
更新时请注明日期和来源。

## 1. 运行环境（2026-12-08 核对）

| 项 | 值 |
|---|---|
| Home Assistant | `2026.12.1`（`homeassistant\config\.HA_VERSION`，2026-12-13 核对；旧记录写的 `2026.7.4` 已过期） |
| Xiaomi Home 集成 | `v0.4.7`（custom_components\xiaomi_home） |
| 容器状态 | ✅ **运行中**（2026-12-08 22:57 重建，`http://localhost:8123` 返回 HTTP 200；23:25 小米集成重新登录成功）；上一份停机日志停在 `2026-08-01 16:35` |
| 端口 | HA `8123`，compose 用 **bridge + `"8123:8123"` 端口映射**（**不是** host 网络，原因见 §1.1 最后两行） |
| MQTT | ✅ **2026-12-13 建立**：`mosquitto` 容器（`eclipse-mosquitto:2`，1883）+ HA「MQTT」集成 + Windows 端 HASS.Agent 2.2.1，详见 §10 |
| Music Assistant | 未安装（P3） |
| `automations.yaml` | **1 条**：`voice_string_to_actions`（17 条语音帧 → 灯/PC 动作，2026-12-13 重写；旧名 `voice_string_to_lights` 已废弃，实体在注册表里显示为 `unavailable`） |
| `scenes.yaml` | 空 |
| `scripts.yaml` | **19 个** `script.voice_light_*`（全屋/客厅/书房/主卧/走廊、阅读/电影/睡觉/亮度步进；稳定层）。**原来的 5 个 `pc_*` 信箱脚本已于 2026-12-13 删除**，PC 控制走 HASS.Agent 的 `button.pc_*` |
| `config\themes` | ✅ 2026-12-08 补空目录 + `.gitkeep`。`configuration.yaml` 里有 `!include_dir_merge_named themes`，之前目录不存在（当前日志里未见报错，但补齐最稳妥） |
| **复验（2026-12-13 15:05）** | 32 个 light **全部在线、0 个 unavailable**（当时用 `bridge.py --probe` 统计：3 盏亮 / 29 盏灭；该脚本已于 2026-12-13 清理，改用 `/api/states` 或 HA 界面核对）；`GET /` → **200**、`GET /api/` → `API running.`（令牌有效）；容器 `Up 2h`、重启 0 次 |

### 1.1 宿主机容器环境（2026-12-08 实测，重要）

| 项 | 值 |
|---|---|
| Windows | Windows 11 Pro 26H2（`10.0.26300.9818`），主机名 `DESKTOP-GDULQ8U`，用户 `hanya`（本地管理员） |
| 网卡 / IP | Ethernet（2.5 Gbps 有线，Wi-Fi 未连接），网关 `192.168.31.1`（小米路由器）。**IP 走 DHCP**：2026-12-08 是 `.212`，2026-12-13 是 `.213` |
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

## 3. 语音设备（2026-12-13 实测。**当天已换烧新固件**，下表是换完之后的现状）

| 项 | 值 |
|---|---|
| HA 集成 | ESPHome，**手动添加**（主机 `192.168.31.188`、端口 `6053`、未设加密密钥）。HA 在 Docker bridge 里收不到 mDNS，**不会出现"已发现"卡片** |
| 设备原始名 / 实体前缀 | `shuangxiangyuyin` / `shu_fang_shuangxiangyuyin`（用户命名：书房 + 原始名） |
| MAC | `F4:CF:A2:F8:7B:AA`（`f4:cf:a2` 是 Espressif OUI） |
| IP | `192.168.31.188`（书房 → 经 `.170` 无线子节点桥接；同网段内搬动后 DHCP 仍给同一地址） |
| 配网热点 | **`shuangxiangyuyin`** —— 不是说明书写的 `shengkong`（两台是两个版本） |
| 加密方式 | 路由器 2.4G = `psk2`（WPA2-PSK），`wifimode=11ax`，信道 2 |
| 芯片（烧录时选） | **`SNR9902VR`** + 声学模型 **`CN-1.3-V00969`** + 授权音色（选带红色 `NEW` 的会合成失败）。见 §11 |
| 唤醒词 / 回复 | `小肚小肚` → 回 **「在」**；命令窗口 **8 秒**，超时回「再见」并发 `F4 06 FF FB`；开机提示 **「启动」**（旧固件是「欢迎使用」，这是最快的新旧判据） |
| 暴露实体（4 个） | `sensor.*_voice_command_string`（值为 UART 原始帧）、`switch.*_led`、`button.*_send_reminder`、`button.*_send_warning`。**没有音量按钮**，也没有 `HA Voice String` 这个名字 |
| 触发方式 | `sensor.shu_fang_shuangxiangyuyin_voice_command_string` 的状态变化，值是 `F4 F5 <cmd> FB` 形式的 hex 串 |
| 唤醒帧 | **`F4 F5 01 FB`**（新固件；换固件前是 `03`） |
| 17 条命令帧 | 见 §7 的表（工具按**列表顺序**编号：唤醒 1、命令从 2 起） |
| 烧录模式 | ❌ **底部小开关与 BOOT 无关**（拨动时串口 0 字节、HA 不掉线、照常播报）。烧录靠工具自动完成，见 §11 |

> 说明书那台（PDF 截图）是 **ESPHome `2026.3.3` / MAC `A4:CF:12:C6:A0:4E` / 6 个按钮 / `HA Voice String`**；
> 本项目这台是另一个版本（4 个实体、传感器叫 `Voice Command String`）。**照说明书抄命令词会全部失败**——词表是实测出来的。
>
> **换固件前**那台的状态（历史对照）：唤醒帧 `03`，只认「打开所有灯光」(`0A`) / 「关闭所有灯光」(`0B`)，
> 其余词（最大音量/最大亮度/打开灯光…）全部不识别。

## 4. 固件工程侧（SNR991X / `projects\cn`）

> **本项目实际在用的工程是 `projects\cn-voice-v1\cn-voice-v1.sna`（17 词，芯片 `SNR9902VR`）**，
> 见 §11。下面这张表描述的是厂商示例工程 `projects\cn`，仅作参考。

| 项 | 值 |
|---|---|
| 工程文件 | `firmware\voice-snr991x\projects\cn\cn.sna`（JSON，5.6 KB，无绝对路径） |
| 固件产物 | `projects\cn\Firmware_2.0.0.bin`（1.6 MB，2026-06-07） |
| 芯片 / 分区 | CI1302（`config.ini`），ASR 模型 / 命令词 / DNN / 用户代码 / 语音 / 模块 / NVRAM |
| 串口 | UART0，9600 8N1，无校验 |
| 帧（工程配置） | `F4 F5 <cmd_id> FB` |
| 帧（SDK 生成代码） | `F4 06 <cmd_id> FB`（第二字节是长度） |
| 命令 ID 1–12 | 见 `firmware\voice-snr991x\README.md` 第 3 节 |

## 5. 本机串口（2026-12-13 复测）

| 项 | 值 |
|---|---|
| 现有串口 | `COM4`（`USB VID:PID=1B3F:0123`）、`COM6`（`USB VID:PID=1A86:7522`，CH34x） |
| `COM4` | 仍被别的程序占用：`PermissionError(13) / Access is denied`（2026-12-08 就如此）。**不是音箱** |
| `COM6` | **就是音箱的 UART**：9600 8N1 打开成功，`py tools\vmup_monitor.py --port COM6 --raw` 抓到的帧与 HA 传感器值**完全一致** |
| 抓到的序列（2026-12-13 16:04-16:06） | `F4 F5 03 FB`（唤醒）→ 9 秒后 `F4 06 FF FB`（超时）；命令帧出现在唤醒后 3 秒左右，如 `F4 F5 0A FB` |
| 注意事项 | 抓包和烧录**不能同时**：同一个口只能一个进程占用 |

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
| **复扫（2026-12-13）** | 音箱已配网并在书房：`192.168.31.188:6053` **开放**；路由器 `devicelist` 里名字 `shuangxiangyuyin`、挂在子节点 `D4:53:2A:40:D9:FD`（`.170`）下 |

> 音箱找不到时的排查顺序见 `docs\VOICE_MODULE_GUIDE.md` 第 10 节。
>
> **沙箱限制（2026-12-13 实测）**：`Test-Connection` / 子进程 `ping` 报
> `An exception occurred during a Ping request`，所以 `lan_find_esphome.py --sweep` 与
> `port_scan.py --discover` 的 ping 阶段在 DSH 沙箱里**全部无效**（ARP 只填到 14 条）。
> 可用的替代：纯 TCP connect 扫 `6053/80/8123/3232`（能从 ARP 侧确认对方存在），
> 或用路由器 API（见 §9）读 `devicelist`。

## 7. 实测记录：17 条命令的帧表（2026-12-13 烧录后实测）

传感器：`sensor.shu_fang_shuangxiangyuyin_voice_command_string`（值 = UART 原始帧）。
串口交叉验证：`COM6`，9600 8N1，`py tools\vmup_monitor.py --port COM6 --raw`。

**编号规则**：工具按**列表顺序**重新编号（唤醒占 `1`，命令从 `2` 起），**不认 `.sna` 里的 `cmd_XXX`**（S22）。

| 帧 | 口令（`/` 同义词） | HA 动作脚本 | 实测 |
|---|---|---|---|
| `F4 F5 01 FB` | 唤醒 `小肚小肚` | （忽略） | ✅ 每次唤醒都发 |
| `F4 F5 02 FB` | 播放歌曲 / 播放音乐 | `button.pc_music_play`（网易云热键，见 §12.2） | ✅ |
| `F4 F5 03 FB` | 下一曲 / 下一首 | `button.pc_music_next` | — |
| `F4 F5 04 FB` | 上一曲 / 上一首 | `button.pc_music_prev` | — |
| `F4 F5 05 FB` | 电脑大声点 / 音量大点 | `button.pc_volume_up`（系统音量） | — |
| `F4 F5 06 FB` | 电脑小声点 / 音量小点 | `button.pc_volume_down`（系统音量） | — |
| `F4 F5 07 FB` | 书房开灯 / 开书房灯 | `script.voice_light_study_on` | — |
| `F4 F5 08 FB` | 书房关灯 / 关书房灯 | `script.voice_light_study_off` | — |
| `F4 F5 09 FB` | 主卧开灯 / 开主卧灯 | `script.voice_light_bedroom_on`（主卧灯 + 衣帽间） | — |
| `F4 F5 0A FB` | 主卧关灯 / 关主卧灯 | `script.voice_light_bedroom_off` | — |
| `F4 F5 0B FB` | 走廊开灯 / 开走廊灯 | `script.voice_light_hall_on`（4 筒灯） | — |
| `F4 F5 0C FB` | 走廊关灯 / 关走廊灯 | `script.voice_light_hall_off` | — |
| `F4 F5 0D FB` | 阅读模式 / 书房阅读 | `script.voice_light_study_read`（100% + 5000K，氛围灯灭） | ✅ |
| `F4 F5 0E FB` | 电影模式 / 观影模式 | `script.voice_light_study_movie`（15% + 2700K，氛围灯亮） | ✅ |
| `F4 F5 0F FB` | 我要睡觉啦 / 睡觉了 | `script.voice_light_goodnight`（全屋灭 → 主卧 10%） | — |
| `F4 F5 10 FB` | 更亮 / 亮一点 | `script.voice_light_study_step_up`（+20%） | — |
| `F4 F5 11 FB` | 更暗 / 暗一点 | `script.voice_light_study_step_down`（−20%） | — |
| `F4 F5 12 FB` | 全屋关灯 / 都关掉 | `script.voice_light_all_off` | ✅ |
| `F4 06 FF FB` | （8 秒无有效命令） | （忽略） | ✅ |

自动化：`automation.yu_yin_kou_ling_dong_zuo`（`mode: queued`，`max: 4`）。
端点确认（2026-12-13）：说「播放歌曲」后，`script.pc_play_pause.last_triggered` 与
`automation...last_triggered` 同步更新。

> **换固件前**（历史对照）：唤醒帧 `03`，只认「打开所有灯光」(`0A`) /「关闭所有灯光」(`0B`)；
> 当时自动化叫 `voice_string_to_lights`，管书房灯。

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

## 9. 小米路由器 API（2026-12-13 实测，只读；排障用）

两台小米路由器，**都是 Wi-Fi 7 全屋路由 BE3600 Pro，组了无线 mesh**：

| | `192.168.31.1` | `192.168.31.170` |
|---|---|---|
| 型号 / 角色 | `RN04` / 主节点（`mode=0`，`locale=客厅`） | `RN01` / 无线子节点（`mode=1`，`link_type=wireless`） |
| 名字 | `青三山` | `rn01_minet_4578`（默认名，未改） |
| 固件 | 1.0.94 | 1.0.74 |
| 客户端 | 直连 11 台 | 11 台（桥接，IP 仍是 `192.168.31.x`） |

**免登录接口**（不需要 stok，直接 GET）：

- `GET /cgi-bin/luci/api/xqsystem/init_info` → 型号、`routername`、`romversion`、`features`、`mesh_nodes`
- `GET /cgi-bin/luci/api/xqsystem/fac_info` → `wl0_ssid` / `wl1_ssid`（2.4G/5G 名字）、`peer1`

**需要 stok**：浏览器登录后台后，地址栏形如 `/cgi-bin/luci/;stok=<32 位十六进制>/web/home`，
取 `stok=` 后面那串，然后 `GET /cgi-bin/luci/;stok=<stok>/api/<下面这些>`：

| 路径 | 内容 |
|---|---|
| `misystem/devicelist` | 客户端列表：`name` / `mac` / `ip` / `online` / `isap` / `parent` |
| `misystem/status` | 汇总计数（`count.all` / `count.online`） |
| `misystem/topo_graph` | 拓扑：`leafs[].link_type=wireless` + `mode=1` 即无线子节点 |
| `xqnetwork/wifi_detail_all` | 两个频段的 `ssid` / `channel` / `wifimode` / `ax` / `encryption` / `kickthreshold`。**响应里含 `password` 字段，打印前必须滤掉** |
| `xqnetwork/lan_info` / `wan_info` | LAN 网段与 WAN 状态 |

本固件**没有**的路径（404，别浪费时间）：`misystem/band_list`、`xqnetwork/wifi_filter`、
`misystem/access_control`、`xqsystem/get_mac_filter`。

两个坑（都踩过）：

1. **Windows 侧必须加 `-NoProxy`**：Clash 全局代理会把 `http://192.168.31.x/` 送进代理，
   返回 **502 Bad Gateway**（`Invoke-WebRequest` 默认读系统代理）。
2. 子节点的 `devicelist` 可能是 **0 条**、`wan_info` 显示 `link=0` 无 IP —— 那是无线子节点的
   正常表现，**不代表它没工作**；判断拓扑要看 `topo_graph`。

## 10. MQTT（Mosquitto 容器 + HASS.Agent，2026-12-13 建立）

| 项 | 值 |
|---|---|
| 容器 | `eclipse-mosquitto:2`，服务名/容器名 **`mosquitto`**，`restart: unless-stopped`，端口 `1883:1883` |
| 网络 | 与 HA 同在 compose 默认网络 `smarthome_default`；HA 内解析 `mosquitto` → `172.18.0.x` |
| 配置 | `mosquitto/config/mosquitto.conf`；账号密码文件 `mosquitto/config/passwd`（**不入库**，见 `.gitignore`） |
| 账号 | `hasha` / 当前为临时简单密码（打通链路用，之后可换） |
| HA 集成 | 「MQTT」→ Broker 填 **`mosquitto`**（**不是** `127.0.0.1`，那是容器自己）+ `1883` + `hasha` + 密码 |
| Windows 侧 | HASS.Agent 填 **`127.0.0.1:1883`**（走宿主机端口映射） |

**两个必踩的坑**（详见 `SKILLS.md` S23）：

1. `passwd` 由容器内 root 创建是 `600` → broker（uid 1883）读不了 → `docker exec mosquitto sh -c "chmod 644 /mosquitto/config/passwd"`。
2. `log_dest` 必须 `stdout`；写文件时真正错误藏在挂载文件里，`docker logs` 只剩启动几行。

**验证**：

```powershell
docker logs --tail 20 mosquitto                                   # 应有 Opening ipv4 listen socket on port 1883
docker exec homeassistant python -c "import socket; socket.create_connection(('mosquitto',1883),3); print('tcp ok')"
```

## 11. 烧录要点（SnanerSpeechTools 2.3.0，2026-12-13 成功）

**工程**：`firmware\voice-snr991x\projects\cn-voice-v1\cn-voice-v1.sna`（17 词）。
**注意**：工程必须放在**带 `Code\` 子目录**的位置，否则编译报 `'AppMain' undeclared`
（工具会把 `user_function.c` / `user_header.h` 写成 0 字节）。

| 设置项 | 必须值 |
|---|---|
| 芯片型号 | **`SNR9902VR`**（模板默认是 `SNR9912VR`，选错 → 93% 处 `复位失败`） |
| 声学模型 | **`CN-1.3-V00969`** |
| 发音人 | 选**不带红色 `NEW`** 的授权音色（未授权 → TTS 合成失败 → 固件“哑巴”） |
| 串口 | `UART0` / `9600` / 头 `0xF4 0xF5` / 尾 `0xFB` |

**流程**：设置改型号+模型 → 确定 → `Ctrl+S` 保存 → **生成/编译**（等「一键生成成功」）→ **下载**（等 100%）→ 拔插 USB → 听 **「启动」**。

**回滚限制**：工具**没有**“从设备读取”功能（字符串里没有任何 backup/read-back），
原厂那套「打开/关闭所有灯光」固件**无法恢复**，只能重烧我们自己的工程。

**烧录不依赖底部小开关**（实测它与 BOOT 无关）；运行固件也不实现 VMUP v2 的
`0x95 复位` / `0x97 进升级`（发了无响应）。

## 12. 语音入口：本地 STT + HA Assist（2026-12-13 建立，2026-12-15 STT 换 Qwen3-ASR）

| 项 | 值 |
|---|---|
| STT 容器 | `whisper`（`rhasspy/wyoming-whisper:latest`），端口 **10300**，**后端 Qwen3-ASR**，模型 `rhasspy/qwen3-asr-0.6b-onnx-int4-merged` |
| 启动参数 | `--stt-library qwen3-asr --language zh --initial-prompt "<家名词表>"`（2026-12-15 起；Whisper 的 10–24 s 回退循环、SenseVoice 领域词错多均已否决，见 ROADMAP） |
| 模型缓存 | `./whisper/data`（不入库）；Qwen3 模型约 785 MB 首次下载；旧 Whisper small-int8 / whisper-tiny 缓存已清理（2026-12-15） |
| HA 集成 | 「Wyoming Protocol」→ Host **`whisper`**、Port `10300`；STT 实体仍叫 `stt.faster_whisper`（Wyoming 程序名沿用，后端换 Qwen3 后不变） |
| Assist 管道 | 名称「语音助手」：`language=zh`、`stt_engine=stt.faster_whisper`、`conversation_language=zh-CN`、`prefer_local_intents=true` |
| 默认管道 | 必须把「语音助手」设为 preferred，否则 Assist 用英文旧管道 |
| 暴露实体 | Assist 只看"暴露"的实体；默认 0 个。灯要能在语音里用，需暴露 `light` 域 |
| 文字指令验证 | `POST /api/services/conversation/process?return_response`，body `{"text":"打开书房灯","language":"zh-CN"}` → 回复「书房灯已打开」 |
| 唤醒词 | **「棉花糖」**（`services\pc-voice\config.json`，2026-12-15 起）。sherpa-onnx KWS：词表 `services\pc-voice\models\kws\keywords.txt` 一条 `m ián h u ā t áng :2.0 #0.25 @棉花糖`（改词表必须重启守护进程）；`docker-compose.yml` 的 `--initial-prompt` 也带「棉花糖」 |
| 唤醒后录音 / 声学门限 | 保留 1.0 s 预缓冲供连说；唤醒后最多等 6 s 开口，语音累计 ≥ `MIN_COMMAND_SEC=0.35 s` 才允许用 0.7 s 静音收尾（停一下再说命令也行，2026-12-15），单句最长 5 s；**预缓冲不算命令已开口**。说话门限 = 最近约 6 s 的 30 ms 帧 RMS 的 20 分位 × 3（下限 `SPEECH_RMS_FLOOR=0.004`）；唤醒日志带 `门限` |
| STT 文本清理 / 失败回复 | 识别后 `clean_stt_text` 去标点/emoji/空白再 `strip_wake`；HA 通用兜底回复口播换 `shorten_reply` →「没听懂」（2026-12-15 实测 0.9 s） |
| 现场实测（2026-12-15） | STT：暂停 0.69 s、关/开书房灯 0.42/0.39 s、书房灯现在多亮 0.44 s；唤醒后停一下再说命令成功；静音/噪声出「棉花糖。」被剥空；`voice_check.py` F 段：Clash 7897 ok、`light.*` 32 个全部 available、只读查询有正常回复 |
| 场景口令 | Assist 内置中文意图不认「阅读模式/电影模式/我要睡觉了/放首歌」等 → `custom_sentences/zh-CN/commands.yaml` 注册意图 + `intent_script.yaml` 落到 `script.voice_*` / `button.pc_*`。**热重载**：`conversation.reload` + `intent_script.reload` + `script.reload`；新集成键首次要重启 HA（S24、S26） |
| 开机常驻 | `tools\pc_voice_supervisor.py`：单实例锁 + 崩溃拉起（3 s 起，连续「起来就退」退避到 30 s 封顶）+ 日志 `logs\pc-voice.log`（UTF-8，超 2 MB 轮转 `.1.log`）。自启 = HKCU Run 值 **`SmartHome-PCVoice`** = `"D:\projects\smarthome\services\pc-voice\.venv\Scripts\pythonw.exe" "D:\projects\smarthome\tools\pc_voice_supervisor.py"`（2026-12-14 由系统 3.14 改为 venv，回读校验一致）。装卸：`tools\install_pc_voice_autostart.ps1`（`-StartNow` / `-Remove`）。判在跑看 `py tools\pc_voice_supervisor.py --status`，**别用进程列表**（沙箱过滤）。常驻期间别再手动跑 `satellite.py` 或另开录音（S31） |
| 自检 / 重启 | `py tools\voice_check.py`：A 端口 / B TTS / C KWS 依赖 / E 配置与日志 / **F 家居链路**（Clash 7897 / HA REST / 32 个 `light.*` / 只读查询「书房灯现在多亮」）；`powershell -ExecutionPolicy Bypass -File tools\restart_pc_voice.ps1`：必要时 boot_ha → 停旧卫星 → compose 有变才重建 whisper → 起卫星 → 自检；只重启卫星用 `-SkipWhisper` |

### 12.1 口令目录（2026-12-13，23 个意图逐个实测）

| 说法 | 落到哪 |
|---|---|
| 打开/关闭书房灯 · 打开/关闭次卧灯 · 书房灯调到最亮/最暗 | 内置意图 / `script.voice_light_*` |
| 亮一点 / 暗一点 / 调亮 / 调暗 / 亮一点（书房） | `voice_light_study_step_up` / `_step_down` |
| 暖一点 / 冷一点 | `voice_light_study_warm`（3500 K）/ `_cool`（5000 K） |
| 开氛围灯 / 关氛围灯 | `voice_light_study_ambient_on` / `_off` |
| 阅读模式 / 电影模式 / 游戏模式 / 影音模式 | `voice_light_study_read` / `_movie` / `_game` / `voice_light_movie_all` |
| 我要睡觉了 / 全屋关灯 | `voice_light_goodnight` / `voice_light_all_off` |
| 打开主卧灯 / 关闭主卧灯 | `voice_light_bedroom_on` / `_off` |
| 书房灯现在多亮 / 亮不亮 / 开着吗 / 亮度多少 | `script.voice_light_study_status` → 模板回复（亮度/色温/氛围灯） |
| 放首歌 / 播放音乐 / 来点音乐 / 听歌 | `button.pc_music_play`（网易云热键，见 §12.2） |
| 暂停 / 继续 / 暂停播放 | `button.pc_music_toggle` |
| 下一曲 / 下一首 / 切歌 | `button.pc_music_next` |
| 上一曲 / 上一首 | `button.pc_music_prev` |
| 声音大一点 / 声音小一点 | `button.pc_volume_up` / `button.pc_volume_down` |

> 加口令 = 改 `custom_sentences/zh-CN/commands.yaml`（句式）+ `intent_script.yaml`（动作/回复），
> 复杂动作放 `scripts.yaml`（红线 4：`light.*` 只在那里）。验证一律用 REST 批量打，别靠嘴试。

### 12.2 电脑音乐为什么走网易云热键（2026-12-13 实测）

| 项 | 值 |
|---|---|
| 网易云音乐 | `C:\Program Files\NetEase\CloudMusic\cloudmusic.exe`；**不注册 SMTC 媒体会话**（3.1.42 实测：`media.ps1 status` 里 `cloudmusic-session: 0`）→ 媒体键（VK 179/176/177）对它无效 |
| 全局热键 | 播放/暂停 `Ctrl+Alt+P`、下一首 `Ctrl+Alt+Right`、上一首 `Ctrl+Alt+Left`（网易云自带，设置里要启用） |
| 脚本 | `services\pc-media\media.ps1`（`launch` / `play` / `next` / `prev`，`-Method hotkey\|smtc\|mediakey`）+ 四个薄封装 `music_play.ps1` / `music_toggle.ps1` / `music_next.ps1` / `music_prev.ps1` |
| HA 实体 | HASS.Agent 自定义命令（PowerShell 类型，命令=脚本完整路径，名字 `music_*`）→ `button.pc_music_*`；`intent_script.yaml` 的 4 个意图指向它们 |
| 实测 | 22:43 跑 `music_play.ps1`，正在放的歌变成暂停 = 热键真打到网易云；22:48 REST 打「暂停」「继续」各一次，`button.pc_music_toggle` 的 `last_changed` 更新（两次互相抵消，不改变播放状态） |
| 已知取舍 | 热键是 toggle：「放首歌」在播放时会变暂停；语音只控网易云，B 站/Chrome 视频不受控（`button.pc_media_*` 仍在，可手动按或做自动化） |
