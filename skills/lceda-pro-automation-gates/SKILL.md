---
name: lceda-pro-automation-gates
description: 嘉立创 EDA 专业版（lceda-pro CLI）原生工程自动化、防坑规范与零 DRC 终验门禁。用于通过 lceda-pro CLI 新建/编辑 .eprj3 原理图与多层 PCB、将 KiCad 工程原生复刻到立创 EDA 规避 -27 报错、规范真实拓扑原理图与人工正交布线（禁用立创自动布线）、排查空间缓存假飞线/覆铜间距/引脚反置/BOM-CPL 过滤，或执行立创原生 0-DRC 与卫生审计终验。
---

# 嘉立创 EDA 专业版（`lceda-pro` CLI）自动化与零 DRC 门禁

> **核心锚点**：**API 实查先行**（绝不凭记忆猜签名）、**规则前置同步**、**器件形态与极性前置核验**、**批量布局后强制重载刷新空间缓存**、**四重零容忍门禁**（0-DRC + 0 飞线 + 离线几何/正交/原理图可读性审计 + BOM/CPL 实盘闭环）。电路电气加固与宏观布局铁律分别遵循 `hardware-schematic-hardening` 与 `pcb-floorplan-pdn-layout`，本 Skill 专注立创 EDA 专业版 CLI 执行与原生零容忍终验门禁。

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

1. **按拓扑布局并真实连线（禁止全图断头线网表壳子）**：
   - 按功能区与左→右能量/信号流合理摆放并旋转器件，放置标准电源/地符号与分块框线，确保相邻引脚及网络标签 **0 文字重叠**；
   - 放件后调用 `sch_PrimitiveComponent.getAllPinsByPrimitiveId()` 读取精确实时引脚坐标（保留半格小数，不四舍五入），优先用正交多段 `sch_PrimitiveWire.create(...)` **直接连通模块内器件引脚**形成直观电路回路；仅跨模块长距离互联时才使用带组级网络名的短引线（严禁所有器件 `rotation=0` 横排摊开 + 全图单引脚 35 mil 断头线贴标签）。
2. **悬空脚显式封口**：所有故意不接的引脚必须调用 `pin.setState_NoConnected(true); await pin.done()`，消除 `CHECKFLOATPIN`。
3. **原理图门禁**：`sch_Document.save()` + `waitForAllDocsConsistent()` 后执行 `eda.sch_Drc.check(true, false, true)`（要求 **`0` 错误、`0` 警告**），导出 `eda.sch_Netlist.getNetlist('JLCEDA')` 做逐脚 100% 等价校验，并运行 `scripts/audit_lceda_project.py <project-dir> --strict` 验证无“断头线网表壳子”与标签重叠。

## Step 4：原生转 PCB、规则前置同步、正交布线与空间缓存重载

1. **原生同步、层数设定与规则前置同步**：
   - 打开并激活 PCB，执行 `eda.pcb_Document.importChanges(undefined, true)`；多层板显式调用 `eda.pcb_Layer.setTheNumberOfCopperLayers(N)`。
   - **规则前置同步（先于一切过孔与铺铜）**：立即读取目标层数规则（如 `JLCPCB Capability(Multiple Layers Board)`），按板厂工艺同步 **过孔最小内/外径**（规则对象单位为 **mm**）、**高压网络类与铺铜间距**（铺铜间距 $\ge$ 最高电压网络类间距，如 `12V = 0.30 mm`）、**阻焊桥与丝印字高下限**（如 $\ge 0.80\text{ mm}$），执行 `overwriteCurrentRuleConfiguration()` 从根源消除批量配置级 DRC。
   - **安装孔 Keepout 边界红线**：M3/M2.5 禁布区仅禁止走线、过孔与铺铜，**放行焊盘**，防止安装孔自身 NPTH 焊盘误报规则冲突。
2. **禁用立创自动布线 & 遵守正交与地平面规范**：
   - **严禁调用嘉立创 EDA 内置自动布线功能**；布局阶段即对齐同网络焊盘到同行或同列，布线严格遵守 `pcb-floorplan-pdn-layout` 的**完整参考地平面 + Top 横向 / Bottom 纵向正交分层**规范（Buck 核心回路与大电流铜皮除外）。
   - PCB 画布统一按 `mil`（`1 mm = 39.37007874 mil`）与 `+Y` 向上换算；矩形板框 `createPolygon(['R', x, y, w, h, rot, r])` 的 `(x, y)` 为**左上角**；批量 `pcb_PrimitiveComponent.modify` 后，通过 `getAllPinsByPrimitiveId()` 实测回读焊盘坐标确认对齐。
3. **强制重载刷新空间/连通性缓存（关键步骤）**：
   - 批量移动器件并完成走线/过孔/禁铜区/覆铜创建后，**必须**执行 `save() → closeDocument() → openDocument() → waitForDocumentReady() → activateDocument()` 重载 PCB，消除空间索引滞后导致的假覆铜短路与 `length = 0` 假飞线。
4. **覆铜优先级与最终重铺**：
   - 覆铜优先级按 `0 = 最高优先级` 排列，重载并复核规则后执行 `rebuildAllCopperRegions()` + `startCalculatingRatline()` + `save()`。

## Step 5：四重零容忍终验门禁与下单前核查

### 四重强制硬门禁（每块板必须全部清零，任一项失败即回退修复后重跑）
1. **原理图 DRC + 集合论网表闭环**：
   - `sch_Drc.check(true, false, true)` 返回 `[]`（`0` 错误 / `0` 警告）；
   - 全部连接网络逐脚 100% 匹配目标网表，无极性反接。
2. **PCB 原生 DRC + 飞线清零**：
   - 重载后 `pcb_Drc.checkDetailed({ includeGroups: true })` 返回 **`0` 违规**（8 大项含 Clearance / Physical / Connection / Netlist 全 `0`）；
   - `pcb_Document.getRatlines()` 返回 `total === 0`。
3. **离线原理图可读性与 PCB 物理几何/正交/丝印审计**（纯 Python 3，零外部依赖）：
   ```bash
   python <skill-dir>/scripts/audit_lceda_project.py <eprj3-project-dir> --critical-nets BUCK_SW,BUCK_FB --strict
   ```
   核查非“断头线网表壳子”、`0` 处原理图标签重叠、`0` 处 90° 拐角、`0` 处锐角酸阱（`<88°`）、`0` 段 `<0.15 mm` 碎线、`0` 处非 45° 怪角、`0` 条内层参考地走线、`0` 个位号错落非丝印层或过小丝印，以及 Top 横 / Bottom 纵正交分层合规（可用 `--ortho-exclude` 放行 Buck 核心功率回路与大电流电源网）。
4. **3D 审图与生产交付物实盘一致**：
   - 执行 `zoomToBoardOutline()` 保存，在客户端 3D 视图复核接插件开口朝向、排距、机械无干涉与丝印无遮挡；
   - 调用 `eda.pcb_ManufactureData.getBomFile(name, 'xlsx')`（**不传 `filterOptions`**），落盘后逐行核对总颗数、LCSC 编号、封装与 DNP 排除，并确认 **CPL 坐标文件与 BOM 一致（已同步剔除 DNP 器件）**，同步更新项目 `README.md`（板框、叠层、接口极性与上电核对清单）。

### 按板配置的嘉立创打样 / SMT 核查清单（目标板厂为嘉立创时勾选）
- [ ] **免 `-27` 核验**：工程全程原生新建，未导入第三方 `.kicad_sch` / `.kicad_pcb`
- [ ] **工艺与规则匹配**：2 层/4 层规则已显式切换；走免费过孔盖油工艺时，确认全板过孔内/外径 $\ge 0.30 / 0.60\text{ mm}$ 且规则下限同步（如 `0.295 / 0.50 mm`）
- [ ] **基础库降本与全焊策略**：核查阻容/二极管可替换的 `Basic Part` 省换料费；按需确认直插件是否全部 `Add into BOM = true`（全焊 SMT）且现货充足

### 会话收尾与长任务防爆上下文交接
- 完成后调用 `lceda-pro session close --session <id>`（**不加 `--destroy`**）：既释放 CLI 会话，又保留已保存的可视化客户端窗口供用户直接 3D 审图与一键下单。
- **长任务防爆上下文**：若 DRC/布线迭代超过 2 轮或已完成布局与初版布线进入精细修错阶段，及时输出“剩余违规聚合清单 + 关键脚本路径 + 已锁定工程 UUID”，提示用户 `/compact` 或移交下一会话干净收尾。
