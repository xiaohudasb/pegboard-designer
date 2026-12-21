#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pegboard-designer — 10×10 方孔洞洞板参数化配件生成器

目标孔板：方孔 10×10 mm，孔净距 28 mm（中心距 38 mm），板厚约 1.5 mm。
输出：水密 STL（单位 mm）+ 正面/背面预览 PNG + 生成报告。

用法：
    python scripts/pegboard.py list
    python scripts/pegboard.py build --preset basket --out out
    python scripts/pegboard.py build --type shelf --width 190 --depth 90 \
        --height 95 --hook-count 3 --out out
    python scripts/pegboard.py build --config examples/shelf-190x90x95.json --out out

依赖：manifold3d, trimesh, numpy, opencv-python（预览可选）
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from copy import deepcopy

import numpy as np

try:
    import manifold3d as m3
except ImportError:  # 允许在未安装依赖时运行 list
    m3 = None

# ---------------- 设计参数（对应 10×10 方孔板） ----------------
HOLE = 10.0        # 方孔边长
GAP = 28.0         # 相邻孔净距（孔边到孔边）
PITCH = HOLE + GAP  # 孔中心距 = 38
PANEL_T = 1.5      # 参考板厚
THROAT = 2.2       # 挂舌喉深：适配 1.0–2.0 mm 板厚

TAB_W = HOLE - 1.8           # 挂舌宽 8.2（左右各留 0.9）
TAB_H = HOLE * 0.5           # 挂舌高 5
LIP_H = HOLE - TAB_H - 1.5   # 防脱唇高 3.5
LIP_T = 2.0                  # 防脱唇厚
TONGUE = THROAT + LIP_T      # 挂舌总深 4.2
CHAMFER = 0.8                # 导入倒角

BACK_T = 4.0       # 背板厚
FLOOR_T = 4.0      # 层板厚
SIDE_T = 4.0       # 侧板厚
SIDE_H = 16.0      # 默认侧板高（层板以上）
FRONT_T = 4.0      # 前挡板厚
FRONT_H = 10.0     # 默认前挡板高
NOTCH_W = 56.0     # 默认取物缺口宽
NOTCH_H = 4.0      # 缺口高
TOP_CH = 8.0       # 背板顶部 45° 倒角
HOOK_DROP = 14.0   # 顶排挂舌中心距背板顶端

TYPE_DEFAULTS = {
    "shelf": dict(depth=90.0, height=95.0, side_h=SIDE_H, front_h=FRONT_H,
                  notch_w=NOTCH_W, notch_h=NOTCH_H, dividers=[]),
    "basket": dict(depth=90.0, height=100.0, side_h=50.0, front_h=45.0,
                   notch_w=0.0, notch_h=NOTCH_H, dividers=[]),
    "divider-box": dict(depth=90.0, height=95.0, side_h=SIDE_H, front_h=FRONT_H,
                        notch_w=NOTCH_W, notch_h=NOTCH_H,
                        dividers=[-PITCH, PITCH]),
    "tube-rack": dict(height=120.0, tube_h=85.0, tube_wall=2.0,
                      tube_floor=2.5),
    "cup-holder": dict(height=110.0, cup_d=70.0, cup_h=80.0,
                       cup_wall=2.5, cup_floor=3.0),
    "spool-holder": dict(depth=110.0, height=110.0, post_y=60.0,
                         cone_r0=12.0, cone_r1=4.0, cone_h=35.0,
                         lip_h=10.0),
}

# 复刻 v5 的 10 个模型；expected_volume 用于自检（cm³）
PRESETS = {
    "test-fit": dict(label="00 验孔试装件", type="shelf",
                     width=114, depth=30, height=90,
                     hooks=[-PITCH, PITCH], rows=2, row_gap=PITCH,
                     expected_volume=60.2),
    "shelf-small": dict(label="01 置物架 小 152×70", type="shelf",
                        width=152, depth=70, height=85,
                        hooks=[-PITCH, PITCH], rows=2, row_gap=PITCH,
                        expected_volume=105.8),
    "shelf-medium": dict(label="02 置物架 中 190×90", type="shelf",
                         width=190, depth=90, height=95,
                         hooks=[-2 * PITCH, 2 * PITCH], rows=2, row_gap=PITCH,
                         expected_volume=155.6),
    "shelf-large": dict(label="03 置物架 大 228×130", type="shelf",
                        width=228, depth=130, height=115,
                        hooks=[-2 * PITCH, 0, 2 * PITCH], rows=2,
                        row_gap=2 * PITCH, expected_volume=244.9),
    "divider-box": dict(label="04 分格盒 190×90", type="divider-box",
                        width=190, depth=90, height=95,
                        hooks=[-2 * PITCH, 2 * PITCH], rows=2, row_gap=PITCH,
                        dividers=[-PITCH, PITCH], expected_volume=161.0),
    "tube-rack": dict(label="05 工具筒架 5 孔", type="tube-rack",
                      width=150, height=120, tube_h=85,
                      tubes=[[-48, 8], [-24, 10], [0, 12], [24, 15], [48, 18]],
                      hooks=[-PITCH, PITCH], rows=2, row_gap=2 * PITCH,
                      expected_volume=107.0),
    "cup-holder": dict(label="06 零件杯 70×80", type="cup-holder",
                       width=120, height=110, cup_d=70, cup_h=80,
                       hooks=[-PITCH, PITCH], rows=2, row_gap=2 * PITCH,
                       expected_volume=102.3),
    "spool-holder": dict(label="07 焊锡丝立轴架", type="spool-holder",
                         width=130, depth=110, height=110, post_y=60,
                         hooks=[-PITCH, PITCH], rows=2, row_gap=2 * PITCH,
                         expected_volume=133.7),
    "basket": dict(label="08 收纳篮 200×90（每排 5 钩）", type="basket",
                   width=200, depth=90, height=100, side_h=50, front_h=45,
                   notch_w=0,
                   hooks=[-2 * PITCH, -PITCH, 0, PITCH, 2 * PITCH],
                   rows=2, row_gap=2 * PITCH, expected_volume=219.7),
    "multimeter-tray": dict(label="09 万用表托架 200×130", type="shelf",
                            width=200, depth=130, height=110,
                            side_h=35, front_h=22, notch_w=0,
                            hooks=[-2 * PITCH, 2 * PITCH], rows=2,
                            row_gap=2 * PITCH, expected_volume=241.6),
}


class SpecError(ValueError):
    """参数不符合设计规则。"""


# ---------------- 基础几何 ----------------
def box(x0, x1, y0, y1, z0, z1):
    return m3.Manifold.cube([x1 - x0, y1 - y0, z1 - z0]) \
        .translate([x0, y0, z0])


def _ccw(pts):
    """保证多边形为逆时针，否则 CrossSection 会当成孔。"""
    p = np.asarray(pts, dtype=float)
    area = 0.5 * np.sum(p[:, 0] * np.roll(p[:, 1], -1)
                        - np.roll(p[:, 0], -1) * p[:, 1])
    return p if area > 0 else p[::-1]


def prism_x(points_yz, x0, x1):
    """YZ 平面多边形沿 X 拉伸（用于倒角切除）。"""
    cs = m3.CrossSection([_ccw(points_yz)])
    man = m3.Manifold.extrude(cs, x1 - x0)
    man = man.rotate([0, 0, 90]).rotate([0, 90, 0])
    return man.translate([x0, 0, 0])


def back_plate(W, H):
    """带顶部 45° 倒角的背板，Y:0..BACK_T。"""
    prof = [
        (-W / 2, 0), (W / 2, 0),
        (W / 2, H - TOP_CH), (W / 2 - TOP_CH, H),
        (-W / 2 + TOP_CH, H), (-W / 2, H - TOP_CH),
    ]
    man = m3.Manifold.extrude(
        m3.CrossSection([np.array(prof, dtype=float)]), BACK_T)
    return man.rotate([90, 0, 0]).translate([0, BACK_T, 0])


def hook(cx, zc):
    """方孔挂舌：水平舌 + 板后下垂防脱唇（L 形）。"""
    zt, zb = zc + TAB_H / 2, zc - TAB_H / 2
    tongue = box(cx - TAB_W / 2, cx + TAB_W / 2, -TONGUE, 1.0, zb, zt)
    lip = box(cx - TAB_W / 2, cx + TAB_W / 2, -TONGUE, -THROAT,
              zb - LIP_H, zb + 1.0)
    h = tongue + lip
    tri_top = [(-TONGUE, zt), (-TONGUE + CHAMFER, zt),
               (-TONGUE, zt - CHAMFER)]
    tri_bot = [(-TONGUE, zb - LIP_H), (-TONGUE + CHAMFER, zb - LIP_H),
               (-TONGUE, zb - LIP_H + CHAMFER)]
    xa, xb = cx - TAB_W / 2 - 1, cx + TAB_W / 2 + 1
    return h - prism_x(tri_top, xa, xb) - prism_x(tri_bot, xa, xb)


def attach_hooks(body, W, H, hooks, rows=1, gap=0.0):
    """把挂舌装到背板背面；rows 排，竖向排距 gap（PITCH 的整数倍）。"""
    if rows > 1:
        if gap <= 0:
            raise SpecError("多排挂舌必须给正的 row_gap")
        if abs(gap / PITCH - round(gap / PITCH)) > 1e-6:
            raise SpecError("挂舌排距必须是 PITCH 的整数倍")
    zc_top = H - HOOK_DROP
    for r in range(rows):
        zc = zc_top - r * gap
        if zc - (TAB_H / 2 + LIP_H) < 0.5:
            raise SpecError("下排挂舌低于背板底边")
        for hx in hooks:
            if abs(hx) + TAB_W / 2 > W / 2 - 1:
                raise SpecError("挂舌超出背板宽度")
            body += hook(hx, zc)
    return body


def shelf(W, D, H, hooks, dividers=(), side_h=SIDE_H, front_h=FRONT_H,
          notch_w=NOTCH_W, notch_h=NOTCH_H, hook_rows=1, hook_gap=0.0):
    """平面置物架 / 分格盒 / 收纳篮。"""
    body = box(-W / 2, W / 2, 0, D, 0, FLOOR_T)
    body += back_plate(W, H)
    body += box(-W / 2, -W / 2 + SIDE_T, 0, D,
                FLOOR_T - 1, FLOOR_T + side_h)
    body += box(W / 2 - SIDE_T, W / 2, 0, D,
                FLOOR_T - 1, FLOOR_T + side_h)
    body += box(-W / 2, W / 2, D - FRONT_T, D,
                FLOOR_T - 1, FLOOR_T + front_h)
    if notch_w > 0:
        body -= box(-notch_w / 2, notch_w / 2, D - FRONT_T - 1, D + 1,
                    FLOOR_T + front_h - notch_h, FLOOR_T + front_h + 1)
    for dx in dividers:
        body += box(dx - 1.5, dx + 1.5, BACK_T - 1, D - FRONT_T + 1,
                    FLOOR_T - 1, FLOOR_T + 11)
    return attach_hooks(body, W, H, hooks, hook_rows, hook_gap)


def tube_rack(W, H, tubes, tube_h=85.0, wall=2.0, floor_t=2.5,
              hooks=(-PITCH, PITCH), hook_rows=1, hook_gap=0.0):
    """多孔工具筒架：tubes = [(中心X, 内径), ...]。"""
    body = back_plate(W, H)
    for cx, dia in tubes:
        ro, ri = dia / 2 + wall, dia / 2
        cy = BACK_T + ri
        outer = m3.Manifold.cylinder(tube_h, ro, ro, 64) \
            .translate([cx, cy, 0])
        inner = m3.Manifold.cylinder(tube_h - floor_t + 1, ri, ri, 64) \
            .translate([cx, cy, floor_t])
        body += outer - inner
    return attach_hooks(body, W, H, hooks, hook_rows, hook_gap)


def cup_holder(W, H, cup_d=70.0, cup_h=80.0, wall=2.5, floor_t=3.0,
               hooks=(-PITCH, PITCH), hook_rows=1, hook_gap=0.0):
    """圆筒零件杯。"""
    body = back_plate(W, H)
    ro = cup_d / 2
    ri = cup_d / 2 - wall
    cy = BACK_T + ri
    outer = m3.Manifold.cylinder(cup_h, ro, ro, 96).translate([0, cy, 0])
    inner = m3.Manifold.cylinder(cup_h - floor_t + 1, ri, ri, 96) \
        .translate([0, cy, floor_t])
    body += outer - inner
    return attach_hooks(body, W, H, hooks, hook_rows, hook_gap)


def spool_holder(W, H, D=110.0, post_y=60.0, lip_h=10.0,
                 cone_h=35.0, cone_r0=12.0, cone_r1=4.0,
                 hooks=(-PITCH, PITCH), hook_rows=1, hook_gap=0.0):
    """立式焊锡丝 / 胶带轴架。"""
    body = box(-W / 2, W / 2, 0, D, 0, FLOOR_T) + back_plate(W, H)
    body += box(-W / 2, -W / 2 + SIDE_T, 0, D,
                FLOOR_T - 1, FLOOR_T + lip_h)
    body += box(W / 2 - SIDE_T, W / 2, 0, D,
                FLOOR_T - 1, FLOOR_T + lip_h)
    body += box(-W / 2, W / 2, D - FRONT_T, D,
                FLOOR_T - 1, FLOOR_T + lip_h)
    body -= box(-4, 4, D - FRONT_T - 1, D + 1,
                FLOOR_T + lip_h - 6, FLOOR_T + lip_h + 1)
    body += m3.Manifold.cylinder(cone_h, cone_r0, cone_r1, 64) \
        .translate([0, post_y, FLOOR_T])
    return attach_hooks(body, W, H, hooks, hook_rows, hook_gap)


# ---------------- 参数归一化与校验 ----------------
def _as_float(value, name):
    try:
        f = float(value)
    except (TypeError, ValueError):
        raise SpecError(f"{name} 必须是数字，收到 {value!r}")
    if not math.isfinite(f):
        raise SpecError(f"{name} 必须是有限数字")
    return f


def _as_int(value, name):
    f = _as_float(value, name)
    if abs(f - round(f)) > 1e-9:
        raise SpecError(f"{name} 必须是整数，收到 {value!r}")
    return int(round(f))


def _is_pitch_multiple(v):
    return abs(v / PITCH - round(v / PITCH)) <= 1e-6


def max_hook_x(W):
    """挂舌中心允许的最大 |x|。"""
    return W / 2 - 1 - TAB_W / 2


def default_hook_xs(W):
    """宽度内最外侧的一对挂舌；太窄时退回中心单钩。"""
    max_x = max_hook_x(W)
    k = int(math.floor(max_x / PITCH + 1e-9))
    if k < 0:
        raise SpecError(
            f"宽度 {W:g} 太窄，放不下挂舌（至少约 "
            f"{2 * (TAB_W / 2 + 1):.0f} mm）")
    return [-k * PITCH, k * PITCH] if k > 0 else [0.0]


def centered_xs(count, spacing):
    """以 0 为中心、间距 spacing 的等距挂舌坐标。"""
    if count < 1:
        raise SpecError("挂舌数量至少为 1")
    return [(i - (count - 1) / 2) * spacing for i in range(count)]


def auto_spacing(W, count):
    """在宽度内为 count 个挂舌选最大可用间距（PITCH 的整数倍）。"""
    if count == 1:
        return PITCH
    max_x = max_hook_x(W)
    k_max = int(math.floor(max_x / PITCH)) + 1
    for k in range(k_max, 0, -1):
        spacing = k * PITCH
        xs = centered_xs(count, spacing)
        if all(_is_pitch_multiple(x) and abs(x) <= max_x + 1e-9
               for x in xs):
            return spacing
    raise SpecError(
        f"宽度 {W:g} 放不下 {count} 个等距挂舌；减少数量或加大宽度")


def auto_row_gap(H):
    """两排时优先用 76（隔一排孔），放不下则退到 38。"""
    for gap in (2 * PITCH, PITCH):
        if H - HOOK_DROP - gap - (TAB_H / 2 + LIP_H) >= 0.5 - 1e-9:
            return gap
    raise SpecError(
        "高度放不下两排挂舌：加大 height，或改用 --rows 1 / 单排")


def _parse_float_list(text, name):
    parts = [p.strip() for p in str(text).replace("，", ",").split(",")
             if p.strip()]
    if not parts:
        raise SpecError(f"{name} 不能为空")
    return [_as_float(p, name) for p in parts]


def _parse_tubes(value):
    if isinstance(value, str):
        items = [p.strip() for p in value.replace("，", ",").split(",")
                 if p.strip()]
    else:
        items = list(value or [])
    if not items:
        raise SpecError("tube-rack 需要 tubes，例如 \"-24:10,0:12,24:15\"")
    tubes = []
    for item in items:
        if isinstance(item, str):
            try:
                cx, dia = item.split(":")
            except ValueError:
                raise SpecError(f"筒参数 {item!r} 应写成 中心X:内径")
            tubes.append([_as_float(cx, "tubes.x"),
                          _as_float(dia, "tubes.dia")])
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            tubes.append([_as_float(item[0], "tubes.x"),
                          _as_float(item[1], "tubes.dia")])
        else:
            raise SpecError(f"筒参数 {item!r} 格式不对")
    return tubes


def normalize_spec(raw):
    """补默认值、解析高级字段并执行设计规则校验。"""
    if not isinstance(raw, dict):
        raise SpecError("配置根节点必须是 JSON 对象")
    spec = deepcopy(raw)
    typ = spec.get("type")
    if typ not in TYPE_DEFAULTS:
        raise SpecError(
            f"未知 type: {typ!r}；可选：{', '.join(TYPE_DEFAULTS)}")
    for key, value in TYPE_DEFAULTS[typ].items():
        spec.setdefault(key, deepcopy(value))

    if spec.get("width") is None:
        raise SpecError("必须提供 width（外形宽度，mm）")
    W = _as_float(spec["width"], "width")
    H = _as_float(spec["height"], "height")
    if W <= 0 or H <= 0:
        raise SpecError("width / height 必须大于 0")
    spec["width"], spec["height"] = W, H

    if typ in ("tube-rack", "cup-holder"):
        spec["depth"] = None
    else:
        if spec.get("depth") is None:
            raise SpecError("该类型必须提供 depth（层板深度，mm）")
        D = _as_float(spec["depth"], "depth")
        if D <= 0:
            raise SpecError("depth 必须大于 0")
        spec["depth"] = D

    # ---- 挂舌横向布置 ----
    xs = spec.get("hooks")
    if xs is None:
        xs = default_hook_xs(W)
    elif isinstance(xs, str):
        xs = _parse_float_list(xs, "hooks")
    elif isinstance(xs, (int, float)):
        count = _as_int(xs, "hooks")
        xs = centered_xs(count, auto_spacing(W, count))
    elif isinstance(xs, (list, tuple)):
        if not xs:
            raise SpecError("hooks 不能为空")
        xs = [_as_float(x, "hooks") for x in xs]
    else:
        raise SpecError("hooks 必须是坐标列表、逗号字符串或数量")
    xs = sorted({round(x, 6) for x in xs})
    max_x = max_hook_x(W)
    for x in xs:
        if not _is_pitch_multiple(x):
            nearest = round(x / PITCH) * PITCH
            raise SpecError(
                f"挂舌 x={x:g} 不在孔位上：必须是 {PITCH:g} mm 的整数倍"
                f"（最近可用值 {nearest:g}）")
        if abs(x) > max_x + 1e-9:
            raise SpecError(
                f"挂舌 x={x:g} 超出背板：W={W:g} 时 |x| 最大 "
                f"{max_x:.1f} mm（即 ±{int(max_x // PITCH) * PITCH:g}）")
    spec["hooks"] = xs

    # ---- 挂舌纵向布置 ----
    rows = _as_int(spec.get("rows", 2), "rows")
    if rows not in (1, 2):
        raise SpecError("rows 只能是 1 或 2")
    if rows == 2:
        gap = spec.get("row_gap")
        if gap is None:
            gap = auto_row_gap(H)
        gap = _as_float(gap, "row_gap")
        if gap <= 0 or not _is_pitch_multiple(gap):
            raise SpecError(
                f"row_gap={gap:g} 无效：必须是 {PITCH:g} mm 的正整数倍"
                f"（常用 {PITCH:g} 或 {2 * PITCH:g}）")
        lowest = H - HOOK_DROP - gap - (TAB_H / 2 + LIP_H)
        if lowest < 0.5 - 1e-9:
            raise SpecError(
                f"下排挂舌低于背板底边（余量 {lowest:.1f} mm）："
                f"加大 height 或减小 row_gap")
    else:
        gap = 0.0
    spec["rows"], spec["row_gap"] = rows, gap

    # ---- 分类型校验 ----
    warnings = []
    if typ in ("shelf", "basket", "divider-box"):
        D = spec["depth"]
        if D < BACK_T + FRONT_T + 4:
            raise SpecError("depth 太小：至少 12 mm（背板 4 + 前挡板 4）")
        side_h = _as_float(spec["side_h"], "side_h")
        front_h = _as_float(spec["front_h"], "front_h")
        if side_h < 0 or front_h < 0:
            raise SpecError("side_h / front_h 不能为负")
        if FLOOR_T + side_h > H + 1e-9:
            raise SpecError("side_h 太高：侧板顶超过背板高度")
        if FLOOR_T + front_h > H + 1e-9:
            raise SpecError("front_h 太高：前挡板顶超过背板高度")
        spec["side_h"], spec["front_h"] = side_h, front_h
        notch_w = _as_float(spec["notch_w"], "notch_w")
        notch_h = _as_float(spec["notch_h"], "notch_h")
        if notch_w < 0 or notch_h < 0:
            raise SpecError("notch_w / notch_h 不能为负")
        if notch_w > 0:
            if notch_w >= W - 2 * SIDE_T - 2:
                raise SpecError("notch_w 太宽：超过前挡板可用宽度")
            if notch_h > front_h + 1e-9:
                raise SpecError("notch_h 不能大于 front_h")
            if notch_h <= 0:
                raise SpecError("开了缺口就必须给正的 notch_h")
        spec["notch_w"], spec["notch_h"] = notch_w, notch_h

        divs = spec.get("dividers") or []
        if isinstance(divs, str):
            divs = _parse_float_list(divs, "dividers")
        divs = sorted({round(_as_float(x, "dividers"), 6) for x in divs})
        for dx in divs:
            if abs(dx) + 1.5 > W / 2 - SIDE_T - 0.5 + 1e-9:
                raise SpecError(
                    f"分格板 x={dx:g} 太靠边：需 |x| ≤ "
                    f"{W / 2 - SIDE_T - 2:.1f} mm")
        for a, b in zip(divs, divs[1:]):
            if b - a < 8:
                raise SpecError(
                    f"分格板 {a:g} 与 {b:g} 间距太小（< 8 mm）")
        spec["dividers"] = divs

    elif typ == "tube-rack":
        tubes = _parse_tubes(spec.get("tubes"))
        tube_h = _as_float(spec["tube_h"], "tube_h")
        wall = _as_float(spec["tube_wall"], "tube_wall")
        floor_t = _as_float(spec["tube_floor"], "tube_floor")
        if wall < 1.2:
            raise SpecError("tube_wall 至少 1.2 mm")
        if tube_h <= floor_t + 5:
            raise SpecError("tube_h 太小")
        for cx, dia in tubes:
            if dia < 3:
                raise SpecError(f"筒内径 {dia:g} 太小（至少 3 mm）")
            if abs(cx) + dia / 2 + wall > W / 2 - 0.5 + 1e-9:
                raise SpecError(
                    f"筒 x={cx:g}、内径 {dia:g} 超出宽度："
                    f"|x| + 内径/2 + 壁厚 必须 ≤ {W / 2 - 0.5:.1f} mm")
        for i in range(len(tubes)):
            for j in range(i + 1, len(tubes)):
                cx1, d1 = tubes[i]
                cx2, d2 = tubes[j]
                overlap = (d1 + d2) / 2 + 2 * wall - abs(cx2 - cx1)
                if overlap > 1e-9:
                    warnings.append(
                        f"筒 x={cx1:g} 与 x={cx2:g} 的筒壁会融合"
                        f"（外壁重叠 {overlap:.1f} mm）")
        if tube_h > H:
            warnings.append("筒高超过背板高度，顶部没有背板支撑")
        spec["tubes"] = tubes
        spec["tube_h"], spec["tube_wall"] = tube_h, wall
        spec["tube_floor"] = floor_t

    elif typ == "cup-holder":
        cup_d = _as_float(spec["cup_d"], "cup_d")
        cup_h = _as_float(spec["cup_h"], "cup_h")
        wall = _as_float(spec["cup_wall"], "cup_wall")
        floor_t = _as_float(spec["cup_floor"], "cup_floor")
        if cup_d / 2 > W / 2 - 2 + 1e-9:
            raise SpecError(
                f"杯外径 {cup_d:g} 太大：W={W:g} 时外径需 ≤ {W - 4:g} mm")
        if H + 1e-9 < cup_h:
            raise SpecError(
                f"height={H:g} 小于 cup_h={cup_h:g}：杯顶会高出背板")
        if wall < 1.2 or cup_d / 2 - wall < 1:
            raise SpecError("杯壁太薄或内径太小")
        if cup_h <= floor_t + 5:
            raise SpecError("cup_h 太小")
        spec["cup_d"], spec["cup_h"] = cup_d, cup_h
        spec["cup_wall"], spec["cup_floor"] = wall, floor_t

    elif typ == "spool-holder":
        D = spec["depth"]
        post_y = _as_float(spec["post_y"], "post_y")
        cone_r0 = _as_float(spec["cone_r0"], "cone_r0")
        cone_r1 = _as_float(spec["cone_r1"], "cone_r1")
        cone_h = _as_float(spec["cone_h"], "cone_h")
        lip_h = _as_float(spec["lip_h"], "lip_h")
        if cone_r0 <= cone_r1:
            raise SpecError("cone_r0 必须大于 cone_r1（锥轴需要上小下大）")
        if post_y - cone_r0 < BACK_T - 1:
            raise SpecError("锥轴太靠后，会切进背板：增大 post_y")
        if post_y + cone_r0 > D - 1:
            raise SpecError("锥轴超出层板前缘：减小 post_y 或加大 depth")
        if FLOOR_T + cone_h > H + 1e-9:
            raise SpecError("锥轴顶超过背板高度：减小 cone_h 或加大 height")
        if lip_h < 0:
            raise SpecError("lip_h 不能为负")
        spec["post_y"], spec["cone_r0"] = post_y, cone_r0
        spec["cone_r1"], spec["cone_h"] = cone_r1, cone_h
        spec["lip_h"] = lip_h

    total_hooks = len(spec["hooks"]) * rows
    if total_hooks >= 8:
        warnings.append(
            f"{rows} 排共 {total_hooks} 个挂舌，需同时对准孔位；"
            f"建议先打印 test-fit 验孔件确认松紧")
    if typ == "shelf" and spec.get("side_h", 0) > 60:
        warnings.append("side_h 很高，注意侧板与背板的连接强度")
    spec["warnings"] = warnings
    return spec


# ---------------- 建模 ----------------
def require_manifold():
    if m3 is None:
        raise RuntimeError(
            "缺少 manifold3d。请先运行：pip install -r requirements.txt")


def build_mesh(spec):
    require_manifold()
    typ = spec["type"]
    hooks = spec["hooks"]
    rows, gap = spec["rows"], spec["row_gap"]
    if typ in ("shelf", "basket", "divider-box"):
        return shelf(spec["width"], spec["depth"], spec["height"], hooks,
                     dividers=spec["dividers"],
                     side_h=spec["side_h"], front_h=spec["front_h"],
                     notch_w=spec["notch_w"], notch_h=spec["notch_h"],
                     hook_rows=rows, hook_gap=gap)
    if typ == "tube-rack":
        return tube_rack(spec["width"], spec["height"], spec["tubes"],
                         tube_h=spec["tube_h"], wall=spec["tube_wall"],
                         floor_t=spec["tube_floor"],
                         hooks=hooks, hook_rows=rows, hook_gap=gap)
    if typ == "cup-holder":
        return cup_holder(spec["width"], spec["height"],
                          cup_d=spec["cup_d"], cup_h=spec["cup_h"],
                          wall=spec["cup_wall"], floor_t=spec["cup_floor"],
                          hooks=hooks, hook_rows=rows, hook_gap=gap)
    if typ == "spool-holder":
        return spool_holder(spec["width"], spec["height"],
                            D=spec["depth"], post_y=spec["post_y"],
                            lip_h=spec["lip_h"], cone_h=spec["cone_h"],
                            cone_r0=spec["cone_r0"],
                            cone_r1=spec["cone_r1"],
                            hooks=hooks, hook_rows=rows, hook_gap=gap)
    raise SpecError(f"未实现的类型: {typ}")


def to_trimesh(man):
    import trimesh
    mesh = man.to_mesh()
    V = np.asarray(mesh.vert_properties)[:, :3]
    F = np.asarray(mesh.tri_verts)
    return trimesh.Trimesh(vertices=V, faces=F, process=True)


# ---------------- 预览渲染 ----------------
def render_mesh(meshes, path, size=(1000, 800), az=-35, el=-26,
                bg=(246, 248, 250), color=(196, 120, 52), ss=2):
    """正交投影 + z-buffer 渲染；meshes: [(trimesh, translate_x), ...]。"""
    try:
        import cv2
    except ImportError:
        raise RuntimeError(
            "预览需要 opencv-python；请安装，或加 --no-preview 跳过预览")

    allV, allF, off = [], [], 0
    for tm, tx in meshes:
        V = np.asarray(tm.vertices, dtype=float) + np.array([tx, 0, 0])
        allV.append(V)
        allF.append(np.asarray(tm.faces) + off)
        off += len(V)
    V = np.vstack(allV)
    F = np.vstack(allF)
    V -= (V.min(0) + V.max(0)) / 2

    a, e = np.radians(az), np.radians(el)
    Rz = np.array([[np.cos(a), -np.sin(a), 0],
                   [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    Rx = np.array([[1, 0, 0], [0, np.cos(e), -np.sin(e)],
                   [0, np.sin(e), np.cos(e)]])
    Vr = V @ Rz.T @ Rx.T

    W, H = int(size[0] * ss), int(size[1] * ss)
    uv = Vr[:, [0, 2]]
    mn, mx = uv.min(0), uv.max(0)
    scale = min((W - 140 * ss) / (mx[0] - mn[0]),
                (H - 140 * ss) / (mx[1] - mn[1]))
    uv = (uv - (mn + mx) / 2) * scale
    sx = uv[:, 0] + W / 2
    sy = H / 2 - uv[:, 1]
    depth = Vr[:, 1]

    tri = Vr[F]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ln = np.linalg.norm(n, axis=1)
    ln[ln == 0] = 1
    n /= ln[:, None]
    light = np.array([-0.30, 0.80, 0.52])
    light /= np.linalg.norm(light)
    shade = 0.42 + 0.58 * np.clip(n @ light, 0, 1)
    base = np.array(color, dtype=float)

    img = np.empty((H, W, 3), np.uint8)
    img[:] = bg
    zbuf = np.full((H, W), -1e12, np.float32)

    for i, f in enumerate(F):
        x, y, z = sx[f], sy[f], depth[f]
        x0, x1 = int(np.floor(x.min())), int(np.ceil(x.max()))
        y0, y1 = int(np.floor(y.min())), int(np.ceil(y.max()))
        x0, y0 = max(x0, 0), max(y0, 0)
        x1, y1 = min(x1, W - 1), min(y1, H - 1)
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5,
                             np.arange(y0, y1 + 1) + 0.5)
        d = (x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0])
        if abs(d) < 1e-9:
            continue
        w0 = ((x[1] - xs) * (y[2] - ys)
              - (x[2] - xs) * (y[1] - ys)) / d
        w1 = ((x[2] - xs) * (y[0] - ys)
              - (x[0] - xs) * (y[2] - ys)) / d
        w2 = 1 - w0 - w1
        m = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        if not m.any():
            continue
        zz = w0 * z[0] + w1 * z[1] + w2 * z[2]
        sub = zbuf[y0:y1 + 1, x0:x1 + 1]
        upd = m & (zz > sub)
        if upd.any():
            sub[upd] = zz[upd]
            c = tuple(int(v) for v in (base * shade[i]).clip(0, 255))
            img[y0:y1 + 1, x0:x1 + 1][upd] = c

    img = cv2.resize(img, tuple(size), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise RuntimeError("PNG 编码失败")
    with open(path, "wb") as f:
        f.write(buf.tobytes())


# ---------------- 输出 ----------------
def default_name(spec):
    typ = spec["type"].replace("-", "_")
    W = int(round(spec["width"]))
    H = int(round(spec["height"]))
    if spec["depth"] is None:
        return f"{typ}_{W}x{H}"
    return f"{typ}_{W}x{int(round(spec['depth']))}x{H}"


def safe_name(name):
    name = str(name).strip()
    name = re.sub(r'[\\/:*?"<>|\s]+', "_", name).strip("._")
    return name or "model"


def save_outputs(spec, out_dir, name, previews=True):
    import trimesh  # noqa: F401  (确认依赖存在)

    man = build_mesh(spec)
    tm = to_trimesh(man)
    os.makedirs(out_dir, exist_ok=True)
    stl_path = os.path.join(out_dir, name + ".stl")
    tm.export(stl_path)

    preview_paths = []
    if previews:
        front = os.path.join(out_dir, name + "_front.png")
        back = os.path.join(out_dir, name + "_back.png")
        render_mesh([(tm, 0)], front, size=(1000, 800), az=-35, el=-26)
        render_mesh([(tm, 0)], back, size=(1000, 800), az=148, el=-20)
        preview_paths = [front, back]

    vol = man.volume() / 1000.0
    b = tm.bounds
    return {
        "name": name,
        "type": spec["type"],
        "stl": os.path.abspath(stl_path),
        "previews": [os.path.abspath(p) for p in preview_paths],
        "volume_cm3": round(float(vol), 2),
        "watertight": bool(tm.is_watertight),
        "bounds_mm": [[round(float(v), 2) for v in b[0]],
                      [round(float(v), 2) for v in b[1]]],
        "hooks": spec["hooks"],
        "rows": spec["rows"],
        "row_gap": spec["row_gap"],
        "warnings": spec.get("warnings", []),
        "spec": {k: v for k, v in spec.items() if k != "warnings"},
    }


def print_report(rep):
    print(f"[OK] STL: {rep['stl']}")
    for p in rep["previews"]:
        print(f"     预览: {p}")
    dims = rep["spec"]
    W, D, H = dims["width"], dims["depth"], dims["height"]
    size = f"{W:g}×{H:g}" if D is None else f"{W:g}×{D:g}×{H:g}"
    print(f"     体积 {rep['volume_cm3']:.1f} cm³ | "
          f"水密 {'是' if rep['watertight'] else '否'} | 外形 {size} mm")
    xs = ", ".join(f"{x:g}" for x in rep["hooks"])
    print(f"     挂舌 {rep['rows']} 排 × {len(rep['hooks'])} 个 | "
          f"x = {xs} | 排距 {rep['row_gap']:g} mm")
    for w in rep["warnings"]:
        print(f"     注意: {w}")


# ---------------- CLI ----------------
def make_parser():
    parser = argparse.ArgumentParser(
        prog="pegboard.py",
        description="10×10 方孔洞洞板（中心距 38 mm）参数化配件生成器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python scripts/pegboard.py list\n"
            "  python scripts/pegboard.py build --preset basket --out out\n"
            '  python scripts/pegboard.py build --type shelf --width 190 '
            "--depth 90 --height 95 --hook-count 3 --out out\n"
            "  python scripts/pegboard.py build --config "
            "examples/shelf-190x90x95.json --out out\n"
        ))
    parser.add_argument("--version", action="version",
                        version="pegboard-designer 1.0.0")

    sub = parser.add_subparsers(dest="command", required=True)

    lp = sub.add_parser("list", help="列出内置预设")
    lp.add_argument("--json", action="store_true", help="输出 JSON")

    bp = sub.add_parser("build", help="生成 STL 与预览")
    src = bp.add_mutually_exclusive_group()
    src.add_argument("--preset", choices=sorted(PRESETS),
                     help="使用内置预设")
    src.add_argument("--config", help="完整 JSON 配置文件")
    src.add_argument("--type", choices=sorted(TYPE_DEFAULTS),
                     help="自定义类型")

    bp.add_argument("--width", type=float, help="外形宽度 mm")
    bp.add_argument("--depth", type=float, help="层板深度 mm")
    bp.add_argument("--height", type=float, help="背板高度 mm")
    bp.add_argument("--hook-xs", help='挂舌 x 坐标，如 "-76,0,76"')
    bp.add_argument("--hook-count", type=int, help="挂舌数量（自动等距）")
    bp.add_argument("--hook-spacing", type=float,
                    help=f"挂舌间距 mm（{PITCH:g} 的倍数；默认自动）")
    bp.add_argument("--rows", type=int, help="挂舌排数 1 或 2（默认 2）")
    bp.add_argument("--row-gap", type=float, help="两排排距 mm（默认自动）")
    bp.add_argument("--side-h", type=float, help="侧板高（层板以上）")
    bp.add_argument("--front-h", type=float, help="前挡板高")
    bp.add_argument("--notch-w", type=float, help="前挡板取物缺口宽")
    bp.add_argument("--notch-h", type=float, help="缺口高")
    bp.add_argument("--dividers", help='分格板 x 坐标，如 "-38,38"')
    bp.add_argument("--tubes", help='筒架参数，如 "-24:10,0:12,24:15"')
    bp.add_argument("--tube-h", type=float, help="筒高 mm")
    bp.add_argument("--tube-wall", type=float, help="筒壁厚 mm")
    bp.add_argument("--cup-d", type=float, help="零件杯外径 mm")
    bp.add_argument("--cup-h", type=float, help="零件杯高 mm")
    bp.add_argument("--post-y", type=float, help="锥轴中心 Y mm")
    bp.add_argument("--cone-r0", type=float, help="锥轴底部半径 mm")
    bp.add_argument("--cone-r1", type=float, help="锥轴顶部半径 mm")
    bp.add_argument("--cone-h", type=float, help="锥轴高 mm")
    bp.add_argument("--lip-h", type=float, help="线轴架挡边高 mm")

    bp.add_argument("--name", help="输出文件名（不含扩展名）")
    bp.add_argument("--out", default="output", help="输出目录（默认 output）")
    bp.add_argument("--no-preview", action="store_true",
                    help="不生成预览 PNG")
    bp.add_argument("--json", action="store_true", help="输出 JSON 报告")
    return parser


GEOMETRY_ARGS = (
    "width", "depth", "height", "hook_xs", "hook_count", "hook_spacing",
    "rows", "row_gap", "side_h", "front_h", "notch_w", "notch_h",
    "dividers", "tubes", "tube_h", "tube_wall", "cup_d", "cup_h",
    "post_y", "cone_r0", "cone_r1", "cone_h", "lip_h",
)


def spec_from_args(args):
    if args.preset:
        for key in GEOMETRY_ARGS:
            if getattr(args, key) is not None:
                raise SpecError(
                    "--preset 模式不能再给几何参数；"
                    "要改尺寸请用 --type 或 --config")
        raw = deepcopy(PRESETS[args.preset])
        raw.pop("label", None)
        raw.pop("expected_volume", None)
        return raw

    if args.config:
        for key in GEOMETRY_ARGS:
            if getattr(args, key) is not None:
                raise SpecError(
                    "--config 模式不能再给几何参数；"
                    "请直接修改 JSON")
        try:
            with open(args.config, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except FileNotFoundError:
            raise SpecError(f"找不到配置文件: {args.config}")
        except json.JSONDecodeError as e:
            raise SpecError(f"配置文件不是合法 JSON: {e}")
        return raw

    if not args.type:
        raise SpecError("请指定 --preset、--config 或 --type")
    if args.width is None:
        raise SpecError("自定义模型必须提供 --width")
    raw = {"type": args.type, "width": args.width}
    if args.depth is not None:
        raw["depth"] = args.depth
    if args.height is not None:
        raw["height"] = args.height

    if args.hook_xs is not None and args.hook_count is not None:
        raise SpecError("--hook-xs 与 --hook-count 只能二选一")
    if args.hook_xs is not None:
        raw["hooks"] = _parse_float_list(args.hook_xs, "hook-xs")
    elif args.hook_count is not None:
        if args.hook_count < 1:
            raise SpecError("--hook-count 至少为 1")
        spacing = (args.hook_spacing if args.hook_spacing is not None
                   else auto_spacing(args.width, args.hook_count))
        raw["hooks"] = centered_xs(args.hook_count, spacing)
    elif args.hook_spacing is not None:
        raise SpecError("--hook-spacing 需要配合 --hook-count 使用")

    simple = {
        "rows": args.rows, "row_gap": args.row_gap,
        "side_h": args.side_h, "front_h": args.front_h,
        "notch_w": args.notch_w, "notch_h": args.notch_h,
        "tube_h": args.tube_h, "tube_wall": args.tube_wall,
        "cup_d": args.cup_d, "cup_h": args.cup_h,
        "post_y": args.post_y, "cone_r0": args.cone_r0,
        "cone_r1": args.cone_r1, "cone_h": args.cone_h,
        "lip_h": args.lip_h,
    }
    for key, value in simple.items():
        if value is not None:
            raw[key] = value
    if args.dividers is not None:
        raw["dividers"] = _parse_float_list(args.dividers, "dividers")
    if args.tubes is not None:
        raw["tubes"] = _parse_tubes(args.tubes)
    return raw


def cmd_list(as_json):
    rows = []
    for slug, p in PRESETS.items():
        hooks = p.get("hooks") or []
        item = {
            "preset": slug,
            "label": p["label"],
            "type": p["type"],
            "width": p["width"],
            "depth": p.get("depth"),
            "height": p["height"],
            "hooks": hooks,
            "rows": p.get("rows", 2),
            "row_gap": p.get("row_gap"),
            "expected_volume_cm3": p.get("expected_volume"),
        }
        rows.append(item)
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    print(f"{'预设':<16}{'说明':<28}{'类型':<14}{'外形':<16}挂舌")
    for it in rows:
        D = it["depth"]
        size = (f"{it['width']:g}×{it['height']:g}" if D is None
                else f"{it['width']:g}×{D:g}×{it['height']:g}")
        hooks = f"{it['rows']}排×{len(it['hooks'])}钩"
        print(f"{it['preset']:<16}{it['label']:<28}"
              f"{it['type']:<14}{size:<16}{hooks}")
    print("\n用法: python scripts/pegboard.py build --preset <预设> --out out")


def cmd_build(args):
    raw = spec_from_args(args)
    spec = normalize_spec(raw)
    name = safe_name(args.name or spec.get("name") or default_name(spec))
    rep = save_outputs(spec, args.out, name, previews=not args.no_preview)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print_report(rep)
    if not rep["watertight"]:
        print("警告: 模型不水密，请检查参数", file=sys.stderr)
        return 3
    return 0


def main(argv=None):
    parser = make_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            cmd_list(args.json)
            return 0
        return cmd_build(args)
    except SpecError as e:
        print(f"参数错误: {e}", file=sys.stderr)
        return 2
    except RuntimeError as e:
        print(f"运行失败: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"文件操作失败: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())