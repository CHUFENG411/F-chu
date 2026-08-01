#!/usr/bin/env python3
"""
星盘底部版式检查：文字行之间、文字与二维码之间不许重叠。

为什么要脚本：这类重叠**肉眼扫一眼看不出来**（图是完整的，只是某两行叠在一起
或被码区盖住），必须量坐标。这个位置已经翻过三次车：
  1. 缺时提示与免责声明只差 7px
  2. 标题与副标题间距不足
  3. 二维码顶端盖住副标题和坐标行

跑法：./.venv/bin/python tools/check_layout.py
"""

from __future__ import annotations

import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from engine.chart_svg import render          # noqa: E402
from engine.ephemeris import compute         # noqa: E402
from engine.themes import THEMES             # noqa: E402

# 只检查底部信息区。星座环上的符号 y 值也会落在这个范围，但它们
# 分布在不同角度上，只比 y 会误判成重叠——所以必须同时比 x。
TEXT_RE = re.compile(
    r'<text[^>]*x="([\d.]+)"[^>]*y="([\d.]+)"[^>]*font-size="([\d.]+)"[^>]*>([^<]*)</text>'
)
QR_RE = re.compile(
    r'<g class="c-qr">\s*<rect x="([\d.-]+)" y="([\d.-]+)" '
    r'width="([\d.]+)" height="([\d.]+)"'
)


def _boxes(svg: str, y_min: float) -> list[tuple[float, float, float, float, str]]:
    """粗略框：中文按字号估宽，够用来判断重叠。返回 (x0,y0,x1,y1,文本)。"""
    out = []
    for m in TEXT_RE.finditer(svg):
        x, y, fs, txt = float(m[1]), float(m[2]), float(m[3]), m[4]
        if y < y_min or not txt.strip():
            continue
        # text-anchor="middle" 是本项目底部文字的统一写法
        w = len(txt) * fs * 0.62
        out.append((x - w / 2, y - fs * 0.62, x + w / 2, y + fs * 0.62, txt.strip()))
    return sorted(out, key=lambda b: b[1])


def _overlap(a, b) -> bool:
    return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])


def check(share: bool, time_known: bool = True) -> list[str]:
    kw = dict(year=1997, month=1, day=16, lat=27.9938, lon=120.6994)
    c = compute(**kw, hour=19 if time_known else None, minute=47 if time_known else 0)
    qr = [[True] * 25 for _ in range(25)] if share else None
    svg = render(c, THEMES["deep_space"],
                 title="摩羯日 · 金牛月 · 狮子升",
                 subtitle="1997.01.16  19:47  温州", qr=qr)

    boxes = _boxes(svg, y_min=1050)
    problems = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            if _overlap(boxes[i], boxes[j]):
                problems.append(
                    f"文字重叠: 「{boxes[i][4][:18]}」 与 「{boxes[j][4][:18]}」")

    # 越界检查。只查重叠是不够的——元素可以「不重叠地」跑到画布外面去，
    # 那时图看起来完全正常，只是少了一行字。
    # 画布高度必须从 SVG 里读：分享图会为码区加高，写死 1350 会误判。
    mv = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
    W, H = (float(mv[1]), float(mv[2])) if mv else (1080.0, 1350.0)
    for b in boxes:
        if b[3] > H:
            problems.append(f"文字超出画布下沿 {b[3]-H:.0f}px: 「{b[4][:18]}」")
        if b[0] < 0 or b[2] > W:
            problems.append(f"文字超出画布左右: 「{b[4][:18]}」")

    m = QR_RE.search(svg)
    if m:
        qx, qy, qw, qh = (float(v) for v in m.groups())
        qbox = (qx, qy, qx + qw, qy + qh)
        for b in boxes:
            if _overlap(qbox, b):
                problems.append(f"二维码盖住文字: 「{b[4][:18]}」")
        cx_off = abs((qx + qw / 2) - 540)
        if cx_off > 2:
            problems.append(f"二维码未水平居中，偏 {cx_off:.1f}px")
        if qy + qh > H:
            problems.append(f"二维码超出画布下沿 {qy+qh-H:.0f}px")
    return problems


def main() -> int:
    bad = 0
    for share in (True, False):
        for tk in (True, False):
            label = f"share={str(share):5} time_known={str(tk):5}"
            probs = check(share, tk)
            if probs:
                bad += len(probs)
                print(f"✗ {label}")
                for p in probs:
                    print(f"    {p}")
            else:
                print(f"✓ {label}")
    print()
    print("版式无重叠" if not bad else f"发现 {bad} 处版式问题")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
