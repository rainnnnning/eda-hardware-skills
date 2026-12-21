# KiCad → 嘉立创 EDA 专业版原生复刻指南

仅在将已有 KiCad 工程（`.net` + `.kicad_pcb` + BOM）原生复刻到嘉立创 EDA 专业版（规避第三方导入 `-27`）时加载，服务于 [`SKILL.md`](../SKILL.md) Step 2–4。

## 1. 黄金参考源解析（KiCad 10 S-expr 要点）

不要手工抄写坐标与网表，直接用 Python 解析以下两个权威文件为中间 JSON：
1. **网表（`<board>.net`）**：提取全部器件的 `ref / value / footprint / LCSC / dnp / pins` 与全部非 `unconnected-*` 网络的逐脚连接集合。
2. **PCB（`<board>.kicad_pcb`）**：
   - 减去板框左上角原点 `(OX, OY)` 得到板内坐标 `(kx_mm, ky_mm)`（KiCad `+Y` 向下）。
   - **KiCad 10 语法兼容**：`segment`、`via`、`zone` 的 `(net ...)` 字段可能直接是网络名字符串（如 `(net "/BUCK_SW")`）而非数字 ID，`zone` 可能省略 `(net_name ...)`；解析器需同时兼容数字与字符串。
   - **网名规范化**：建立 1-to-1 `NET_NAME_MAP`（剥离 KiCad 前导 `/` 与 `{slash}` 等特殊字符），所有原理图连线与 PCB 走线/过孔/覆铜共用同一映射表。

## 2. 系统库选型替换与引脚极性 `PIN_REMAP`

1. **料号形态审查**：
   - 将 BOM 料号（叠加基础库省换料费替换表）批量送 `eda.lib_Device.getByLcscIds()` 检索。
   - 对全部直插排母、端子与开关，对照 `Supplier Footprint`、`3D Model Title` 及 `lcsc` 库存，拦截弯插（`-W-` / `-H-F`）或错误连接器类型并替换为同脚距直插现货。
2. **极性与脚号逐一比对**：
   - 将每个立创系统库器件的 `lib_Symbol.getGeometry().pins` 与 KiCad `.net` 中的 `pinfunction` 逐脚核对；
   - 凡符号引脚编号相反（典型如部分 0603 LED 立创为 `1=A / 2=K`，KiCad 为 `1=K / 2=A`），显式写入 `PIN_REMAP[ref]`，同时作用于原理图连线、网表校验与 PCB 焊盘对齐求解。

## 3. 可读原理图复刻与 100% 集合论网表等价校验

1. **保留原图拓扑而非退化成断头线表**：复刻原理图时按 KiCad 原理图的功能分块、元件旋转与主连接拓扑在立创画布中直接拉通模块内导线（配合电源/地符号与框线），严禁为了省事把全部器件按矩阵摊平再用单脚 35 mil 断头线硬凑网表。
2. **集合论等价闭环**：原理图 DRC 归零后，解析 `eda.sch_Netlist.getNetlist('JLCEDA')`（结构在 `components[].pinInfoMap`），按 `NET_NAME_MAP` 与 `PIN_REMAP` 将 KiCad 网表映射为期望集合 `expected_nets[net] = {(ref, lceda_pin), ...}`（排除 PCB 原生放置的 `TP*` / `H*`），与立创导出网表做集合差比对，要求 **0 缺失、0 多余** 后再转 PCB。

## 4. PCB 坐标变换、最小二乘封装对齐与实测自校准

1. **坐标映射（板高 `BOARD_H_MM`）**：
   - KiCad 焊盘世界坐标（`+Y` 向下，CCW 旋转角 `rot`）：
     `wx = fx + px * cos(rot) + py * sin(rot)`，`wy = fy - px * sin(rot) + py * cos(rot)`
   - 映射到立创 PCB 画布（`mil`，`+Y` 向上）：
     `lx_mil = wx * 39.37007874`，`ly_mil = (BOARD_H_MM - wy) * 39.37007874`
2. **离线求解 + 在线实测双保险**：
   - 用 `lib_Footprint.getGeometry().pads` 枚举候选旋转角 `{0, 90, 180, 270}`（2 脚无极性阻容/双向 ESD/保险丝/电感允许 `1↔2` 对调，极性件严禁对调），按最小二乘质心偏移求最大焊盘误差最小的 `(cx_mil, cy_mil, rot)`；
   - `pcb_PrimitiveComponent.modify` 落位后，立即调用 `getAllPinsByPrimitiveId()` 读取立创画布真实焊盘坐标与目标焊盘比对；若误差 `> 0.35 mm`，自动遍历 `{0, 90, 180, 270}` 并做质心微调直至最小误差收敛。
3. **覆铜、禁布区与过孔迁移**：
   - **禁铜区**：KiCad 4 层 Keepout 映射至立创 `layer = 12 (MULTI)`、`ruleType = [5, 6, 7, 8]`（`NO_WIRES / NO_FILLS / NO_POURS / NO_INNER_ELECTRICAL_LAYERS`），放行焊盘避免误伤 M3 NPTH 孔。
   - **覆铜优先级**：同层按 KiCad `priority` **降序**排序后赋予立创 `pourPriority = 0, 1, 2, ...`。
   - **禁止使用立创自动布线**：源板若本身存在 Top/Bottom 正交方向混杂或同网焊盘错位，迁移时应先按 `pcb-floorplan-pdn-layout` 修正布局与正交分层走线，禁止直接把凌乱走线原样照搬或交给立创内置自动布线重布。
   - **空间缓存重载与收尾**：全部走线、过孔、禁铜区、覆铜、丝印写入后，执行 [`lceda-cli-gotchas.md`](lceda-cli-gotchas.md) 的重载序列 + 规则同步 + `rebuildAllCopperRegions()`，针对因封装焊盘微差（`~0.01–0.05 mm`）产生的偶发单点间距违规做局部折线微调，直至 `0` DRC、`0` 飞线且 `audit_lceda_project.py --strict` 通过。
