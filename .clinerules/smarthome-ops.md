# SmartHome 项目规则（Cline 入口）

> **2026-12-13 起，规则的唯一权威是仓库根目录的 `AGENTS.md`**（DSH 每次会话自动加载：
> 七条红线 + 环境事实 + 常用入口 + 维护记录）。
> 本文件**不再维护规则正文**，避免两处漂移（见 `AGENTS.md` 与 `docs/SKILLS.md` 附录 B 的维护约定）。

## 七条红线（摘要，全文与理由见 `AGENTS.md`）

1. `.ps1` / `.bat` / `.cmd` **只写纯 ASCII**（PS 5.1 按 GBK 读无 BOM 文件）→ `SKILLS.md` S01
2. 绝不用 `Set-Content` 重写整个 hosts，只能幂等编辑 + 原子替换 + 回读校验 → `S05`
3. HA 令牌只放环境变量 `HA_TOKEN`，不写进任何入库文件 → `S14`
4. 外部只引用 `script.voice_*`；`light.*` 只允许出现在 `scripts.yaml` 内部
5. 敏感项不许 `git add -f`：`.storage/`、`secrets.yaml`、`key.json`、`*.db`、`logs/`、`sdk/`、`*.bin` → `S10`
6. PowerShell 变量名不分大小写，循环变量加前缀 → `S04`
7. **状态判断只用“有出处的证据”**：沙箱里进程列表被过滤、`ping` 被拒、输入注入无效

## 要查细节时

- 踩坑与排障：`docs/SKILLS.md`（S01–S23）
- 硬数据（实体 ID、IP、帧表、烧录要点）：`docs/REFERENCE.md`
- 阶段与验收：`docs/ROADMAP.md`
