---
name: pegboard-designer
description: 为 10×10 mm 方孔、38 mm 中心距、板厚约 1.5 mm 的洞洞板设计并生成可打印配件（置物架、收纳篮、分格盒、工具筒架、零件杯、焊锡丝轴架）。当用户要做/改洞洞板挂架、收纳盒、挂钩，或要 STL、加钩子、改尺寸、批量出件时使用。Generates watertight STLs + previews with manifold3d.
license: MIT
compatibility: Python 3.9+; manifold3d, trimesh, numpy, opencv-python; Windows/macOS/Linux
---

# 洞洞板配件生成器

一套针对**方孔洞洞板**的参数化建模工具：选类型、给尺寸、生成 STL 和预览图。内置 10 个现役预设，也可以完全自定义。

## 适用条件（先核对）

| 项目 | 要求 |
|---|---|
| 孔型 | **10 × 10 mm 方孔**（不是圆孔） |
| 孔中心距 | **38 mm**（净距 28 + 孔宽 10），横竖相同 |
| 板厚 | 1.0–2.0 mm（按 1.5 设计） |

不适用于宜家 Skadis（16 mm 圆孔）、5 mm 圆孔板或其他孔距的方孔板。**不确定时先让用户实测孔宽、孔边净距和板厚**；如果三项对不上，停止并说明这套挂舌不通用。

## 工作方式

本技能根目录 = `SKILL.md` 所在目录。所有命令在该目录执行；如果运行环境不会自动切目录，先 `cd` 到技能根目录。不要假定固定安装路径。

```bash
# 查看内置预设
python scripts/pegboard.py list

# 一键生成现役件（输出 STL + 正/背面预览）
python scripts/pegboard.py build --preset basket --out out

# 自定义：190 宽、每排 3 钩
python scripts/pegboard.py build --type shelf --width 190 --depth 90 \
  --height 95 --hook-count 3 --out out
```

依赖：`pip install -r requirements.txt`。缺少 `manifold3d`/`trimesh` 时会提示；只列预设不需要建模依赖。

## 标准流程

1. **问清用途和约束**：放什么、大致宽度/深度/高度、是否需要挡边/分格/筒/杯、是否接近 200 mm 或更宽。不要一次问太多；用户已给尺寸就直接做。
2. **选类型**：
   - 平放工具/仪器 → `shelf`
   - 放线材、胶带、助焊剂等大杂物 → `basket`
   - 小零件分类 → `divider-box`
   - 竖插螺丝刀/钳子 → `tube-rack`
   - 单个圆杯 → `cup-holder`
   - 焊锡丝卷/胶带卷 → `spool-holder`
3. **生成**：优先用 `--preset` 复刻现役件；定制用 `--type` + 尺寸，或 `--config` 读 JSON（`examples/` 有模板）。
4. **核对报告**：
   - `watertight` 必须为 `true`；
   - `volume_cm3`、`bounds_mm` 与预期一致；
   - 打开 `_front.png` / `_back.png` 看挂舌数量和朝向；
   - 不水密时退出码为 3，先检查参数，不要直接交付。
5. **交付**：给出 STL 绝对路径、外形尺寸、挂舌布置、打印建议（4 圈墙、20–25% gyroid、无需支撑、首件先打 `test-fit`），并提醒安装要上下两排同时对孔。

需要机器可读结果时加 `--json`；退出码：`0` 成功，`2` 参数不合法，`3` 模型不水密，`1` 运行环境错误。

## 参数速查

| 参数 | 说明 | 默认/规则 |
|---|---|---|
| `--width` | 外形宽度 | 必填；挂舌按 38 mm 网格布置 |
| `--depth` | 层板深度 | 按类型默认；shelf/basket/divider 90，spool 110 |
| `--height` | 背板高度 | 按类型默认；两排时 `H ≥ 20.5 + row_gap` |
| `--hook-xs` | 挂舌 X 坐标 | 必须是 38 的倍数，`|x| ≤ W/2 - 5.1` |
| `--hook-count` | 挂舌数量 | 自动选宽度内最大可用间距；奇数或偶数都可，但必须落在孔位 |
| `--hook-spacing` | 挂舌间距 | 38 的倍数；偶数钩需要半间距仍在孔位上 |
| `--rows` | 排数 | 默认 2；`1` 为单排 |
| `--row-gap` | 排距 | 默认自动：76（放得下优先）/ 38 |
| `--side-h` / `--front-h` | 侧板/前挡板高 | 高层板以上；不能高过背板 |
| `--notch-w` / `--notch-h` | 前挡板取物缺口 | 0 表示不开 |
| `--dividers` | 分格板 X 坐标 | `--dividers="-38,38"`；`divider-box` 默认 ±38 |
| `--tubes` | 筒架参数 | `--tubes="-24:10,0:12,24:15"`（中心X:内径） |
| `--cup-d` / `--cup-h` | 零件杯外径/高 | 默认 70 / 80 |
| `--post-y` / `--cone-r0/r1/h` | 锥轴位置与尺寸 | 默认 60 / 12 / 4 / 35 |
| `--out` | 输出目录 | `output` |
| `--name` | 文件名 | 自动按类型+尺寸 |
| `--no-preview` | 跳过 PNG | 批量/CI 时用 |
| `--json` | 输出 JSON 报告 | 便于后续处理 |

## 挂舌布置规则（必须遵守）

- X 坐标只能是 `0, ±38, ±76, ±114, …`；`|x| ≤ W/2 - 5.1`。
- 默认不写挂舌参数时，工具取宽度内**最外侧一对**钩。
- 想加密：`--hook-count 3` 或 `--hook-count 5`，工具会在宽度内自动选最大可用间距；也可用 `--hook-xs="-76,-38,0,38,76"` 精确指定。
- 重载/宽件优先加**中间**钩；但超过 8 个钩时安装对孔明显变难，先打 `test-fit`。
- 两排排距只能用 38 或 76；小件 38、大件 76。
- 不要为了“更牢”整体缩放模型：挂舌 8.2×5×4.2 必须保持原尺寸。

## 常用配方

```bash
# 200 宽收纳篮，每排 5 钩（重载）
python scripts/pegboard.py build --type basket --width 200 --depth 90 \
  --height 100 --side-h 50 --front-h 45 --notch-w 0 \
  --hook-xs="-76,-38,0,38,76" --out out

# 240 宽重载篮（7 钩/排，先验孔）
python scripts/pegboard.py build --config examples/basket-240x100x110.json --out out

# 分格盒：190 宽 3 格
python scripts/pegboard.py build --type divider-box --width 190 --depth 90 \
  --height 95 --dividers="-38,38" --out out

# 三筒工具架
python scripts/pegboard.py build --type tube-rack --width 120 --height 110 \
  --tubes="-30:10,0:12,30:16" --out out

# 零件杯
python scripts/pegboard.py build --type cup-holder --width 120 --height 110 \
  --cup-d 70 --cup-h 80 --out out
```

## 出错时怎么办

| 报错 | 处理 |
|---|---|
| 挂舌不在孔位 | 把 X 改成最近的 38 倍数；或改用 `--hook-count` 自动布置 |
| 挂舌超出背板 | 减小 `|x|`、减少钩数，或加大 `--width` |
| 高度放不下两排 | 加大 `--height`、把 `--row-gap` 改 38，或 `--rows 1` |
| 排距无效 | 只能是 38 / 76 等 38 的整数倍 |
| 模型不水密 | 检查极端参数（过薄的壁、缺口/分格板越界）；不要把退出码 3 的件交付 |
| 缺少依赖 | `pip install -r requirements.txt` |

## 安全与边界

- **不承诺承重**。挂舌是悬臂受力，实际强度取决于材料、打印参数、板厚和孔位磨损；重载先做小载测试。
- 新板/换板必须先打 `test-fit`，确认孔距、松紧和两排对孔。
- 只保证几何可装、可打印，不做强度仿真。
- 板面有横梁挡孔时，按实际可用孔位手动给 `hook-xs`，或改单排。
- 改脚本常量（`HOLE`/`GAP`/`THROAT`）后必须跑 `python scripts/self_test.py`。

设计依据、打印参数、安装细节见 `references/design-rules.md`。