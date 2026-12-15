# KiCad 10 自动化与工具链避坑速查表

按需加载参考，服务于 [`SKILL.md`](../SKILL.md) Step 1–2。

## 1. KiCad 10 `pcbnew` SWIG Python API 断裂对照

| 常见旧写法（KiCad 7/8/9 或臆造） | 实际报错 / 症状 | KiCad 10 正确写法 |
| :--- | :--- | :--- |
| `board.Remove(item)` | `AttributeError: 'SwigPyObject' object has no attribute 'thisown'` + 内存泄漏告警 | 改用 `board.Delete(item)`，或从只保留板框/叠层的干净壳板重新装配 |
| `zone.SetDoNotAllowCopperPour(True)` | `AttributeError: 'ZONE' object has no attribute 'SetDoNotAllowCopperPour'` | `zone.SetDoNotAllowZoneFills(True)` |
| `zone.SetThermalReliefWidth(...)` | `AttributeError: 'ZONE' object has no attribute 'SetThermalReliefWidth'` | `zone.SetThermalReliefBridgeWidth(pcbnew.FromMM(...))` |
| `fp.GetFieldByName("LCSC")` | `AttributeError: 'FOOTPRINT' object has no attribute 'GetFieldByName'` | `fp.GetField(name)` / `fp.HasField(name)` / `fp.SetField(name, val)` |
| 不确定某对象方法名时盲猜 | 连续报错消耗轮次 | 先用一行 `print([m for m in dir(obj) if 'Key' in m])` 探测真实绑定签名 |

## 2. `--schematic-parity` 与自定义字段陷阱

- 仅调用 `fp.SetField("LCSC", val)` 在部分 KiCad 10 封装对象上不会创建与原理图一致的自定义字段 S-expr，导致 `kicad-cli pcb drc --schematic-parity` 爆出大量 `封装中缺少符号字段 'LCSC'` / `MPN` / `Description`；同时，脚本跳过空脚（`unconnected-(...)` 网络）绑定也会触发大量 `焊盘缺少原理图指定的网络` Parity 报错。
- **排查与根治**：
  1. 用 `kicad-cli pcb drc --schematic-parity` 实测后，直接查看生成的 `.kicad_pcb` 中单个 `(footprint ...)` 的 `(property ...)` 字段名是否与 `.kicad_sch` 完全同名，并确认所有 NC 焊盘也绑定了原理图 `.net` 中的 `unconnected-(...)` 网络。
  2. 必要时通过 `pcbnew.PCB_FIELD` 显式追加属性或用平衡括号 S-expr 后处理同步自定义属性与 `path`（sheetpath），再重跑 `--schematic-parity` 直到 `0` 条差异。

## 3. Keepout / VIPPO / 丝印 / 阻焊常见批量 DRC 根因

| 报错类型 | 典型根因 | 根治动作 |
| :--- | :--- | :--- |
| `items_not_allowed`（安装孔位） | M3 Keepout 误设 `SetDoNotAllowPads(True)`，把安装孔自身 NPTH 焊盘判违规 | Keepout 仅禁 `Tracks`、`Vias`、`ZoneFills`（以及按需禁 `Footprints`），放行 `Pads` |
| `drill_out_of_range` / `via_diameter` | 使用了 `0.20 / 0.45 mm` 盘中孔，但 `.kicad_pro` 全局下限仍停留在 `0.30 / 0.50 mm` | 同步调低 `.kicad_pro` 对应规则下限至板厂能力值 |
| `clearance`（大面积铺铜） | `GND` 铺铜 `clearance`（如 `0.25 mm`）小于 `Power_12V` 网络类间距（`0.30 mm`） | 铺铜间距统一设为 $\ge$ 最大网络类间距，并配合 `--refill-zones` 重算 |
| `text_height`（数十至上百条） | 丝印位号/标注字高设为 `0.6–0.7 mm`，低于 `.kicad_pro` 的 `min_text_height (0.75 mm)` | 统一丝印字高 $\ge 0.80\text{ mm}$、线宽 $\ge 0.15\text{ mm}$ |
| `solder_mask_bridge` | `0.95 mm` / `1.27 mm` 细间距引脚在 `solder_mask_clearance` + `min_width` 下阻焊桥不足 | 检查封装焊盘宽与 `.kicad_pro` `solder_mask_clearance`（如 `0.05 mm`）/`solder_mask_min_width`（如 `0.10 mm`） |
| 顶层丝印无位号 | 封装生成或导入脚本将 `Reference` 放在 `F.Fab` 层 | 强制把所有可见 `Reference` 归位至 `F.SilkS`（或底面件 `B.SilkS`），并避让焊盘/铜皮 |

## 4. `.kicad_sch` S-expr 与 Windows PowerShell 5.1 避坑

- **`.kicad_sch` 正则陷阱**：文件前半段是巨大的 `(lib_symbols ...)` 库缓存，后半段才是放置的 `(symbol ...)` 实例。任何脚本修改实例属性前必须先切分出 `(lib_symbols ...)` 结束偏移，仅在后半段操作，并立刻导出 `.net` 核验。
- **Windows 工具链路径**：默认 `PATH` 常不含 KiCad CLI 与内置 `pcbnew` Python。Windows 标准安装常见路径：
  - `C:\Users\<user>\AppData\Local\Programs\KiCad\10.0\bin\kicad-cli.exe`
  - `C:\Users\<user>\AppData\Local\Programs\KiCad\10.0\bin\python.exe`（内置匹配版本的 `pcbnew`）
  - 或 `C:\Program Files\KiCad\10.0\bin\`
- **KiCad 10 DSN/SES 混合布线闭环**（配合 `fastroute`）：
  - `kicad-cli pcb export` 不含 Specctra DSN，须通过 KiCad 内置 Python 调用 `pcbnew.ExportSpecctraDSN(board, dsn_path)` 与 `pcbnew.ImportSpecctraSES(board, ses_path)`。
  - 锁定 Tier 1（电源/Buck 铜皮与走线）后，用 `fastroute` 自动布普通数字总线：
    ```bash
    fastroute -de board.dsn -do board.ses --router.max_bend_angle=45 --router.autorouter.ignore_net_classes=Power_12V --report=route_report.json --diagnose
    ```
- **PowerShell 5.1 引号陷阱**：在 Windows PowerShell 5.1 中传 `python -c "...[\d.-]+..."` 极易因 `[...]`、`"`、`$` 触发语法解析错误。**所有多行或含正则的 Python 代码统一写入 `.py` 文件执行，或使用单引号 here-string `@'...'@ | python -`。**
