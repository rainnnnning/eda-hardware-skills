# eda-hardware-skills

> 当前版本：**`v1.2.0`**（变更记录见 [`CHANGELOG.md`](CHANGELOG.md)）

面向 **KiCad 10 + 嘉立创 EDA 专业版（`lceda-pro` CLI）+ 嵌入式硬件开发** 的 4 个高内聚实战 Agent Skills，提炼自真实四层板（12V/15A 电源通道 + 5V/5A 同步 Buck + STM32 + ESP32 RF + IMU）从原理图加固、正交布局布线到双 EDA 零 DRC 打板下单的工程闭环。

## 技能一览

| Skill | 职责范围 | 附带参考与零依赖通用脚本 |
| :--- | :--- | :--- |
| **[`hardware-schematic-hardening`](skills/hardware-schematic-hardening/SKILL.md)** | 通用原理图电气加固与可读性规范（EDA 无关）：破除“0-ERC/DRC 幻觉”，覆盖耐压/DC-Bias 降额、Buck 补偿、跨电源域 USB 防倒灌、MCU 启动/复位/跨压域电平兼容、外设 ESD/去 Stub、真实拓扑导线连线（拒绝断头线网表壳子）与双格式网表闭环 | `references/circuit-hardening-matrix.md`<br>`scripts/verify_netlist.py` |
| **[`pcb-floorplan-pdn-layout`](skills/pcb-floorplan-pdn-layout/SKILL.md)** | 改旧板 Step 0 只读尸检、3D 接插矢量与传感器防震、物理单调流与**同网焊盘同行/同列布局**、完整参考地平面、15A 双层并联铜皮与 Buck 紧耦合铁律、**严禁嘉立创自动布线 + Top 横/Bottom 纵正交分层布线** | `references/dcdc-pdn-mechanical.md`<br>`references/fab-jlcpcb-4layer.md` |
| **[`kicad10-automation-gates`](skills/kicad10-automation-gates/SKILL.md)** | `.kicad_pro` 规则前置同步、KiCad 10 SWIG `pcbnew` API 避坑（`Delete` / `SetDoNotAllowZoneFills` / M3 Keepout / `--schematic-parity`）、发板前四重零容忍终验门禁（含正交布线与参考地审计） | `references/kicad10-api-gotchas.md`<br>`scripts/audit_pcb_geometry.py`<br>`scripts/summarize_erc_drc.py` |
| **[`lceda-pro-automation-gates`](skills/lceda-pro-automation-gates/SKILL.md)** | 嘉立创 EDA 专业版（`lceda-pro` CLI）原生 `.eprj3` 自动化、规则前置同步与安装孔 Keepout 放行焊盘、真实拓扑原理图与人工正交布线（禁用立创自动布线）、空间缓存重载、四重零容忍终验门禁（含 90°/酸阱/正交/丝印/最长网络离线审计、BOM/CPL DNP 同步与防爆上下文交接） | `references/lceda-cli-gotchas.md`<br>`references/kicad-to-lceda-migration.md`<br>`scripts/audit_lceda_project.py` |

## 通用审计脚本（纯 Python 3 标准库，零 `pcbnew` 依赖）

```bash
# 1. 核验原理图导出网表（自动识别 KiCad .net 与嘉立创 JLCEDA JSON）：检查值、封装、LCSC/MPN、DNP 与引脚极性
python skills/hardware-schematic-hardening/scripts/verify_netlist.py board.net --refs C1,C4,D2,R8 --show-nets --strict
python skills/hardware-schematic-hardening/scripts/verify_netlist.py lceda_netlist.json --refs C1,C4,D2,R8 --show-nets --strict

# 2. 聚合 KiCad 10 ERC / DRC JSON 报告（支持 --strict 门禁与 Schematic Parity 分组）
python skills/kicad10-automation-gates/scripts/summarize_erc_drc.py erc_report.json --strict
python skills/kicad10-automation-gates/scripts/summarize_erc_drc.py drc_report.json --origin 100,100 --strict

# 3. 审计 .kicad_pcb 物理几何、正交分层（Top=H / Bot=V）与丝印（碎线、非 45°、90°/锐角酸阱、位号错落 F.Fab、参考地走线）
python skills/kicad10-automation-gates/scripts/audit_pcb_geometry.py board.kicad_pcb --gnd-layers In1.Cu,GND --ortho-check --strict

# 4. 离线审计嘉立创 .eprj3 工程（原理图断头线/标签重叠 + PCB 90°/酸阱/丝印/参考地/正交分层/关键网络）
python skills/lceda-pro-automation-gates/scripts/audit_lceda_project.py "path/to/MyProject" --critical-nets BUCK_SW,BUCK_FB --strict
```

## 安装方式

### Antigravity（全局生效）
将 `skills/` 下的 4 个目录复制到全局技能目录：
- **Windows**：`C:\Users\<username>\.gemini\config\skills\`
- **macOS / Linux**：`~/.gemini/config/skills/`

### 项目级安装（适用于支持 `.agents/skills/` 的 Agent）
将 `skills/` 下的 4 个目录复制到项目仓库的 `.agents/skills/` 目录下即可。

## 推荐搭配工具链
- **KiCad 10**（`kicad-cli` + 内置 `pcbnew` Python）
- **嘉立创 EDA 专业版桌面客户端 v4.1.70+**（内置 `lceda-pro` CLI 与本地桥接服务；**严禁启用其内置自动布线**）

## 版本控制规范
- 采用 [Semantic Versioning](https://semver.org/)（`vMAJOR.MINOR.PATCH`）与 Conventional Commits；
- 每次规范或脚本变更均更新 [`CHANGELOG.md`](CHANGELOG.md) 并打 Annotated Tag（如 `v1.1.0`）。
