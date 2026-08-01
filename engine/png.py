"""
SVG → PNG 转换。

为什么必须转 PNG：微信/抖音里长按 SVG 存不了相册，`tt.saveImageToPhotosAlbum`
也只吃位图。整个分发闭环（用户保存 → 转发 → 别人扫码）卡在这一步上。

**这是 Linux 服务器上最容易翻车的一步。** 本机有 PingFang/Songti，
服务器上通常什么中文字体都没有，渲染出来是整片豆腐块或空白——
而且不报错，你只有肉眼看图才会发现。所以下面有 preflight() 做启动自检。
"""

from __future__ import annotations

import io
import re

import cairosvg

# 渲染尺寸。1080×1350 是 4:5，微信朋友圈和抖音都不会二次裁切。
OUT_W, OUT_H = 1080, 1350

# 自检用的字符集：每一类少一个都会毁掉整张图
PROBE = {
    "中文": "星圖摩羯温州",
    "星座符号": "♈♉♊♋♌♍♎♏♐♑♒♓",
    "行星符号": "☉☽☿♀♂♃♄♅♆♇☊",
    "等宽数字": "0123456789°",
}


def to_png(svg: str, width: int = OUT_W, height: int | None = None) -> bytes:
    """
    转 PNG。高度默认按 SVG 自己的 viewBox 比例算——分享图会为二维码加高画布，
    写死 1350 会把它压扁。
    """
    if height is None:
        m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
        if m:
            vw, vh = float(m[1]), float(m[2])
            height = round(width * vh / vw)
        else:
            height = OUT_H
    return cairosvg.svg2png(
        bytestring=svg.encode("utf-8"),
        output_width=width,
        output_height=height,
    )


def _render_char(ch: str, family: str) -> bytes:
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40">'
        f'<rect width="40" height="40" fill="white"/>'
        f'<text x="20" y="28" font-size="26" font-family={family!r} '
        f'text-anchor="middle" fill="black">{ch}</text></svg>'
    )
    return cairosvg.svg2png(bytestring=svg.encode("utf-8"))


def _glyph_coverage(text: str, family: str) -> tuple[int, int]:
    """
    判断字形是否真的画出来了。cairosvg 缺字**静默画空白或豆腐块**，不报错。

    实测教训（Linux/Noto CJK 上翻车）：字节比对不可靠——cairosvg 画 U+E000
    豆腐块的字节数和真实汉字压缩后**完全相同**（都 241B），导致「实字符 == tofu」
    整批中文被误报缺字。换用**文件大小**判定：空字符 PNG ~121B，任何画出墨迹的
    都会显著大出去，阈值 40B 足以区分「有墨/无墨」两种极端。
    """
    blank_size = len(_render_char("", family))
    ok = 0
    for ch in text:
        if len(_render_char(ch, family)) > blank_size + 40:
            ok += 1
    return ok, len(text)


def preflight(verbose: bool = True) -> dict[str, tuple[int, int]]:
    """
    启动自检：确认渲染环境能画出所有必需字形。

    在服务启动时调用。缺字形时**大声报警**——一张掉字的星盘比不出图更糟，
    因为用户付了钱、图也生成了，只是内容是坏的，你不会收到错误日志。
    """
    from .chart_svg import FONT_CN, FONT_MONO, FONT_SERIF, FONT_SYM

    fonts = {"中文": FONT_CN, "星座符号": FONT_SYM,
             "行星符号": FONT_SYM, "等宽数字": FONT_MONO}
    result: dict[str, tuple[int, int]] = {}
    for label, chars in PROBE.items():
        result[label] = _glyph_coverage(chars, fonts[label])

    if verbose:
        print("字体自检（渲染 PNG 用）:")
        bad = []
        for label, (ok, total) in result.items():
            mark = "OK " if ok == total else "缺字!"
            print(f"  {mark} {label:8} {ok}/{total}")
            if ok != total:
                bad.append(label)
        if bad:
            print()
            print(f"  ⚠ {', '.join(bad)} 字形缺失。Linux 上装：")
            print("    apt install fonts-noto-cjk fonts-noto-core")
            print("    （符号字体：fonts-noto-core 含 Noto Sans Symbols2）")
        # 衬线体单独确认——它是「印刷品质感」的开关，掉了会静默退化成无衬线
        s_ok, s_tot = _glyph_coverage("星圖", FONT_SERIF)
        print(f"  {'OK ' if s_ok == s_tot else '缺字!'} 衬线体   {s_ok}/{s_tot}"
              f"   ({FONT_SERIF.split(',')[0]})")
    return result


if __name__ == "__main__":
    import pathlib
    import sys

    sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
    preflight()

    from .ephemeris import compute
    from .chart_svg import render
    from .themes import THEMES

    c = compute(year=1997, month=1, day=16, hour=19, minute=47,
                lat=27.9938, lon=120.6994)
    svg = render(c, THEMES["deep_space"],
                 title="摩羯日 · 金牛月 · 狮子升", subtitle="1997.01.16  19:47  温州")
    png = to_png(svg)
    out = pathlib.Path(__file__).parent.parent / "out" / "chart.png"
    out.write_bytes(png)
    print(f"\n输出 {out.name}  {len(png)//1024} KB  {OUT_W}×{OUT_H}")
