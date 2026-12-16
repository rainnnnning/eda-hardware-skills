---
name: hardware-schematic-hardening
description: 通用原理图电气加固、防坑审校与网表闭环（EDA 无关）。用于设计或审查 KiCad、嘉立创 EDA 专业版、Altium 或 PDF 原理图、评估耐压/DC-Bias 降额、处理跨电源域防倒灌、核对 MCU 启动/复位/电平兼容、补齐外设 ESD/去 Stub/测试点、核对 Buck 补偿与器件形态极性，或修改原理图后执行 ERC/DRC 与网表闭环核验。
---

# 通用原理图电气加固与网表闭环

> **核心锚点**：破除 **0-ERC / 0-DRC 幻觉**——工具规则检查仅能发现引脚电气类型或悬空错，无法发现耐压无余量、MLCC 偏置坍塌、USB 倒灌、跨压域电平不兼容、直插误选弯插或极性脚号反置。各 EDA 工具专属命令行与 API 避坑交由对应执行层 Skill（KiCad 见 `kicad10-automation-gates`，嘉立创 EDA 专业版见 `lceda-pro-automation-gates`）。

## Step 0（仅改旧板/审校分支；全新画板跳过）

执行**只读尸检**获取事实后再改图：
1. 读取核心电源/驱动/MCU 数据手册的引脚定义、绝对最大额定值、启动/复位要求与输入/输出电容及环路补偿表。
2. 导出当前网表（KiCad `.net` 或嘉立创 `JLCEDA` JSON）并运行 `scripts/verify_netlist.py <netlist>`，核查真实连接与器件规格，不依赖口头假设或旧文档。
3. 核对项目既有引脚表/固件约束文件（如 `AGENTS.md`、`.ioc`/`.ioc2`、管脚分配表），锁定不可变动引脚边界。

## Step 1：电气加固必检清单（逐项核实，不留隐含假设）

对每条电源轨、MCU 最小系统、对外接口与开关电源依次完成以下核验；详细降额系数、选型权衡与搜料避坑见 [`references/circuit-hardening-matrix.md`](references/circuit-hardening-matrix.md)：

1. **耐压与 DC-Bias 降额**：
   - 电解电容额定电压 $\ge 1.5\times$ 最高稳态电压且高于前端 TVS 峰值钳位电压 $V_C$（而非仅高于标称电压）。
   - 大容值 MLCC（X5R/X7R）按工作直流偏置折算有效容值；开关电源输入/输出电容优先选 1206 等大封装并对照手册实测表核定颗数。
2. **开关电源环路与使能**：
   - 核对反馈分压比（计入二极管/路径压降需求）、UVLO 启停阈值（含芯片内部上拉电流修正）、频率电阻 `RT` 与 Type-II/III 补偿网络 `COMP`（随输出容值变动必须重算）。
3. **跨电源域防倒灌**：
   - 逐一追踪带 USB/调试器/外置驱动板的子板 5V/3.3V 轨在主电源关断时的回流路径（尤其同步 Buck 高边 FET 体二极管 `VOUT → VIN` 倒灌）。
   - 根据压降与成本约束，在“肖特基+前端抬压 / 理想二极管 / 物理跳线隔离”中显式选型（权衡矩阵见 [`references/circuit-hardening-matrix.md`](references/circuit-hardening-matrix.md)）。
4. **MCU 启动、复位、时钟与跨压域电平兼容**：
   - 核对 `BOOT` / Strapping 引脚默认上下拉、`NRST` 复位网络、调试口（SWD/JTAG/UART）留空与晶振负载电容。
   - 检查所有跨电压域信号（如 5V ↔ 3.3V、3.3V ↔ 1.8V）的耐压（`FT` 容忍脚 vs 必须加电平转换）与 I2C/开漏总线的上拉电压域归属，禁止不同电源域间未经隔离互拉。
5. **外设防护与总线洁净度**：
   - 所有出板线束（UART/I2C/CAN/按键）在**连接器入口侧、串联阻尼电阻之前**部署低容值 ESD/TVS，按信号速率校核结电容 $C_j$。
   - 按键等直接入 MCU IO 的路径串联 `100 Ω` 级限流电阻。
   - 备用/可选外部总线在靠近主干分支点串联 `0 Ω` 隔离电阻（默认 `DNP`），消除未接时的长线 Stub 电容。
6. **可测性与状态观测**：
   - 为每条主电源轨（含 `GND` ×2）与核心通信/ADC 节点配置 SMD 测试焊盘（如 `D1.5 mm`），为主输入电源配置独立指示灯。
7. **BOM 实料、形态与极性核验**：
   - 新增或替换器件前核实真实库存、封装焊盘尺寸与实体 3D 形态（直插 `V/Z` vs 弯插 `H/W`、排母高度），绝不编造料号或沿用旧封装。
   - 对全部极性件（二极管、LED、TVS、稳压管、电解电容、MOSFET、电源 IC）按**引脚功能名**（`A/K`、`+/-`、`G/D/S`）核对目标 EDA 符号与封装脚号，避免跨库脚号反置。

## Step 2：安全编辑原理图与网表闭环

1. **安全修改原则**：
   - 仅修改放置实例与网络连线，不破坏库符号定义；具体安全改图与 CLI 命令按当前工具查阅对应执行层 Skill（KiCad 见 `kicad10-automation-gates`，嘉立创 EDA 专业版见 `lceda-pro-automation-gates`）。
2. **双门禁验证**（缺一不可）：
   - **电气规则检查归零**：运行当前 EDA 的原理图 ERC / DRC（如 KiCad `kicad-cli sch erc`、立创 `eda.sch_Drc.check(true, false, true)`），确认 **`0` 错误、`0` 警告**（悬空引脚显式标 `NC/NoConnected`，不用屏蔽规避真实问题）。
   - **网表闭环验证**：导出当前网表（KiCad `.net` 或嘉立创 `JLCEDA` JSON），运行双格式校验脚本：
     ```bash
     python <skill-dir>/scripts/verify_netlist.py <board.net_or_lceda.json> --refs C1,C4,D2,R8 --show-nets
     ```
     逐项核实每颗新增/修改器件的 **Value、封装、LCSC/MPN、DNP 标志、二极管/LED 阴阳极（A/K）方向、目标网络归属**及零异常单脚网。

## 完成判据与阶段交接

满足以下全部条件方可宣告原理图阶段完成：
- [ ] 当前 EDA 原理图 ERC / DRC 为 `0` 错误、`0` 警告
- [ ] `verify_netlist.py` 实测所有变动器件的值、封装、极性与相连网络 100% 匹配且无异常单脚网
- [ ] BOM 料号、直插/弯插实体形态、库存、DNP 标志与封装已同步核验

**阶段交接**：原理图锁定后输出精简变更摘要（改动器件清单、关键电压/补偿参数、导出网表路径），提示用户可执行 `/compact` 或开启新会话进入 `pcb-floorplan-pdn-layout` 布局阶段，防止上下文膨胀影响后续布线质量。
