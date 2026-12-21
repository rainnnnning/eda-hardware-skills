# 嘉立创 EDA 专业版（`lceda-pro` CLI）实战避坑速查

按需加载参考，服务于 [`SKILL.md`](../SKILL.md) Step 1–5。

## 1. CLI 调用与 Windows PowerShell 陷阱

| 现象 / 报错 | 根因 | 标准解法 |
| :--- | :--- | :--- |
| PowerShell 直接运行 `lceda-pro.exe` 控制台空输出 | Windows GUI 子系统二进制 stdout 不直接回显到 PS 控制台 | 必须加管道：`& "D:\Program Files\lceda-pro\lceda-pro.exe" <args> 2>&1 \| Out-String` |
| `ENAMETOOLONG` 或引号被破坏 | Windows 命令行 32 KB 上限 + PS 引号转义 | 复杂 JS 落盘到 scratch `.js` 并用 `--code-file` 执行；路径一律用正斜杠 `/` |
| `Identifier '__CLI__' has already been declared` | `--code-file` 沙盒已注入全局 `__CLI__` | 脚本内禁止再次声明 `const __CLI__ = ...` |
| `REQUEST_TIMEOUT` 但画布里已出现部分器件 | 单次 `invoke` 超过 `--timeout` 后 CLI 放弃等待，编辑器渲染进程仍在继续执行 | 单次脚本控制在 `< 60s`（如先放件、再连线、再布线）；放件前先读 `getAll()` 按位号跳过已存在器件，保证幂等 |
| 跨脚本调画布 API 全报 `Cannot read properties of null (reading 'primitiveId')` | 新 `invoke` 未处于目标文档激活态 | 每个操作画布的脚本头部固定加激活模板（见下） |
| `commitCommandGroup()` 报错 | 未传 `beginCommandGroup()` 返回的非空 `groupId` | 显式传递 `groupId`，或省略命令组直接顺序调用 |

**画布脚本标准激活模板**：
```javascript
const docs = await eda.dmt_Pcb.getAllPcbsInfo(); // 原理图用 dmt_Schematic.getAllSchematicPagesInfo()
const tabId = await eda.dmt_EditorControl.openDocument(docs[0].uuid);
if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId))) {
  throw new Error('Document failed to open');
}
await eda.dmt_EditorControl.activateDocument(tabId);
```

## 2. 工程、库与原理图 API 避坑

- **`createProject` 隐式建板**：半离线模式下 `createProject(..., 'eprj3')` 可能已自带一套 `Board1 (Schematic1 + PCB1)`。`waitForReady()` 后先查 `dmt_Board.getAllBoardsInfo()`，为空才调 `createBoard()`。
- **半格引脚坐标与真实拓扑连线**：符号引脚常在半格（如 `698.5`）且不同库的 `rotation` 定义不一。先按电路拓扑旋转放件，再用 `getAllPinsByPrimitiveId()` 读实时 `(x, y)`，在模块内直接用正交折线 `sch_PrimitiveWire.create([x1, y1, mx, my, x2, y2], net)` 连通相连引脚（而非对所有引脚一律拉一根 35 mil 断头短线）；仅跨模块网络标示才拉短引线并拉开标签间距防止文字重叠。
- **组级网络名用于跨区标识**：对确需跨区互联的导线，`sch_PrimitiveWire.create([...], net)` 可直接把 `net` 设为 WIRE 组级网络名并渲染标签，避免混用 `NetFlag`/`NetLabel` 引发 `ONENETNAME` 或落点偏移；电源与地优先使用标准电源/地符号。
- **非 BOM 器件与自定义工程库**：
  - `project` 库 UUID 不能直接用 `lib_Symbol/Footprint.openInEditor` 打开画图；无特殊需求时优先用系统库器件 + PCB 原生焊盘（`TP`：`layer=1, padType=1`；`M3 NPTH`：`layer=12, metallization=false`）。
  - 原理图放无封装裸符号即使 `addIntoPcb=false` 也会触发 `sch_Drc` `MISSFOOTPRINT`。
  - 修改系统库 DNP 器件的 `otherProperty.Value` 会触发 `ATTRMATCHCODE` 警告；保持原 `Value`，仅设 `addIntoBom: false`。

## 3. PCB 坐标系、空间索引缓存与覆铜/规则陷阱

- **三套单位与坐标系**：
  - PCB 画布图元（器件、焊盘、走线、过孔、覆铜、丝印）：单位 **`mil`**（`1 mm = 39.37007874 mil`），**`+Y` 向上**；
  - `eda.pcb_MathPolygon.createPolygon(['R', x, y, w, h, rot, r])`：`(x, y)` 是**左上角**，下边为 `y - h`；
  - DRC 规则配置对象（`pcb_Drc.getCurrentRuleConfiguration` / `overwriteCurrentRuleConfiguration`）：单位 **`mm`**。
- **空间与连通性缓存滞后（高频高危坑）**：
  - `importChanges(undefined, true)` 后用 `pcb_PrimitiveComponent.modify` 批量移动器件，内存空间索引不会立即跟随更新，直接 `rebuildAllCopperRegions()` 与 `checkDetailed()` 会同时爆出：
    1. 大量 `Copper Region(Filled)` 对异网络焊盘 `minDistance = 0` 假间距错；
    2. 大量顶/底层走线在同一通孔焊盘处报 `length = 0` 假飞线。
  - **唯一可靠根治**：批量移动/布线后执行重载：
    ```javascript
    await eda.pcb_Document.save();
    await eda.dmt_EditorControl.closeDocument(tabId);
    await new Promise(r => eda.sys_Timer.setTimeoutTimer('reopen-' + Math.random(), 1000, r));
    const tab2 = await eda.dmt_EditorControl.openDocument(pcbUuid);
    await eda.dmt_EditorControl.waitForDocumentReady(tab2);
    await eda.dmt_EditorControl.activateDocument(tab2);
    ```
    重载后再切规则并调用 `rebuildAllCopperRegions()` + `startCalculatingRatline()`。
- **4 层规则不会随层数自动切换**：`setTheNumberOfCopperLayers(4)` 后当前规则仍为 `JLCPCB Capability(Two Layers Board)`。须显式调用 `getRuleConfiguration('JLCPCB Capability(Multiple Layers Board)')`，按需调整 `Physics['Via Size'].viaSize.form.viaInnerdiameterMin / viaOuterdiameterMin`（如 `0.295 / 0.50 mm`），再 `overwriteCurrentRuleConfiguration(cfg)`。
- **覆铜优先级方向**：JLCEDA 中同层 `pourPriority = 0` 是**最高优先级（最先铺铜）**，数值越大越靠后（与 KiCad 相反）。

## 4. BOM 导出反向过滤陷阱

- `eda.pcb_ManufactureData.getBomFile(name, 'xlsx')` **省略 `filterOptions`** 时默认只导出 `Add into BOM = true` 的器件。
- 显式传入 `{ property: 'Add into BOM', includeValue: 'yes' }` 在 4.1.x 客户端上反而会反向导出 `false` 的器件。
- 导出可通过 `bomFile.arrayBuffer()` 转 base64 返回落盘（避免弹出 GUI 保存框），落盘后一律逐行核对总颗数与 DNP 排除。
- **CPL 同步排除 DNP 核查**：嘉立创客户端导出的贴片坐标文件（CPL）有时仍会包含 `Add into BOM = false` 的 DNP 器件；交付生产包前须比对 BOM 与 CPL 位号集合，剔除残留 DNP 行（避免 SMT 下单提示物料与坐标数量不匹配）。
