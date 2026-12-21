#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自检：用 CLI 生成全部预设（不渲染预览），核对体积/水密性，并验证错误参数会被拒绝。

运行：
    python scripts/self_test.py
退出码 0 表示全部通过。
"""

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.join(HERE, "pegboard.py")
sys.path.insert(0, HERE)
import pegboard  # noqa: E402


def run(args):
    return subprocess.run(
        [sys.executable, CLI] + args,
        capture_output=True, text=True, encoding="utf-8")


def main():
    failures = []
    with tempfile.TemporaryDirectory(prefix="pegboard-selftest-") as td:
        for slug, preset in pegboard.PRESETS.items():
            before = len(failures)
            r = run(["build", "--preset", slug, "--no-preview",
                     "--json", "--out", td])
            if r.returncode != 0:
                failures.append(
                    f"{slug}: 退出码 {r.returncode}: {r.stderr.strip()}")
                continue
            try:
                rep = json.loads(r.stdout)
            except json.JSONDecodeError as e:
                failures.append(f"{slug}: JSON 解析失败: {e}")
                continue
            expected = preset["expected_volume"]
            tol = max(0.2, expected * 0.01)
            if abs(rep["volume_cm3"] - expected) > tol:
                failures.append(
                    f"{slug}: 体积 {rep['volume_cm3']} cm³ "
                    f"偏离预期 {expected}±{tol:.1f}")
            if not rep["watertight"]:
                failures.append(f"{slug}: 模型不水密")
            if not os.path.isfile(rep["stl"]):
                failures.append(f"{slug}: STL 未生成")
            mark = "OK" if len(failures) == before else ".."
            print(f"  [{mark}] {slug:<16} "
                  f"{rep['volume_cm3']:.1f} cm³")

        invalid = [
            (["--type", "shelf", "--width", "120",
              "--hook-xs", "0,19"], "挂舌不在孔位"),
            (["--type", "shelf", "--width", "120",
              "--hook-xs", "0,76"], "挂舌超出宽度"),
            (["--type", "shelf", "--width", "120",
              "--height", "55", "--rows", "2"], "高度放不下双排"),
            (["--type", "shelf", "--width", "120",
              "--hook-count", "4", "--hook-spacing", "38"],
             "偶数钩的半孔偏移"),
            (["--type", "shelf", "--width", "120",
              "--height", "95", "--row-gap", "50"], "排距不是孔距倍数"),
        ]
        for args, label in invalid:
            r = run(["build", "--no-preview", "--out", td] + args)
            if r.returncode != 2:
                failures.append(
                    f"错误参数未被拒绝（{label}），退出码 {r.returncode}")
            else:
                print(f"  [OK] 拒绝 {label}")

    if failures:
        print("\n自检失败：", file=sys.stderr)
        for f in failures:
            print(f"  - {f}", file=sys.stderr)
        return 1
    print("\n全部自检通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())