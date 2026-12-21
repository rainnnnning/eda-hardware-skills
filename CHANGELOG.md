# Changelog

All notable changes to `eda-hardware-skills` are documented in this file.
This project follows [Semantic Versioning](https://semver.org/) and [Conventional Commits](https://www.conventionalcommits.org/).

## [1.2.0] - 2026-12-21

### Added
- **立创 EDA 四重零容忍门禁与离线几何审计全面对标 KiCad**（保留 `kicad10-automation-gates` 双轨并行）：
  - `skills/lceda-pro-automation-gates/SKILL.md` 吸收整合 `kicad10-automation-gates` 的通用高价值方法论：布线/铺铜前**规则前置同步**（过孔内/外径、铜皮间距 $\ge$ 最高电压网络类、阻焊桥与丝印字高下限）、**安装孔 Keepout 放行焊盘红线**、**四重零容忍终验门禁**（原理图 DRC/网表/可读性 + PCB 0-DRC/0 飞线 + 离线物理几何/正交/丝印全清零 + 3D/BOM/CPL/README 实盘同步）以及**长任务防爆上下文交接机制**。
  - `skills/lceda-pro-automation-gates/scripts/audit_lceda_project.py` 移植整合原 `audit_pcb_geometry.py` 全部几何卫生检查：新增 **90° 拐角检测**、**锐角酸阱（`<88°`）检测**、**过孔规格汇总**、**位号丝印层与最小字高核查（`--min-silk-mm`）**、**关键网络明细审计（`--critical-nets`）** 与 **Top N 最长走线统计（`--top-nets`）**。

## [1.1.0] - 2026-12-21

### Added
- **PCB 正交分层与布局对齐规范** (`pcb-floorplan-pdn-layout`):
  - 明确**严禁使用嘉立创 EDA 内置自动布线器**，改由手工精密布线或带实时碰撞检测的确定性正交算法完成。
  - 要求布局阶段优先对齐同一网络的互联焊盘到**同一水平行或同一垂直列**，从源头消除跨板对角长线。
  - 强制信号层**正交分层走线**（默认 Top 层横向、Bottom 层纵向；显式限定 Buck 高频核心回路与大电流铜皮的同层例外边界）。
  - 强化地平面完整性护栏（参考地层 0 走线、防止过孔反焊盘连成割裂槽、清理孤立碎地）。
- **原理图可读性与拓扑红线** (`hardware-schematic-hardening`, `lceda-pro-automation-gates`):
  - 要求模块内按左→右能量/信号流合理摆放与旋转器件并以真实导线连通回路，使用标准电源/地符号与分块框线，严禁输出“器件等距阵列 + 每脚短断头线贴标签”的网表壳子，并要求网络标签 0 重叠。
  - 增加导出生产文件时 **BOM 与 CPL 同步剔除 DNP 器件**的核查门禁。
- **自动化审计脚本升级**:
  - `skills/kicad10-automation-gates/scripts/audit_pcb_geometry.py` 新增 `--ortho-check` / `--top-dir` / `--bot-dir` / `--ortho-min-mm` / `--ortho-exclude`，自动审计每层横/纵/45°走线分布并拦截跨轴违规。
  - 新增 `skills/lceda-pro-automation-gates/scripts/audit_lceda_project.py`（纯 Python 3 标准库离线审计 `.eprj3` 工程），可自动检出原理图“断头线网表壳子”、网络标签重叠、参考地层违规走线及 Top/Bottom 正交走线违规。

### Changed
- 修正 `lceda-pro-automation-gates`（`SKILL.md`、`references/lceda-cli-gotchas.md`、`references/kicad-to-lceda-migration.md`）中原先鼓励“单脚短引线 + 组级网络名”的旧写法，改为优先模块内真实多段导线直连。
- 更新 `README.md` 技能说明、审计脚本命令与版本管理说明。

## [1.0.0] - 2026-12-16

### Added
- 初始发布 4 个核心硬件工程 Agent Skills：
  - `hardware-schematic-hardening`（EDA 无关原理图电气加固与 KiCad/JLCEDA 双格式 `verify_netlist.py`）
  - `pcb-floorplan-pdn-layout`（物理流布局、3D 机械朝向、15A PDN 与 Buck 开关电源布局）
  - `kicad10-automation-gates`（KiCad 10 `.kicad_pro` 规则前置同步、SWIG 避坑与 `audit_pcb_geometry.py` / `summarize_erc_drc.py`）
  - `lceda-pro-automation-gates`（`lceda-pro` CLI 自动化、KiCad→立创原生复刻与零 DRC 门禁）
