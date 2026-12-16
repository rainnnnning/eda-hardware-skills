---
name: lceda-pro-automation-gates
description: 嘉立创 EDA 专业版（lceda-pro CLI）原生工程自动化、防坑规范与零 DRC 终验门禁。用于通过 lceda-pro CLI 新建/编辑 .eprj3 原理图与多层 PCB、将 KiCad 工程原生复刻到立创 EDA 规避 -27 报错、排查空间缓存假飞线/覆铜间距/引脚反置/BOM 反向过滤，或执行立创原生 0-DRC 与全焊 BOM 终验。
---

# 嘉立创 EDA 专业版（`lceda-pro` CLI）自动化与零 DRC 门禁

> **核心锚点**：**API 实查先行**（绝不凭记忆猜签名）、**器件形态与极性前置核验**、**批量布局后强制重载刷新空间缓存**、**0-DRC + `office_read` BOM 实盘闭环**。电路电气加固与宏观布局铁律分别遵循 `hardware-schematic-hardening` 与 `pcb-floorplan-pdn-layout`，本 Skill 专注立创 EDA 专业版 CLI 执行与原生零容忍门禁。

## Step 1：CLI 探活、API 实查与工程初始化

执行任何画布写入前，先完成环境与接口确认；CLI 调用避坑细节按需查阅 [`references/lceda-cli-gotchas.md`](references/lceda-cli-gotchas.md)：
1. **探活与模式确认**：Windows PowerShell 须带管道 `2>&1 | Out-String` 捕获输出，运行 `lceda-pro doctor`、`lceda-pro mode query`（需在线或 `HALF_OFFLINE` 才可检索系统库）与 `lceda-pro session list`。
2. **API 现查现用**：调任何 `eda.*` 接口前先用 `lceda-pro doc api --class-name <Cls> --method-name <fn>` 查准当前安装版本签名。
3. **原生建工程防重**：用 `eda.dmt_Project.createProject(..., 'eprj3')` 从零新建（享受嘉立创 EDA 专用免费券须原生绘制，避免第三方导入触发 `-27`）。`waitForReady()` 后先查 `dmt_Board.getAllBoardsInfo()`，**仅为空时**再调 `dmt_Board.createBoard()`，防止生成重复 `Board1 / PCB1_1`。
4. **分段幂等脚本**：复杂 JS 一律落盘 `.js` 并通过 `--code-file` 执行，按阶段拆成 `< 60s` 的小脚本（放置 / 连线 / 布局 / 走线过孔 / 覆铜丝印 / 规则与 DRC），并用位号去重做成可重入幂等逻辑；每个脚本开头固定执行 `openDocument() → waitForDocumentReady() → activateDocument()`。

## Step 2：系统库选型、形态/极性预检与非 BOM 规范

1. **批量拉库与形态核验**：
   - 用 `eda.lib_Device.getByLcscIds(cid)` 拉取立创系统库器件；对全部**直插排母/端子/开关**，同时核查 `otherProperty['Supplier Footprint']`、`3D Model Title` 与 `lcsc` 库存查询，明确区分直插（`Z` / `V-F`）与弯插（`W` / `H-F`）及现货库存，杜绝盲放误贴。
2. **全量引脚与极性预检**：
   - 放件前批量调 `lib_Symbol.getGeometry` 与 `lib_Footprint.getGeometry`（电解电容等极性模糊件追加 `getDocumentSource` 核对 `+` 标记位置），按功能名（`A/K`、`G/D/S`、`+/-`）逐一核对脚号，生成显式 `PIN_REMAP`（如常见 `LED` 在立创库为 `1=A / 2=K`）。
3. **DNP 与非 BOM 机械/测试点红线**：
   - **DNP 器件**：保留系统库原始 `Value`（不改写为 `"0R (DNP)"` 以免触发 `ATTRMATCHCODE` 警告），仅设 `addIntoBom: false, addIntoPcb: true`。
   - **裸测试点与非金属化安装孔**：不在原理图放无封装裸符号（会触发 `fatalError: MISSFOOTPRINT`）；直接作为 PCB 原生焊盘放置（测试点：`layer = 1, padType = 1 (TEST)` 挂目标网络；NPTH 安装孔：`layer = 12, metallization = false`）。

## Step 3：原生原理图绘制、DRC 归零与网表闭环

若本次为 **KiCad → 立创 EDA 原生复刻分支**，进入本步前先读取 [`references/kicad-to-lceda-migration.md`](references/kicad-to-lceda-migration.md)。

1. **先放件再读实测引脚坐标**：全部器件放置并设好 `designator / addIntoBom / addIntoPcb` 后，调 `sch_PrimitiveComponent.getAllPinsByPrimitiveId()` 读取精确实时坐标（保留半格小数，不四舍五入），结合引脚质心校核外引方向后用 `sch_PrimitiveWire.create([px, py, ex, ey], net)` 挂组级网络名。
2. **悬空脚显式封口**：所有故意不接的引脚必须调用 `pin.setState_NoConnected(true); await pin.done()`，消除 `CHECKFLOATPIN`。
3. **原理图门禁**：`sch_Document.save()` + `waitForAllDocsConsistent()` 后执行 `eda.sch_Drc.check(true, false, true)`，要求 **`0` 错误、`0` 警告**；导出 `eda.sch_Netlist.getNetlist('JLCEDA')` 与设计规格/源网表做集合论逐脚 100% 等价校验。

## Step 4：原生转 PCB、精准布局布线与空间缓存重载

1. **原生同步与层数设定**：打开并激活 PCB，执行 `eda.pcb_Document.importChanges(undefined, true)`；多层板显式调用 `eda.pcb_Layer.setTheNumberOfCopperLayers(N)`。
2. **单位与几何复刻**：PCB 画布统一按 `mil`（`1 mm = 39.37007874 mil`）与 `+Y` 向上换算；矩形板框 `createPolygon(['R', x, y, w, h, rot, r])` 的 `(x, y)` 为**左上角**；批量 `pcb_PrimitiveComponent.modify` 后，通过 `getAllPinsByPrimitiveId()` 实测回读焊盘坐标确认对齐。
3. **强制重载刷新空间/连通性缓存（关键步骤）**：
   - 批量移动器件并完成走线/过孔/禁铜区/覆铜创建后，**必须**执行 `save() → closeDocument() → openDocument() → waitForDocumentReady() → activateDocument()` 重载 PCB，消除空间索引滞后导致的假覆铜短路与 `length = 0` 假飞线。
4. **多层规则同步与重铺铜**：
   - 显式读取对应层数规则（如 `JLCPCB Capability(Multiple Layers Board)`），按板厂工艺同步 `Via Size`（规则对象单位为 **mm**）后 `overwriteCurrentRuleConfiguration()`；
   - 覆铜优先级按 `0 = 最高优先级` 排列，最后执行 `rebuildAllCopperRegions()` + `startCalculatingRatline()` + `save()`。

## Step 5：零容忍终验门禁与下单前核查

### 强制硬门禁（每块板必须全部清零）
- [ ] **原理图 DRC**：`sch_Drc.check(true, false, true)` 返回 `[]`（`0` 错误 / `0` 警告）
- [ ] **网表等价**：全部连接网络逐脚 100% 匹配目标网表，无极性反接
- [ ] **PCB DRC**：重载后 `pcb_Drc.checkDetailed({ includeGroups: true })` 返回 **`0` 违规**（8 大项含 Clearance / Physical / Connection / Netlist 全 `0`）
- [ ] **飞线清零**：`pcb_Document.getRatlines()` 返回 `total === 0`
- [ ] **BOM 实盘复核**：调用 `eda.pcb_ManufactureData.getBomFile(name, 'xlsx')`（**不传 `filterOptions`**），落盘后必须用 `office_read` 逐行核对总颗数、LCSC 编号、封装与 DNP 排除是否准确

### 按板配置的嘉立创打样 / SMT 核查清单（目标板厂为嘉立创时勾选）
- [ ] **免 `-27` 核验**：工程全程原生新建，未导入第三方 `.kicad_sch` / `.kicad_pcb`
- [ ] **工艺与规则匹配**：2 层/4 层规则已显式切换；走免费过孔盖油工艺时，确认全板过孔内/外径 $\ge 0.30 / 0.60\text{ mm}$ 且规则下限同步（如 `0.295 / 0.50 mm`）
- [ ] **基础库降本与全焊策略**：核查阻容/二极管可替换的 `Basic Part` 省换料费；按需确认直插件是否全部 `Add into BOM = true`（全焊 SMT）且现货充足
- [ ] **3D 与丝印复核**：执行 `zoomToBoardOutline()` 保存，在客户端 3D 视图复核接插件朝向、排距与丝印无遮挡

### 会话收尾
完成后调用 `lceda-pro session close --session <id>`（**不加 `--destroy`**）：既释放 CLI 会话，又保留已保存的可视化客户端窗口供用户直接 3D 审图与一键下单。
