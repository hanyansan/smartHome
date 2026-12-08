# SmartHome 项目规则（Cline 每次会话自动加载）

项目：`d:\projects\smarthome` —— 以 Home Assistant 为中枢，语音模块（ESP8266/ESPHome + SNR991X）
控 32 个小米灯。**文档索引见 `README.md`，踩坑方案见 `docs/SKILLS.md`。**

## 六条红线（违反过，代价很大）

1. **`.ps1` / `.bat` / `.cmd` 只写纯 ASCII**（中文→乱码/语法错，PS 5.1 按 GBK 读无 BOM 文件）。`SKILLS.md` S01
2. **绝不用 `Set-Content` 重写整个 hosts**。只能"确保某几条存在"的幂等编辑：
   备份 → 写 `.tmp-write` → `Move-Item -Force` 原子替换 → 回读校验。`S05`
3. **HA 令牌只放环境变量 `HA_TOKEN`**；`config.json` 保持 `PUT_...` 占位；不写进任何入库文件。`S14`
4. **不要引用 `light.xiaomi_*`**（实体 ID 会变）。稳定层只有 `script.voice_*`。
5. **敏感红线不许 `git add -f`**：`.storage/`、`secrets.yaml`、`key.json`、`*.db`、`logs/`、`sdk/`、`*.bin`。`S10`
6. **PowerShell 变量名不分大小写**：循环变量加前缀（`$hostName`），别用 `$name` 遮蔽外层 `$Name`。`S04`

## 环境事实

- Windows 11 + PowerShell **5.1** + 控制台 **GBK 936** + Python **3.14.4**（`py`）+ Git 2.56.1
- HA `2026.7.4` 在 Docker **bridge** 网络，`8123:8123`（不是 host 网络）
- **Clash Verge（`127.0.0.1:7897`）必须开着**：Docker Desktop 把容器所有出站流量转给它，
  关了 32 个灯全 unavailable，`NO_PROXY` 无效。`S12`
- `homeassistant.local` 依赖 hosts + 代理旁路 `*.local`（`<local>` 不匹配带点域名 → 502）。`S05` `S06`
- Git 走 SSH：`~/.ssh/config` 把 `github.com` 指向 `ssh.github.com:443`（22 不通，HTTPS+GCM 不可用）。`S07`
- 语音设备是双芯片，HA 自动发现为 ESPHome `homeassistantvoice`；触发点是
  `sensor.homeassistantvoice_ha_voice_string` 的状态变化。ESP8266 **只支持 2.4G**。`S16`

## 干活方式

- 改脚本前先静态解析（`Parser::ParseFile`，见 `S02`）；改完**跑一次幂等路径 + 回读校验**才算完成。
- 文档里的每个数字来自命令输出并带日期（`S19`）；同一事实只维护一处，别处写「见 X 节」。
- 不确定就查 `docs/SKILLS.md` 的索引表（S01–S20：编码、hosts、代理、Git、WSL、Docker、令牌、
  小米集成、扫不到设备、清磁盘、串口独占…），别凭记忆猜。
