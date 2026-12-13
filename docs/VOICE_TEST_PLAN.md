# 语音控制小米灯 测试方案

> ⚠️ **2026-12-13 状态更新（W1–W5 已按新事实修正过一轮，仍有历史残留）**：
> - 配网热点是 **`shuangxiangyuyin`**，不是 `shengkong`
> - HA **不会**出现“已发现”卡片（Docker bridge 收不到 mDNS）→ 必须**手动**添加 ESPHome + 填 IP
> - 触发值是 **UART 帧**（`F4 F5 0D FB` 这种），不是中文口令
> - 现在有 **17 条命令**，映射表见 `docs/REFERENCE.md` §7；自动化名 `voice_string_to_actions`
> - 烧录流程见 `docs/REFERENCE.md` §11 + `docs/SKILLS.md` S21/S22
>
> W1–W5 的**步骤骨架**仍可用，具体实体名/取值/自动化示例以 REFERENCE 为准。

设备原理与说明书要点见 `docs/VOICE_MODULE_GUIDE.md`。本文只讲**怎么一步步验证**。

- **路线 W（首选）**：设备自带 Wi-Fi/ESPHome → HA，不用 PC 桥、不用串口
- **路线 S（备用）**：串口 → `services\voice-bridge` → HA，需要改固件/接串口

## 路线 W（首选）

### W0. 前置

| 项 | 检查方式 | 期望 |
|---|---|---|
| HA 能启动 | `powershell -ExecutionPolicy Bypass -File tools\boot_ha.ps1`（自动起 Clash + Docker + 容器） | `http://localhost:8123` 打开 |
| HA 版本 | 容器内 `.HA_VERSION` | **`2026.12.1`**（2026-12-13 实测；旧记录写的 2026.7.4 已过期） |
| 灯在线 | 概览里看客厅灯 | 不是 `unavailable` |
| 长期令牌 | HA → 用户 → 安全 → 长期访问令牌 | ✅ 已 `setx HA_TOKEN "..."`（2026-12-08 验证：probe 拿到 32 个灯） |
| Python | `py --version` | 3.14.x |

> 2026-12-08 现状：HA 已跑通，小米集成重新登录后 32 个灯全部注册
> （清单见 `docs\REFERENCE.md` §2）。启动链路与 Clash 依赖见 `REFERENCE.md` §1.3 / §1.4。

### W1. 上电 + 配网（设备侧，不需要电脑）

1. USB 给音箱供电
2. 手机连设备热点（**本机实测是 `shuangxiangyuyin`**；说明书旧版写的是 `shengkong` 开头）
3. 选和 HA 同一路由器的 **2.4G** Wi-Fi，输密码
4. 该热点消失 = 配网成功
5. 底部小开关要保持在**左侧**（右侧是烧录模式）

### W2. HA 里添加设备

设置 → 设备与服务 → 「已发现」应有 `homeassistantvoice`（ESPHome）→ 添加 →
设备名 `Homeassistantvoice` → 跳过并完成。

期望看到：
- 控制：Full volume / Lowest volume / Volume up / Volume down / Send Reminder / Send Warning
- 传感器：`HA Voice String`

若没被发现：确认设备与 HA 在同一网段；HA 的 ESPHome 集成是否已安装；路由器是否开了 AP 隔离。

### W3. 学真实取值（关键一步）

```powershell
py d:\projects\smarthome\tools\ha_state_watch.py --match voice
```

然后依次说「小肚小肚」→ 各条口令，记录终端打印的新值，例如：

```text
21:58:03  sensor.homeassistantvoice_ha_voice_string
    旧值: '未知'
    新值: '最大音量'
```

把每条口令的取值抄进 `docs\REFERENCE.md`。
**先确认固件里有没有"亮度"类口令**——没有就走 S6 改固件。

### W4. 写自动化 → 调稳定层脚本

用 W3 得到的真实值写（示例，值以实测为准）：

```yaml
- id: voice_string_to_lights
  alias: 语音口令 → 灯光脚本
  trigger:
    - platform: state
      entity_id: sensor.homeassistantvoice_ha_voice_string
  action:
    - variables:
        say: "{{ trigger.to_state.state | default('') }}"
    - choose:
        - conditions: "{{ '最大亮度' in say }}"
          sequence:
            - action: script.turn_on
              target: { entity_id: script.voice_light_all_bright }
        - conditions: "{{ '最小亮度' in say }}"
          sequence:
            - action: script.turn_on
              target: { entity_id: script.voice_light_all_dim }
      default:
        - action: system_log.write
          data: { message: "未映射语音值：{{ say }}", level: info }
```

期望：说"最大亮度"，客厅灯变 100%。此时**不需要任何 Python 程序在跑**。

### W5. 反向验证（确认不是巧合）

1. 把音箱拔电，再说口令 → 灯不应变化（证明不依赖其他触发）
2. 在 HA「日志」里应只有这一次自动化触发记录
3. 断开外网（只留局域网）再说一次 → 若仍可用，说明是纯本地识别（理想状态）

## 路线 S（备用：串口 + PC 桥）

只有两种情况需要走这里：① 固件里没有想要的"亮度"口令；② 想自己控制口令表。
需要先做 S6 改固件烧录，再按 S0–S5 验证。

### S0. 前提检查

| 项 | 检查方式 | 期望 |
|---|---|---|
| 串口驱动 | 设备管理器 → 端口 | 出现 `COMx USB Serial Device` |
| pyserial | `py -c "import serial; print(serial.VERSION)"` | 3.5 |
| 串口没被占用 | `py tools\vmup_monitor.py --list-ports` 能列出 | 能列出（打开失败=被占用） |

> 2026-12-08 实测：本机 `COM4` 存在但被别的程序占用（`Access is denied`），
> 语音设备当时并未连接。烧录/抓包前先关掉所有串口工具的独占句柄。

### S1. 设置 HA_TOKEN 并验证执行链路（不需要硬件）

✅ **2026-12-08 23:54 已完成**：`setx HA_TOKEN "..."` 写进**用户级**环境变量（183 字符 JWT），
`py bridge.py --probe` 输出 **`共 32 个 light 实体`**、exit 0（验收输出存档 `logs\probe-32lights.txt`）。
`config.json` 里的 `ha.token` 仍是占位符 `PUT_...`，真令牌只活在环境变量里 —— **保持这样，别写回文件**
（`bridge.py` 优先读 `HA_TOKEN`，占位符会被它拦下并提示）。

```powershell
setx HA_TOKEN "eyJ..."          # 建令牌后执行一次，重开终端生效
cd d:\projects\smarthome\services\voice-bridge
py bridge.py --probe                    # 应列出 32 个 light 实体
py bridge.py --selftest 11 --dry-run    # 只打印动作
py bridge.py --selftest 11              # 真调用 script.voice_light_all_bright
```

> **中文乱码**：`run-bridge.bat` 里已有 `chcp 65001`，双击它启动显示正常；
> 若直接在 GBK 控制台敲 `py bridge.py`，先 `$env:PYTHONIOENCODING = 'utf-8'`（PowerShell）
> 或 `set PYTHONIOENCODING=utf-8`（cmd），否则中文会变成 `鍏?32 涓?` 这种乱码。

若 `script.voice_light_all_bright` 返回 404：HA 还没加载新 `scripts.yaml`
→ 开发者工具 → YAML → 重新加载脚本。

### S2. 确认要控制哪些灯

```powershell
py bridge.py --probe | Select-String "leishi"
```

4 个雷士设备对应 8 个 `light.*`（主灯 + 氛围灯）。确认哪一个是客厅主灯，
把 ID 记进 `docs\REFERENCE.md`；只想测一盏时，把 `config.json` 里 11/12 改成直接的
`light.turn_on` + `entity_id`。

### S3. 抓包确认模块真的在发帧

```powershell
py d:\projects\smarthome\tools\vmup_monitor.py --list-ports
py d:\projects\smarthome\tools\vmup_monitor.py --port COM4 --raw
```

说唤醒词 + 口令，期望：

```text
22:31:07.412 帧 #1: F4 F5 0B FB   payload=F5 0B  cmd_id=11 (0x0B)
```

拿到 `F4 06 0B FB` 也正常（SDK 现存生成代码用这个），桥两种都兼容。

| 现象 | 可能原因 | 处理 |
|---|---|---|
| 一个字节都没有 | 串口不是数据口 / 波特率不对 | 试 `--baud 115200` |
| `Access is denied` | 其它程序占用串口 | 关掉串口助手/GUI/IDE 串口插件 |
| 只有上电时一帧 `F4 06 FF FB` | 进入休眠的提示帧 | 正常，FF 是占位 cmd_id |
| 只播报不识别 | 模型/命令词没烧对 | 按 S6 重新生成烧录 |

### S4. 端到端

```powershell
cd d:\projects\smarthome\services\voice-bridge
$env:HA_TOKEN="..."; py bridge.py --port COM4
```

说「最大亮度」，期望：

```text
收到 cmd_id=11 (最大亮度) 帧[F4 F5 0B FB]
HA script.turn_on -> HTTP 200
```

### S5. 收尾

- 停止桥接后串口才释放，烧录固件前必须先关桥
- 桥不要设开机自启，等 P2 需要时再做计划任务
- 令牌泄露立即在 HA 里删除该长期令牌

### S6. 改固件（加口令）

烧录的完整操作步骤（拨开关、选串口、改命令词表、烧完拨回）只在
`docs\VOICE_MODULE_GUIDE.md` 第 7 节维护，这里不复制一份，避免两处漂移。
要点只有三条：**开关右拨进烧录模式**、**用 `cn.sna` 工程而不是直接烧旧 `Firmware_2.0.0.bin`**、
**烧完拨回左档并重新上电**。
