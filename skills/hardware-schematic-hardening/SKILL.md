---
name: hardware-schematic-hardening
description: 原理图电气加固、防坑审校与网表闭环。用于设计或审查 KiCad 原理图、评估耐压/DC-Bias 降额、处理跨电源域防倒灌、补齐外设 ESD/去 Stub/测试点、核对 Buck 补偿与芯片手册，或编辑 .kicad_sch 后核验网表与 BOM。
---

# 原理图电气加固与网表闭环

> **核心锚点**：破除 **0-ERC 幻觉**——ERC 仅查引脚电气类型连通性，不能发现耐压无余量、MLCC 偏置坍塌、USB 倒灌、ESD 缺失或脚本改图误命中库定义。

## Step 0（仅改旧板/审校分支；全新画板跳过）

执行**只读尸检**获取事实后再改图：
1. 读取核心电源/驱动 IC 数据手册的引脚定义、绝对最大额定值、输入/输出电容与环路补偿表。
2. 导出当前 `.net` 并运行 `scripts/verify_netlist.py <board.net>`，核查真实连接与器件规格，不依赖口头假设或 README 文本。
3. 核对项目既有引脚表/固件约束文件（如 `AGENTS.md`、`.ioc`/`.ioc2`），锁定不可变动引脚边界。

## Step 1：电气加固必检清单（逐项核实，不留隐含假设）

对每条电源轨、对外接口和开关电源依次完成以下核验；详细降额系数、方案权衡与 LCSC 搜料避坑见 [`references/circuit-hardening-matrix.md`](references/circuit-hardening-matrix.md)：

1. **耐压与 DC-Bias 降额**：
   - 电解电容额定电压 $\ge 1.5\times$ 最高稳态电压且高于前端 TVS 峰值钳位电压 $V_C$（而非仅高于标称电压）。
   - 大容值 MLCC（X5R/X7R）按工作直流偏置折算有效容值；开关电源输入/输出电容优先选 1206 等大封装并对照手册实测表核定颗数。
2. **开关电源环路与使能**：
   - 核对反馈分压比（计入二极管/路径压降需求）、UVLO 启停阈值（含芯片内部上拉电流修正）、频率电阻 `RT` 与 Type-II/III 补偿网络 `COMP`（随输出容值变动必须重算）。
3. **跨电源域防倒灌**：
   - 逐一追踪带 USB/调试器/外置驱动板的子板 5V/3.3V 轨在主电源关断时的回流路径（尤其同步 Buck 高边 FET 体二极管 `VOUT → VIN` 倒灌）。
   - 根据压降与成本约束，在“肖特基+前端抬压 / 理想二极管 / 物理跳线隔离”中显式选型（权衡矩阵见 [`references/circuit-hardening-matrix.md`](references/circuit-hardening-matrix.md)）。
4. **外设防护与总线洁净度**：
   - 所有出板线束（UART/I2C/CAN/按键）在**连接器入口侧、串联阻尼电阻之前**部署低容值 ESD/TVS，按信号速率校核结电容 $C_j$。
   - 按键等直接入 MCU IO 的路径串联 `100 Ω` 级限流电阻。
   - 备用/可选外部总线在靠近主干分支点串联 `0 Ω` 隔离电阻（默认 `DNP`），消除未接时的长线 Stub 电容。
5. **可测性与状态观测**：
   - 为每条主电源轨（含 `GND` ×2）与核心通信/ADC 节点配置 SMD 测试焊盘（如 `D1.5 mm`），为主输入电源配置独立指示灯。
6. **BOM 实料核验**：
   - 新增或替换器件前核实真实库存、封装匹配度与封装字段（`MPN`、`LCSC`、`Footprint`），绝不编造料号或沿用旧封装。

## Step 2：安全编辑 `.kicad_sch` 与网表闭环

- **仅修改实例段**：脚本改写 `.kicad_sch` 时先切分出 `(lib_symbols ...)` 块，所有正则/AST 替换严格限定在放置实例区（`lib_symbols` 之后），防止贪婪匹配改坏库定义或遗漏实例属性。
- **双门禁验证**（缺一不可）：
  1. 运行 `kicad-cli sch erc --format json --output erc_report.json <board.kicad_sch>`，确认 **0 ERC 违规**。
  2. 运行 `kicad-cli sch export netlist --format kicadsexpr --output <board.net> <board.kicad_sch>`，再运行：
     ```bash
     python <skill-dir>/scripts/verify_netlist.py <board.net> --refs C1,C4,D2,R8 --show-nets
     ```
     逐项核实每颗新增/修改器件的 **Value、Footprint、二极管阴阳极（A/K）方向、目标网络归属**与预期 100% 一致。

## 完成判据与阶段交接

满足以下全部条件方可宣告原理图阶段完成：
- [ ] `erc_report.json` 为 `0` 错误、`0` 警告（未用屏蔽规避真实问题）
- [ ] `verify_netlist.py` 实测所有变动器件的值、封装、极性与相连网络 100% 匹配
- [ ] BOM 料号、DNP 标志与封装已同步

**阶段交接**：原理图锁定后输出精简变更摘要（改动器件清单、关键电压/补偿参数、`.net` 路径），提示用户可执行 `/compact` 或开启新会话进入 `pcb-floorplan-pdn-layout` 布局阶段，防止上下文膨胀影响后续布线质量。
