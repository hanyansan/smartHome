# 语音模块 → Home Assistant 桥（voice-bridge）

> ⚠️ **2026-12-08 状态变更**：语音设备（ESP8266+ESPHome 双芯片）已经内置
> ESPHome 直连 HA，识别结果会以 `sensor.*_ha_voice_string` 状态变化的形式到达
> HA，**不需要这个桥**。本程序现在是"路线 S（串口方案）"的备用/调试工具，
> 只在两种情况下用：① 想自己控制口令表并让 PC 参与；② 需要抓串口做逆向验证。
> 首选方案见 `docs\VOICE_MODULE_GUIDE.md`。

把 SNR991X 语音模块从串口发出的命令帧，翻译成 Home Assistant 的服务调用。


## 已验证的事实（来自工程与 SDK，非猜测）

| 项 | 值 | 来源 |
|---|---|---|
| 芯片 | SNR9912VR / 固件 CI1302 | `cn/cn.sna`、`firmware/config.ini` |
| 串口 | UART0，9600 8N1 | `cn/cn.sna` → `uart_config`、`user_config.h` |
| 帧格式 | `F4 F5 <cmd_id> FB`（工程配置）<br>`F4 06 <cmd_id> FB`（SDK 现存生成代码） | `cn.sna`、`init/system_hook.c` |
| 帧头/帧尾 | `0xF4` / `0xFB`，无校验、单字节 cmd_id | `voice_module_uart_protocol.h` |
| 命令 ID | 1 巴乐巴乐、2 冬瓜冬瓜、3 播放音乐、4 停止播放、5 上一曲、6 音量+、7 音量-、8 最大音量、9 中等音量、10 最小音量、11 最大亮度、12 最小亮度 | `cn/Code/command-word.c`、`cn.sna` |

帧格式最终以 `tools/vmup_monitor.py` 实机抓包为准；解析器对两种格式都兼容。

## 安装

```powershell
cd d:\projects\smarthome\services\voice-bridge
py -m pip install -r requirements.txt
```

只跑 REST 后端时 `paho-mqtt` 可以不装。

## 配置

`config.json`：
- `serial.port`：串口号（`py bridge.py --list-ports` 查）
- `runtime.backend`：`rest`（默认，直连 HA）或 `mqtt`
- `runtime.dry_run`：`true` 时只打印，不真的控制设备
- `ha.base_url` / `ha.token`：令牌建议用环境变量 `HA_TOKEN` 覆盖，不要写进文件
- `mapping`：cmd_id → 动作列表，动作是 HA 服务调用 `{domain, service, data}`

## 常用命令

```powershell
py bridge.py --list-ports              # 列出串口
py bridge.py --probe                   # 列出 HA 里所有 light 实体
py bridge.py --selftest 11 --dry-run   # 模拟收到 cmd_id=11，只打印
py bridge.py --selftest 11             # 模拟收到 cmd_id=11，真调用 HA
py bridge.py --port COM4               # 正常监听串口
py bridge.py --backend mqtt            # 发布到 MQTT（P2）
```

或双击 `run-bridge.bat`（会自动 `chcp 65001` 并按需装依赖）。

## 设计要点

- **只调 `script.*`**：`config.json` 里 11/12 指向 `script.voice_light_all_bright/dim`，
  这些脚本定义在 `homeassistant/config/scripts.yaml`，内部才引用小米实体。
  这样 Xiaomi 集成升级导致 entity_id 变化时，只需要改 scripts.yaml。
- **去重**：同一 cmd_id 在 `dedupe_ms`（默认 800ms）内重复出现只执行一次，
  防止模块重发或串口噪声导致灯闪。
- **异常不退出**：HA 暂时不可用时只记日志，下一条命令继续尝试。
