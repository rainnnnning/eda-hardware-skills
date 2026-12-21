---
name: kicad10-automation-gates
description: KiCad 10 脚本化避坑、规则前置同步与发板前零容忍终验门禁。用于编写/调试 KiCad 10 pcbnew Python 脚本、修改 .kicad_pro/.kicad_pcb/.kicad_sch、排查 --schematic-parity / Keepout / VIPPO / 阻焊桥 / 丝印 DRC 报错，或执行最终 ERC/DRC/物理几何/3D 审图门禁。
---

# KiCad 10 脚本化避坑与零容忍终验门禁

> **核心锚点**：**规则前置同步**先于一切铜皮与过孔生成；用**可机检零容忍门禁**（DRC + Parity + 物理几何 + 3D 审图）取代人工抽检。

## Step 1：生成 PCB 前先同步 `.kicad_pro` 规则表

动笔布线或写 `pcbnew` 脚本前，先核对并更新 `.kicad_pro`，从根源消除批量配置级 DRC：
1. **过孔与孔径下限**：若启用盘中孔（如 `0.20 / 0.45 mm`），同步下调 `min_through_hole_diameter`、`min_via_diameter`、`min_via_annular_width`；否则会批量报 `drill_out_of_range` / `via_diameter`。
2. **网络类与铺铜间距一致**：确保每张铜皮（尤其 `GND` 平面）的 `clearance` $\ge$ 板上最高电压网络类间距（如 `Power_12V = 0.30 mm`），或交由网络类规则接管。
3. **阻焊桥与泪滴**：核对细间距 IC 引脚的 `solder_mask_clearance` / `solder_mask_min_width`，并开启全局泪滴。
4. **丝印字高下限**：所有脚本生成或排布的丝印字高严格大于 `.kicad_pro` 的 `min_text_height`（如规则 `0.75 mm` 时字高统一 $\ge 0.80\text{ mm}$）。

## Step 2：KiCad 10 脚本化安全红线

编写 `pcbnew`（KiCad 10 SWIG）、S-expr 修改脚本或 CLI 管道前，按需查阅 [`references/kicad10-api-gotchas.md`](references/kicad10-api-gotchas.md)：
1. **SWIG API 变更**：删除图元用 `board.Delete(item)`（不用 `board.Remove`）；禁布区禁用铺铜用 `SetDoNotAllowZoneFills(True)`；热焊盘桥宽用 `SetThermalReliefBridgeWidth`；属性读写用 `GetField` / `SetField`。
2. **安装孔 Keepout 边界**：M3/M2.5 禁布区仅禁止 `Tracks / Vias / ZoneFills`，**放行 `Pads`**，防止安装孔自身 NPTH 焊盘被判 `items_not_allowed`。
3. **Schematic Parity 零差异**：脚本新建或同步封装时，完整对齐原理图自定义字段（如 `LCSC`、`MPN`、`Description`、`Datasheet`）、`Sheetpath` 与库标识符，并始终带 `--schematic-parity` 跑 DRC 验证。
4. **隔离编辑与执行环境**：修改 `.kicad_sch` 严格避开 `(lib_symbols ...)` 区块；Windows PowerShell 5.1 下执行多行或含正则 Python 代码一律落盘 `.py` 脚本执行（不塞进 `python -c "..."`）。

## Step 3：四重零容忍终验门禁

按顺序执行以下全部门禁，任一项未清零即回到对应环节修复后重跑：

1. **ERC + DRC（含重铺铜与原理图一致性）**：
   ```bash
   kicad-cli sch erc --format json --output erc_report.json <board.kicad_sch>
   kicad-cli pcb drc --format json --schematic-parity --refill-zones --output drc_report.json <board.kicad_pcb>
   python <skill-dir>/scripts/summarize_erc_drc.py erc_report.json --strict
   python <skill-dir>/scripts/summarize_erc_drc.py drc_report.json --strict
   ```
2. **物理几何、正交分层与丝印审计**（纯 Python，不依赖 `pcbnew`）：
   ```bash
   python <skill-dir>/scripts/audit_pcb_geometry.py <board.kicad_pcb> --gnd-layers In1.Cu,GND --ortho-check --strict
   ```
   核查 `0` 处 90° 拐角、`0` 处锐角酸阱、`0` 段 `<0.15 mm` 毛刺、`0` 处非 45° 怪角、`0` 条内层参考地走线、`0` 个位号误落 `F.Fab`，以及 Top 横向 / Bottom 纵向正交分层合规（可用 `--ortho-exclude` 放行 Buck 核心功率回路与大电流电源网络）。
3. **2D 分层与 3D 多视角闭环审图**：
   - 使用 `kicad-cli pcb render` 生成 `top` / `bottom` / `iso` 三视角 3D 图，并用 `kicad-cli pcb export svg` 生成分层图。
   - 逐张视觉检查：所有接插件开口向外可插拔、丝印极性/逐针标注清晰无遮挡、无器件机械碰撞、散热与去耦布局紧凑。
4. **交付物同步**：更新生产 BOM（含已核实料号与 `DNP` 标注）及项目 `README.md`（板框、叠层、接口极性与上电核对清单）。

## 完成判据与交接

- [ ] `summarize_erc_drc.py`：`0` ERC、`0` DRC 错误、`0` 未连线、`0` Schematic Parity 差异
- [ ] `audit_pcb_geometry.py --ortho-check --strict`：`0` 几何/参考地/丝印层/正交分层违规
- [ ] Top / Bottom / Iso 3D 渲染与 2D 分层图视觉核验通过
- [ ] BOM 与 README 已同步更新至当前版本

**长任务防爆上下文**：若 DRC 迭代超过 2 轮或已完成布局与初版布线进入精细修错阶段，及时输出“剩余违规聚合清单 + 关键脚本路径 + 已验证工具链路径”，提示用户 `/compact` 或移交下一会话干净收尾。
