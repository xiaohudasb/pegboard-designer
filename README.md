# pegboard-designer

**用一句话生成能打印的洞洞板配件。**

一个按 [Agent Skills](https://agentskills.io) 开放格式组织的技能：给 AI 一句「做一个 200 宽的收纳篮，每排多打几个钩」，它就会按孔距规则建模、校验、输出水密 STL 和正背面预览图 —— 不用再手改代码。

> 目标孔板：**10 × 10 mm 方孔 / 孔净距 28 mm / 中心距 38 mm / 板厚约 1.5 mm**
>
> Windows · macOS · Linux · Python 3.9+ · 任何支持 Agent Skills 的客户端

![配件全家福](assets/accessories-family.png)

## 痛点

洞洞板配件最麻烦的不是建模，是**对孔**：

- 挂舌位置必须落在 38 mm 网格上，差 1 mm 就装不进；
- 两排挂舌要同时对孔，排距还必须是孔距的整数倍；
- 宽度、钩数、排距、背板高度互相约束，试错一次就是一次打印。

这套工具把这些规则写进了生成器和校验里：参数不对直接报错，不会让你打完才发现装不上。

## 特性

- **6 种配件类型**：置物架、收纳篮、分格盒、工具筒架、零件杯、焊锡丝/胶带轴架
- **10 个内置预设**：完整复刻 v5 现役件，`--preset` 一键重出
- **参数化定制**：宽/深/高、侧板/前挡板、缺口、分格、筒径、杯径、锥轴、挂舌数量与排距
- **设计规则校验**：挂舌孔位、宽度、排距、下排高度、缺口/分格/筒/杯越界都会拦截
- **自动布置挂舌**：给数量即可，工具在宽度内自动选合法间距；也可精确指定 X 坐标
- **水密检查 + 预览**：输出 STL、正面/背面 PNG、体积/包围盒/水密报告
- **可复现**：同一参数得到同一模型；附带自检脚本核对 10 个预设体积

## 安装

### 前置要求

- Python 3.9+
- 依赖：
  ```bash
  python -m pip install -r requirements.txt
  ```
  `manifold3d`（CSG 建模）、`trimesh`（STL 导出）、`numpy`、`opencv-python`（预览渲染）

### 方式一：安装脚本（Windows / Claude Code）

```powershell
git clone https://github.com/xiaohudasb/pegboard-designer.git
cd pegboard-designer
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

默认安装到：

```text
%USERPROFILE%\.claude\skills\pegboard-designer
```

安装到其他 Agent Skills 客户端：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Dest "C:\path\to\skills\pegboard-designer"
```

最后一级目录必须是 `pegboard-designer`，与技能名一致。

### 方式二：手动安装

```bash
git clone https://github.com/xiaohudasb/pegboard-designer.git
cd pegboard-designer
# Claude Code（按你的客户端替换技能目录）
dest="$HOME/.claude/skills/pegboard-designer"
mkdir -p "$dest"
cp -r SKILL.md scripts references examples requirements.txt "$dest"/
```

安装后重开会话。客户端是否自动触发由客户端决定；不自动触发时，直接把 `SKILL.md` 的内容加入对话，或手动执行下面命令。

## 快速开始

在仓库 / 技能根目录执行：

```bash
# 看有哪些预设
python scripts/pegboard.py list

# 复刻 200×90 收纳篮（每排 5 钩）
python scripts/pegboard.py build --preset basket --out out

# 自定义 190 宽置物架，每排 3 钩
python scripts/pegboard.py build --type shelf --width 190 --depth 90 \
  --height 95 --hook-count 3 --out out

# 从配置文件生成
python scripts/pegboard.py build --config examples/basket-240x100x110.json --out out
```

输出：

```text
out/basket_200x90x100.stl
out/basket_200x90x100_front.png
out/basket_200x90x100_back.png
```

终端报告会给出体积、是否水密、包围盒、挂舌坐标和排距。加 `--json` 可得到机器可读结果。

## 内置预设

| 预设 | 类型 | 外形 W×D×H (mm) | 挂舌 | 体积 |
|---|---|---|---|---|
| `test-fit` | shelf | 114×30×90 | 2 排 × 2 钩，排距 38 | 60.2 cm³ |
| `shelf-small` | shelf | 152×70×85 | 2 排 × 2 钩，排距 38 | 105.8 cm³ |
| `shelf-medium` | shelf | 190×90×95 | 2 排 × 2 钩，排距 38 | 155.6 cm³ |
| `shelf-large` | shelf | 228×130×115 | 2 排 × 3 钩，排距 76 | 244.9 cm³ |
| `divider-box` | divider-box | 190×90×95 | 2 排 × 2 钩，排距 38 | 161.0 cm³ |
| `tube-rack` | tube-rack | 150×24×120 | 2 排 × 2 钩，排距 76 | 107.0 cm³ |
| `cup-holder` | cup-holder | 120×φ70×110 | 2 排 × 2 钩，排距 76 | 102.3 cm³ |
| `spool-holder` | spool-holder | 130×110×110 | 2 排 × 2 钩，排距 76 | 133.7 cm³ |
| `basket` | basket | 200×90×100 | 2 排 × 5 钩，排距 76 | 219.7 cm³ |
| `multimeter-tray` | shelf | 200×130×110 | 2 排 × 2 钩，排距 76 | 241.6 cm³ |

## 自定义

### 命令行

```bash
# 240 宽收纳篮，7 钩/排（重载；先打验孔件）
python scripts/pegboard.py build --type basket --width 240 --depth 100 \
  --height 110 --side-h 60 --front-h 50 --notch-w 0 \
  --hook-xs="-114,-76,-38,0,38,76,114" --out out

# 190 宽 3 格分格盒
python scripts/pegboard.py build --type divider-box --width 190 --depth 90 \
  --height 95 --dividers="-38,38" --out out

# 三筒工具架
python scripts/pegboard.py build --type tube-rack --width 120 --height 110 \
  --tubes="-30:10,0:12,30:16" --out out
```

> `--hook-xs` 含负号时请用等号形式（`--hook-xs="-76,0,76"`），避免被当成命令行选项。

### JSON 配置

完整参数适合复用、版本管理或让 AI 生成：

```json
{
  "name": "my_shelf_190x90x95",
  "type": "shelf",
  "width": 190,
  "depth": 90,
  "height": 95,
  "side_h": 16,
  "front_h": 10,
  "notch_w": 56,
  "notch_h": 4,
  "hooks": [-76, 0, 76],
  "rows": 2,
  "row_gap": 38
}
```

```bash
python scripts/pegboard.py build --config my_shelf.json --out out
```

更多模板见 `examples/`。

## 设计规范（摘要）

完整规范见 [`references/design-rules.md`](references/design-rules.md)。

![挂舌剖面](assets/hook-section.png)

- 挂舌：**8.2 宽 × 5 高 × 4.2 深**；方孔左右各留 0.9；防脱唇 3.5 高 × 2.0 厚。
- 喉深 2.2，适配 1.0–2.0 mm 板厚。
- 挂舌 X 必须是 38 的整数倍，且 `|x| ≤ W/2 - 5.1`。
- 默认双排；排距 38（小件）或 76（大件/重件），均为孔距倍数。
- 两排都放得下：`H ≥ 20.5 + row_gap`；工具会自动选 76→38，放不下就报错。
- 安装：上下两排同时穿入 → 放平 → 下落约 5 mm；拆卸上抬 3.5 mm。

![双排对位](assets/two-rows.png)

### 挂舌数量怎么选

- 默认 2 钩/排，200 mm 宽的托架/篮子已够用。
- 装线材、胶带等重物，或背板中间外弓：加到 3 钩/排，优先加中间钩。
- 更宽/更重：5 钩/排（38 等距）。
- 超过 8 个钩，安装对孔明显变难；先打 `test-fit` 验孔件。

![收纳篮背面 10 钩](assets/basket-back.png)

## 输出与报告

```text
$ python scripts/pegboard.py build --preset basket --out out
[OK] STL: .../out/basket_200x90x100.stl
     预览: .../out/basket_200x90x100_front.png
     预览: .../out/basket_200x90x100_back.png
     体积 219.8 cm³ | 水密 是 | 外形 200×90×100 mm
     挂舌 2 排 × 5 个 | x = -76, -38, 0, 38, 76 | 排距 76 mm
     注意: 2 排共 10 个挂舌，需同时对准孔位；建议先打印 test-fit 验孔件确认松紧
```

| 退出码 | 含义 |
|---|---|
| `0` | 成功 |
| `2` | 参数不符合设计规则（有具体提示） |
| `3` | 模型不水密（不要交付） |
| `1` | 运行环境/依赖错误 |

## 自检

```bash
python scripts/self_test.py
```

会用 CLI 生成全部 10 个预设（不渲染预览），核对体积与水密性，并确认 5 类非法参数会被拒绝。改动脚本后务必跑一遍；推送到 GitHub 后 `.github/workflows/self-test.yml` 会自动执行同一套检查。

## 打印建议

- 姿态：层板/杯底/筒底贴床，背板竖立；不要自动“放平”。
- 0.4 喷嘴、0.2 层高、**4 圈墙**、20–25% gyroid、brim 5 mm。
- 挂舌下缘是 4.2 mm 短悬垂，正常冷却即可；筒架/杯/锥轴/收纳篮不需要支撑。
- PLA 够用；重载、耐蠕变用 PETG。挂舌别用层间强度低的丝绸/哑光料。
- 首件先打 `test-fit`（约 1 小时），确认孔距、松紧、两排对孔。

## 兼容性

| 项目 | 支持情况 |
|---|---|
| Windows 10/11 | ✅ 已测试 |
| macOS / Linux | ✅ 纯 Python，预期可用；预览依赖 OpenCV |
| Claude Code | ✅ 技能目录 `~/.claude/skills/pegboard-designer` |
| 其他 Agent Skills 客户端 | ✅ 将仓库内容放入该客户端技能目录 |
| 10×10 方孔 / 38 中心距 / 1.0–2.0 板厚 | ✅ 目标接口 |
| Skadis 16 mm 圆孔、其他孔距 | ❌ 不通用 |

## 已知限制

- **不提供承重等级**：挂舌是悬臂受力，实际强度取决于材料、打印参数、板厚和孔位磨损；重载先小载测试。
- 只做几何建模与校验，不做强度仿真/拓扑优化。
- 大模型预览使用纯 Python z-buffer，生成需要几秒到几十秒；批量出件可加 `--no-preview`。
- 板面有横梁/边框挡孔时，需要按实际可用孔位手动指定 `hooks`。
- 孔型/孔距不同请改脚本顶部常量，并重新跑自检；不要直接缩放 STL。

## 目录结构

```text
pegboard-designer/
├── SKILL.md                 # Agent Skill 入口（触发条件、流程、规则）
├── README.md
├── LICENSE                  # MIT
├── requirements.txt
├── install.ps1              # Windows 安装脚本
├── .gitignore
├── scripts/
│   ├── pegboard.py          # CLI + 参数化建模 + 校验 + 预览
│   └── self_test.py         # 预设体积/水密性与错误参数自检
├── references/
│   └── design-rules.md      # 孔距、挂舌、结构、打印、安装规范
├── examples/                # 可直接运行的 JSON 配置
├── assets/                  # README / 规范配图
└── .github/workflows/       # GitHub Actions 自检
```

## English

A portable Agent Skill that designs 3D-printable accessories for **10×10 mm square-hole pegboards with 38 mm pitch**. It wraps a parametric manifold3d generator with validation for hook placement, row spacing, panel thickness and part dimensions, then exports watertight STLs plus front/back previews. Ten presets reproduce the current v5 parts; any shelf, basket, divider box, tube rack, cup holder or spool holder can be customized by size and hook count. It refuses layouts that cannot physically fit the hole grid. No load rating is claimed — print a test-fit coupon first.

Install on Windows with `install.ps1` (defaults to Claude Code's skills directory) or copy the repository into any Agent Skills client's skills folder. Requires Python 3.9+ and `pip install -r requirements.txt`.

## License

[MIT](LICENSE)

---

如果它帮你省下了一次「打完发现装不上」的打印，欢迎点个 ⭐。