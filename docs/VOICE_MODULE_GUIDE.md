# 语音模块说明书解读与使用指南

> ⚠️ **2026-12-13 状态更新**：实物与说明书那台**不是同一个版本**。
> 实物：配网热点 **`shuangxiangyuyin`**、4 个实体（无音量按钮、无 `HA Voice String`）、
> 芯片 **SNR9902VR**，已换烧 **17 条命令**。**当前事实见 `docs/REFERENCE.md` §3/§7/§11**；
> 本文保留说明书解读与操作流程的历史价值，凡涉及“6 个按钮 / `HA Voice String` / `shengkong`”的描述按上述文档修正。

> 依据：`firmware\voice-snr991x\docs\厂商说明书-中文声控.pdf`（7 页，全是截图），
> 已用 `tools\pdf_extract.py` 把文字层和 33 张截图导出到 `docs\voice-manual\`。

## 1. 这台设备到底是什么

说明书里没有写型号，但从截图能确定它是**双芯片**结构，而且和本仓库的固件工程是配套的：

| 层 | 证据 | 作用 |
|---|---|---|
| **Wi-Fi 层：ESP8266 跑 ESPHome** | HA 设备页显示 `d1_mini` / 制造商 `Espressif` / 固件 `2026.3.3` / MAC `A4:CF:12:C6:A0:4E`，集成名 `homeassistantvoice` | 联网、被 HA 自动发现、把识别结果变成 HA 实体 |
| **语音层：SNR991X 离线识别芯片** | `projects\cn\cn.sna` + `Firmware_2.0.0.bin` + SDK `ALG_PRO_V2.3.18` | 离线唤醒 + 命令词，UART 输出 |
| **配置层：SnanerSpeechTools 上位机** | PDF 第 4 页"打开程序后右上角选择对应的端口" | 改唤醒词、命令词，重新烧录 |

**关键结论：这台设备不需要我们的 Python 桥就能进 HA。** 它通过 ESPHome 原生集成
直连，识别结果以"实体状态变化"的形式出现在 HA 里（详见下节），
所以那条串口桥（`services\voice-bridge\`）已经从"唯一方案"降为"备用"，
并在 2026-12-13 的清理里删除了；需要抓帧时仍用 `tools\vmup_monitor.py`。

## 2. 设备在 HA 里长什么样

PDF 第 3/6 页截图（`docs\voice-manual\page03_img05.png`、`page06_img01.png`）：

```text
设备: Homeassistantvoice  (ESPHome, d1_mini, 2026.3.3, A4:CF:12:C6:A0:4E)
├─ 控制（按钮，按下即触发）
│   ├─ Full volume       ← 最大音量
│   ├─ Lowest volume     ← 最小音量
│   ├─ Volume up / Volume down
│   ├─ Send Reminder / Send Warning
└─ 传感器
    └─ HA Voice String   ← ★ 每说一句口令，这个值就变
```

说明书原话："每次声控的时候这个值会变动。根据这个值设置自动化。"
所以**语音命令 = `HA Voice String` 的状态变化**，自动化里用
「触发条件 → 实体 → 状态 → 状态发生变化」+ 条件判断具体值。

> 值长什么样（是 `11`、`最大亮度` 还是别的字符串）**必须实测**，
> 见第 5 节。在拿到真实值之前不要瞎猜着写自动化。

## 3. 首次使用步骤（照说明书）

1. **通电**：USB 插头给音箱供电（PDF 第 2 页）。
2. **配网**：手机 Wi-Fi 搜设备热点并连接 —— **本项目这台是 `shuangxiangyuyin`**
   （说明书那版写 `shengkong` 开头，是另一个型号）；没出现就等 30 秒、关开 Wi-Fi 再搜。
3. **选家里 Wi-Fi**：在弹出的页面里选**和 HA 同一个路由器**的 2.4G Wi-Fi 并输入密码
   （ESP8266 不支持 5G）。
4. 连上后该热点会消失 —— 这就是成功了。
5. **进 HA 添加**：设置 → 设备与服务 → 应该会出现"已发现"的 `homeassistantvoice`
   → 点「添加」→ 创建 `Homeassistantvoice` 设备 → 「跳过并完成」
   （PDF 第 3 页完整截图）。
6. 默认唤醒词是 **「小肚小肚」**（另有 `小肚你好`、`肚肚你好`），唤醒后回一句
   "你好，我是小肚 / 有什么可以帮助您的吗？"。

## 4. 说哪些话有用

默认口令表来自厂商固件（不是本仓库固件）。已知可用的 6 个：

| 口令 | HA 里的表现 |
|---|---|
| 最大音量 / 最小音量 / 增大音量 / 减小音量 | `button.*_full_volume` 等被按下，**同时** `HA Voice String` 变化 |
| 提醒事项（Send Reminder）、警告（Send Warning） | 对应按钮 |

要控制灯（"最大亮度/最小亮度"）需要**两条路之一**：

- **路线 W**（推荐，先做）：不改固件，直接根据 `HA Voice String` 的值做 HA 自动化
  —— 前提是固件里已经有对应口令。若没有，只能走路线 S。
- **路线 S**：用 `projects\cn` 工程重新生成固件烧进去，加入"最大亮度/最小亮度"等
  12 条命令（`projects\cn\Code\command-word.c` 已写好命令 ID 和 UART 帧发送逻辑）。

## 5. 怎么"学习"设备真正发出的值（设备到手后第一件事）

```powershell
# 1) HA 里建长期令牌：用户 → 安全 → 长期访问令牌
setx HA_TOKEN "eyJ..."
# 2) 重新打开终端后，盯住语音相关实体的变化
py d:\projects\smarthome\tools\ha_state_watch.py --match voice
#    也可以放宽：--match "sensor\.|button\."
```

然后对着音箱说「小肚小肚」→「最大音量」，终端会打印：

```text
21:58:03  sensor.homeassistantvoice_ha_voice_string
    旧值: '未知'
    新值: '最大音量'
```

把每条口令对应的值抄进 `docs\REFERENCE.md` 第 7 节「实测记录」表，再用它写自动化。

## 6. 拿到值之后：接上我们的稳定层脚本

`homeassistant\config\scripts.yaml` 里已经有 `script.voice_light_*`，自动化只调脚本，
不直接碰小米实体。完整 YAML 只维护一份，在 `homeassistant\config\automations.yaml`
（`alias: 语音口令 -> 动作`），取值映射见 `docs\REFERENCE.md` §7：

```text
（完整示例见 homeassistant\config\automations.yaml，这里不再重复维护一份）
要点三条：
  1. trigger = sensor.homeassistantvoice_ha_voice_string 的 state 变化
  2. action 只调 script.voice_light_*，不直接碰 light.* 小米实体
  3. 未匹配的值走 system_log.write，方便后续补口令
```

写自动化时优先匹配**书房**（装置就在书房），例如 `'书房' in say` → `script.voice_light_study_on`；
"开灯/关灯"这种模糊说法留给客厅小米助手，避免两个助手抢同一件事。

写成实体 ID 而不是值 ID，是因为 ESPHome 的 sensor 名称来自设备名
（`sensor.homeassistantvoice_ha_voice_string`），如果你加了区域或改了名，
用 HA 开发者工具 → 状态 里搜 `ha_voice_string` 复制真实 ID。

## 7. 改唤醒词 / 命令词并烧录（路线 S）

1. **上位机不用装**：完整开发平台已经解压在 `sdk\SnanerSpeechTools\`，第 3 步直接双击运行即可。
   厂商说明书给的下载地址 `http://jiafangxiaobai.com:8321/cnsoundsoftware.rar` 只当备份来源；
   2026-12-08 已删除当初下载的两个原始压缩包（657 MB `中文语音识别开发.rar` +
   281 MB `新纳捷科技语音识别开发平台V2.3.0.7z`，共 938 MB）——逐路径比对确认解压内容与
   `sdk\` 一致，且磁盘上的 `vr.bin` 比包内新，留着没有意义。
2. **把音箱底部的小开关向右拨**（PDF 第 5 页："右拨动再烧录"）→ 进入烧录模式，
   否则会报烧录失败。
3. 打开 `sdk\SnanerSpeechTools\snaner-app.exe`，右上角**选对应的串口号**
   （这就是你现在能看到的 COM 口；`py tools\...` 或用设备管理器确认）。
4. 唤醒词/命令词表格里双击即可改，改完保存并烧录。
5. 烧完把开关拨回左边，重新上电。

> 注意：`projects\cn\cn.sna` 是工程文件，**用 GUI 打开它**才有本项目当前的
> 唤醒词（巴乐巴乐 / 冬瓜冬瓜）和 12 条命令；直接烧 `Firmware_2.0.0.bin`
> 是 2026-06-07 编译的旧产物，两者可能不一致，重新生成后再烧。

## 8. 两条路线的取舍

| 维度 | 路线 W（ESPHome，不改固件） | 路线 S（改固件 + 串口/桥） |
|---|---|---|
| 需要写代码 | 只写 HA 自动化 | 要改 C、编译、烧录 |
| 需要 PC 常开 | 不需要（但 HA 在 PC 上时一样要开） | 串口版需要 |
| 口令能不能自定义 | 只能用语件里已有的 | 想加什么加什么 |
| 风险 | 极低 | 烧砖/开关忘拨回/工程与固件不一致 |
| 建议 | **先走这条，把灯控跑通** | 等 W 满足不了（缺口令）再上 |

> **2026-12-08 场景修正**：用户是"回家开电脑 → 在书房用这个装置"，而 HA 就跑在这台 PC 上，
> 所以两条路线其实**都要求 PC 开着**（详见 `docs\ARCHITECTURE.md` 第 4.1 节）。
> "PC 可关"这条 W 的优势在本项目里基本无效，选型只看**口令能不能自定义**：
> 想要"书房""调到一半亮"这类说法，最终大概率还是要走路线 S。

## 9. 还没弄清的问题

统一维护在 `docs\ARCHITECTURE.md` 第 8 节「待验证」表（`HA Voice String` 取值格式、固件是否含
亮度类口令、串口是否输出 VMUP 帧、设备放哪、脚本粒度、断网是否可用），这里不再重复。
验证命令：学值见 `docs\REFERENCE.md` §7，抓帧见 §11（`py tools\vmup_monitor.py --port COM6 --raw`）。

## 10. 找不到设备 / 配不上网怎么办

配网成功的标志是设备热点消失 + 音箱播报开机语（新固件是「启动」）。如果之后局域网里**扫不到它**，
按顺序排查（命令都是现成的）：

```powershell
# 1. 扫网段，看 6053（ESPHome API）在不在
py tools\port_scan.py --discover 192.168.31 -t 0.4
# 2. 换 mDNS 思路
py tools\lan_find_esphome.py
```

| 现象 | 最可能的原因 | 处理 |
|---|---|---|
| 扫不到 6053，也没有 Espressif 的 MAC | 音箱连的是**另一个网络**（手机热点 / 另一台路由器 / 5G 专用 SSID） | ESP8266 只支持 **2.4G**；重新配网，选与 HA 同一台路由器的 2.4G SSID |
| 设备热点又出现了（本机是 `shuangxiangyuyin`） | Wi-Fi 密码错 / 连不上，设备自动回到配网模式 | 重配，注意大小写和 2.4G |
| 路由器客户端列表里能看到它，但 PC 扫不到 | 路由器开了 **AP 隔离 / 访客网络**，或设备在 IoT VLAN | 关掉隔离，把音箱和 PC 放同一网段 |
| 有 6053 但没有 8123 | 这是正常的 | HA 还没启动，先把 HA 起起来 |

**注意**：2026-12-08 实测这台音箱**不在** `192.168.31.0/24`（18 台在线设备里没有它），
记录见 `docs\REFERENCE.md` 第 6 节。
