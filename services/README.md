# services —— PC 侧自研服务

本目录存放运行在电脑（或后续网关硬件）上的小程序，通过串口/MQTT/HTTP 与
Home Assistant 交互。每个子目录都是独立可运行的，互不依赖。

| 子目录 | 状态 | 作用 |
|---|---|---|
| `voice-bridge\` | 已实现（备用） | 语音模块串口 → HA REST / MQTT；路线 S 用，路线 W（ESPHome 直连）优先 |
| `pc-media\` | 未创建 | 后期 P3 才做（先评估 HASS.Agent，见 `docs\ARCHITECTURE.md` §5） |

## 约定

- 每个服务自带 `README.md` 说明启动方式与依赖
- 只依赖 Python 标准库 + 明确列出的小依赖（见各自 `requirements.txt`）
- 敏感凭据一律用环境变量传入（如 `HA_TOKEN`），不写进配置文件
- 日志统一写到本目录，且已在根 `.gitignore` 中排除
