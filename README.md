# eda-hardware-skills

面向 **KiCad 10 + 嘉立创 EDA 专业版（`lceda-pro` CLI）+ 嵌入式硬件开发** 的 4 个高内聚实战 Agent Skills，提炼自真实四层板（12V/15A 电源通道 + 5V/5A 同步 Buck + STM32 + ESP32 RF + IMU）从原理图加固、布局重构到双 EDA 零 DRC 打板下单的工程闭环。

## 技能一览

| Skill | 职责范围 | 附带参考与零依赖通用脚本 |
| :--- | :--- | :--- |
| **[`hardware-schematic-hardening`](skills/hardware-schematic-hardening/SKILL.md)** | 通用原理图电气加固（EDA 无关）：破除“0-ERC/DRC 幻觉”，覆盖耐压/DC-Bias 降额、Buck 补偿、跨电源域 USB 防倒灌、MCU 启动/复位/跨压域电平兼容、外设 ESD/去 Stub、极性/直插弯插形态核验与双格式网表闭环 | `references/circuit-hardening-matrix.md`<br>`scripts/verify_netlist.py` |
| **[`pcb-floorplan-pdn-layout`](skills/pcb-floorplan-pdn-layout/SKILL.md)** | 改旧板 Step 0 只读尸检、3D 接插矢量与传感器防震、物理单调流布局、15A 双层并联铜皮与 Buck 紧耦合铁律、关键区锁定 + `fastroute` 分层混合布线 | `references/dcdc-pdn-mechanical.md`<br>`references/fab-jlcpcb-4layer.md` |
| **[`kicad10-automation-gates`](skills/kicad10-automation-gates/SKILL.md)** | `.kicad_pro` 规则前置同步、KiCad 10 SWIG `pcbnew` API 避坑（`Delete` / `SetDoNotAllowZoneFills` / M3 Keepout / `--schematic-parity`）、发板前四重零容忍终验门禁与防爆上下文交接 | `references/kicad10-api-gotchas.md`<br>`scripts/audit_pcb_geometry.py`<br>`scripts/summarize_erc_drc.py` |
| **[`lceda-pro-automation-gates`](skills/lceda-pro-automation-gates/SKILL.md)** | 嘉立创 EDA 专业版（`lceda-pro` CLI）原生 `.eprj3` 自动化、KiCad→立创原生复刻规避 `-27` 报错、器件直插/弯插形态与极性 `PIN_REMAP` 预检、批量布局后空间缓存重载清假飞线/假覆铜错、4 层规则与 BOM 反向过滤门禁 | `references/lceda-cli-gotchas.md`<br>`references/kicad-to-lceda-migration.md` |

## 通用审计脚本（纯 Python 3 标准库，零 `pcbnew` 依赖）

```bash
# 1. 核验原理图导出网表（自动识别 KiCad .net 与嘉立创 JLCEDA JSON）：检查值、封装、LCSC/MPN、DNP 与引脚极性
python skills/hardware-schematic-hardening/scripts/verify_netlist.py board.net --refs C1,C4,D2,R8 --show-nets --strict
python skills/hardware-schematic-hardening/scripts/verify_netlist.py lceda_netlist.json --refs C1,C4,D2,R8 --show-nets --strict

# 2. 聚合 KiCad 10 ERC / DRC JSON 报告（支持 --strict 门禁与 Schematic Parity 分组）
python skills/kicad10-automation-gates/scripts/summarize_erc_drc.py erc_report.json --strict
python skills/kicad10-automation-gates/scripts/summarize_erc_drc.py drc_report.json --origin 100,100 --strict

# 3. 审计 .kicad_pcb 物理几何与丝印（碎线、非 45°、90°/锐角酸阱、位号错落 F.Fab、参考地走线）
python skills/kicad10-automation-gates/scripts/audit_pcb_geometry.py board.kicad_pcb --gnd-layers In1.Cu,GND --strict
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
- **嘉立创 EDA 专业版桌面客户端 v4.1.70+**（内置 `lceda-pro` CLI 与本地桥接服务）
- **[FastRoute](https://github.com/parisxmas/fastroute)**（Rust 原生 Specctra DSN/SES 路由器，用于 Tier 2 通用数字总线自动布线）
