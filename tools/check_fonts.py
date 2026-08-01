#!/usr/bin/env python3
"""
字体预检：部署到新服务器前必须跑通，否则星盘会整片掉字。

两件事：
  1. 检查渲染必需的字体在本机是否存在（Linux 上最容易翻车的一步）
  2. 检查 SVG 里有没有「混排」——用符号字体写中文，或用中文字体写星座符号

为什么第 2 条重要：cairosvg 不做逐字回落。浏览器里 font-family 写一串，
某个字在第一个字体里没有会自动找下一个；cairosvg 不会，直接出豆腐块。
实测：font-family="Apple Symbols,serif" 写「符号 ☉☽」→ 中文变豆腐，符号正常。

用法：
    ./.venv/bin/python tools/check_fonts.py
退出码非 0 表示不能部署。
"""

from __future__ import annotations

import re
import subprocess
import sys

# 渲染必需的字体。每项是 (用途, 候选列表)——候选里有一个即可。
REQUIRED = [
    ("中文正文", ["PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC",
                  "Source Han Sans SC", "Microsoft YaHei", "WenQuanYi"]),
    ("中文衬线（标题）", ["Songti SC", "STSong", "Noto Serif CJK SC",
                          "Source Han Serif SC", "SimSun"]),
    ("星座/行星符号", ["Apple Symbols", "Segoe UI Symbol",
                       "Noto Sans Symbols2", "DejaVu Sans"]),
    ("等宽（坐标/儒略日）", ["SF Mono", "Menlo", "DejaVu Sans Mono",
                             "Liberation Mono", "Courier New"]),
]

CJK = re.compile(r"[一-鿿　-〿]")
ASTRO = set("☉☽☿♀♂♃♄♅♆♇☊☋♈♉♊♋♌♍♎♏♐♑♒♓")


def installed_families() -> set[str]:
    """列出本机所有字体族名。fc-list 不可用时回落到 macOS 目录扫描。"""
    try:
        out = subprocess.run(["fc-list", ":", "family"],
                             capture_output=True, text=True, timeout=20).stdout
        fams = set()
        for line in out.splitlines():
            for part in line.split(","):
                fams.add(part.strip())
        if fams:
            return fams
    except Exception:
        pass
    # 回落：macOS 系统字体目录
    import pathlib
    fams = set()
    for d in ("/System/Library/Fonts", "/System/Library/Fonts/Supplemental",
              "/Library/Fonts", str(pathlib.Path.home() / "Library/Fonts")):
        p = pathlib.Path(d)
        if p.is_dir():
            for f in p.iterdir():
                fams.add(f.stem)
    return fams


def check_availability() -> list[str]:
    fams = installed_families()
    problems = []
    print("字体可用性：")
    for purpose, candidates in REQUIRED:
        hit = next((c for c in candidates if c in fams), None)
        if hit:
            print(f"  ✓ {purpose:<22} → {hit}")
        else:
            print(f"  ✗ {purpose:<22} → 全部缺失：{'/ '.join(candidates)}")
            problems.append(f"{purpose}（需装其一：{candidates[0]}）")
    return problems


def check_mixing(svg: str) -> list[str]:
    """
    找出会掉字的混排。cairosvg 不逐字回落，所以：
      - 指定了符号字体的 <text> 不能含中文
      - 没指定符号字体的 <text> 不能含星座/行星符号
    """
    problems = []
    for m in re.finditer(r"<text([^>]*)>([^<]*)</text>", svg):
        attrs, txt = m.group(1), m.group(2)
        if not txt.strip():
            continue
        # 浏览器路径使用内嵌的 XingtuSym；PNG 路径在 macOS/Linux
        # 分别使用 Apple Symbols / DejaVu Sans。只识别 Symbols2 会把
        # 实际已正确指定符号字体的节点全部误报为中文字体。
        sym_font = any(name in attrs for name in (
            "XingtuSym", "Apple Symbols", "Segoe UI Symbol",
            "Noto Sans Symbols", "DejaVu Sans",
        ))
        if sym_font and CJK.search(txt):
            problems.append(f"符号字体里写了中文 → 会变豆腐：{txt[:20]!r}")
        if not sym_font and any(ch in ASTRO for ch in txt):
            problems.append(f"中文字体里写了星座符号 → 可能掉字：{txt[:20]!r}")
    return problems


def main() -> int:
    problems = check_availability()

    print("\nSVG 混排检查：")
    try:
        sys.path.insert(0, ".")
        from server import make_chart
        svg = make_chart("1990-06-15", "14:30", "上海", share=True)["svg"]
        mix = check_mixing(svg)
        if mix:
            for p in mix:
                print(f"  ✗ {p}")
            problems += mix
        else:
            print("  ✓ 中文与符号严格分离，无混排")
    except Exception as e:
        print(f"  ! 跳过（无法生成样例 SVG）：{type(e).__name__}: {e}")

    print("\n实际渲染验证：")
    try:
        import cairosvg
        png = cairosvg.svg2png(bytestring=svg.encode("utf-8"), output_width=1080)
        print(f"  ✓ PNG 生成成功 {len(png)/1024:.0f} KB")
    except Exception as e:
        print(f"  ✗ PNG 生成失败：{type(e).__name__}: {e}")
        problems.append("cairosvg 渲染失败")

    print()
    if problems:
        print(f"✗ {len(problems)} 项问题，不可部署：")
        for p in problems:
            print(f"    - {p}")
        print("\nLinux 服务器补字体：")
        print("  apt-get install -y fonts-noto-cjk fonts-noto-core "
              "fonts-dejavu-core libcairo2 libpango-1.0-0")
        return 1
    print("✓ 全部通过，可以部署")
    return 0


if __name__ == "__main__":
    sys.exit(main())
