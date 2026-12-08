# firmware —— 嵌入式固件工程

本目录存放所有跑在**设备端**的固件工程，与 HA/PC 侧代码严格分离。

## 当前结构（2026-12-08 已迁移完成）

```text
firmware\
└─ voice-snr991x\           # ✅ 原 D:\projects\smarthome\语音识别
    ├─ projects\cn\         # ← 原 cn\ ：cn.sna + Code\*.c + Firmware_2.0.0.bin
    ├─ sdk\                 # ← 原 开发平台软件\ ：SnanerSpeechTools + SDK + 工具链（不入库）
    ├─ docs\                # 厂商说明书 PDF
    ├─ README.md            # 工程说明
    ├─ key.json             # 敏感（已 gitignore，需轮换）
    └─ 中文语音识别开发.rar  # 688 MB 历史包（已 gitignore，建议移出磁盘）
```

迁移已验证：
1. `cn.sna` 内部**没有绝对路径**（全文检索 `开发平台软件`/`sdk`/`C:\` 均为 0 次），
   所以重命名父子目录不会破坏工程
2. `sdk\SnanerSpeechTools\snaner-app.exe`（21 MB，上位机 GUI）与
   `sdk\SnanerSpeechTools\src-tauri\sdk\snaner-app.exe`（11 MB，随 SDK 分发）都在
3. 烧录/升级工具：`sdk\SnanerSpeechTools\src-tauri\sdk\UPDATE TOOL.exe`

> 如果 GUI 提示"找不到上次打开的工程"，用「文件 → 打开」选
> `firmware\voice-snr991x\projects\cn\cn.sna` 即可（最近列表里存的是旧路径）。

## 为什么用 ASCII 目录名

Snaner 的 `makefile` / `build.bat` 会把路径拼进 GCC 命令行，Windows 下中文路径
（GBK/UTF-8 不一致）容易导致找不到源文件。现有中文路径能编译属于偶然。

