"""
星盘 SVG 渲染器。

输出纯 SVG 字符串，零绘图依赖。SVG 可直接转 PNG（cairosvg / resvg）给小程序
<image> 用，也可以直接在 H5 里显示——这是选 SVG 而非 canvas 的原因：一份产物
两个渠道通吃，且服务端渲染保证所有机型显示一致。

布局比例（相对于图心半径 R）自外向内：
    1.000  外圈
    0.870  星座环内缘        ← 星座符号在 0.935
    0.775  行星符号环
    0.700  度数小字
    0.635  相位圈            ← 相位线画在这个圆内
宫头线从 0.635 拉到 0.870，跨过行星环，形成十二等分的视觉骨架。
"""

from __future__ import annotations

import math
from xml.sax.saxutils import escape

from .ephemeris import SIGN_GLYPHS, Chart
from .themes import Theme

# 中文与符号字体栈。服务端渲染 PNG 时这些字体必须装在机器上，否则会掉字形。
import os as _os
import platform as _platform

# **cairosvg 在 Linux 上不做多字体 fallback**——font-family 列表里第一项
# 不存在就直接掉字，不会尝试下一项。所以必须按运行平台给不同的字体名。
# macOS 用系统内置字体（PingFang/Songti），Linux 服务器用 Noto CJK。
# 用环境变量 XINGTU_FONTS 手动覆盖，方便调试。
_IS_LINUX = _os.environ.get("XINGTU_FONTS") == "linux" or _platform.system() == "Linux"

if _IS_LINUX:
    FONT_CN    = "Noto Sans CJK SC"
    # 符号字体只能选一个（cairosvg 不 fallback）。实测三个候选的覆盖：
    #   Noto Sans Symbols2 → 12 星座全缺（星座符号 U+2648~ 在 Symbols 无2 里）
    #   Noto Sans Symbols  → 22/23，独缺太阳 ☉(U+2609)
    #   DejaVu Sans        → 23/23 全覆盖，字形周正
    # 所以用 DejaVu Sans。之前写 Symbols2 导致线上整批星座变豆腐块/emoji。
    FONT_SYM   = "DejaVu Sans"
    FONT_SERIF = "Noto Serif CJK SC"
    FONT_MONO  = "Noto Sans Mono"
else:
    FONT_CN    = "PingFang SC"
    FONT_SYM   = "Apple Symbols"
    FONT_SERIF = "Songti SC"
    FONT_MONO  = "Menlo"

# 衬线体用于标题——「印刷品」和「App 界面」质感差别最大的一处开关。
# 等宽体用于坐标和儒略日——数字等宽 = 仪器读数感。
# 平台特定的字体名已在上方 if/else 里绑定，这里不再覆盖。

R_OUT, R_ZOD_IN, R_PLANET, R_DEG, R_ASP = 1.000, 0.870, 0.780, 0.682, 0.635

# 行星符号在行星环上占的最小角距，小于这个值就要错开避让
MIN_SEP_DEG = 7.2


def _xy(cx: float, cy: float, r: float, lon: float, asc: float) -> tuple[float, float]:
    """黄经 → 画布坐标。上升点固定在正左方（9 点钟），黄经逆时针增加。"""
    theta = math.radians(180.0 - (lon - asc))
    return cx + r * math.cos(theta), cy - r * math.sin(theta)


def _spread(lons: list[float], min_sep: float = MIN_SEP_DEG) -> list[float]:
    """
    行星挤在一起时把符号推开，避免叠字。返回「显示用」黄经，真实黄经不变——
    渲染时会从真实位置画一根引线到显示位置，精度不丢。
    """
    n = len(lons)
    order = sorted(range(n), key=lambda i: lons[i])
    disp = list(lons)
    for _ in range(80):
        moved = False
        for k in range(n):
            i, j = order[k], order[(k + 1) % n]
            gap = (disp[j] - disp[i]) % 360.0
            if 0 < gap < min_sep:
                push = (min_sep - gap) / 2.0
                disp[i] = (disp[i] - push) % 360.0
                disp[j] = (disp[j] + push) % 360.0
                moved = True
        if not moved:
            break
    return disp


def render(
    chart: Chart,
    theme: Theme,
    *,
    width: int = 1080,
    height: int = 1350,
    title: str = "",
    subtitle: str = "",
    brand: str = "星 圖",
    qr: list[list[bool]] | None = None,
    qr_label: str = "扫码起一张你的星盘",
    embed_fonts: bool = False,
) -> str:
    # embed_fonts=True：把占星符号字体子集嵌进 SVG（给浏览器内联显示用）。
    #   用户手机没有占星符号字体，不嵌入就会 fallback 成 emoji。
    # embed_fonts=False：服务端渲染 PNG 用，走系统装的 DejaVu Sans，不必嵌。
    sym_font = "XingtuSym" if embed_fonts else FONT_SYM
    # 带二维码的分享图需要额外的底部空间放码区和说明文字。
    # 直接在原画布里挤会把文字顶出画布外——那时图看起来完全正常，只是少了一行。
    if qr:
        extra = int(width * (0.20 if chart.time_known else 0.24))
        height += extra

    cx = width / 2
    # 盘心按「不含码区」的高度定位，这样加不加码，星盘在图上的位置一致
    core_h = height - (extra if qr else 0)
    cy = core_h * 0.455          # 略偏上，给底部信息区留呼吸
    R = min(width, core_h * 0.80) * 0.435
    asc = chart.orientation      # 无出生时间时以白羊 0° 定向
    p = []  # SVG 片段

    def rr(f: float) -> float:
        return R * f

    # ---------- defs ----------
    p.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
             f'viewBox="0 0 {width} {height}" font-family="{FONT_CN}">')
    p.append("<defs>")
    if embed_fonts:
        # 符号字体子集内联，用户设备无需装字体即可正确渲染星座/行星符号
        from data.symbol_font import SYMBOL_WOFF2_B64
        p.append(
            '<style>@font-face{font-family:"XingtuSym";'
            f'src:url(data:font/woff2;base64,{SYMBOL_WOFF2_B64}) format("woff2");'
            'font-display:block;}</style>'
        )
    if theme.glow:
        p.append('<filter id="glow" x="-60%" y="-60%" width="220%" height="220%">'
                 '<feGaussianBlur stdDeviation="5" result="b"/>'
                 '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>'
                 '</filter>')
    if theme.grain:
        p.append('<filter id="grain"><feTurbulence type="fractalNoise" baseFrequency="0.9" '
                 'numOctaves="4" stitchTiles="stitch"/>'
                 '<feColorMatrix type="saturate" values="0"/></filter>')
    p.append(f'<radialGradient id="core"><stop offset="0%" stop-color="{theme.bg_inner}" '
             f'stop-opacity="1"/><stop offset="100%" stop-color="{theme.bg}" '
             f'stop-opacity="0"/></radialGradient>')
    p.append("</defs>")

    # ---------- 背景 ----------
    p.append(f'<rect width="{width}" height="{height}" fill="{theme.bg}"/>')
    if theme.grain:
        p.append(f'<rect width="{width}" height="{height}" filter="url(#grain)" opacity="0.055"/>')
    p.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{rr(R_ZOD_IN):.1f}" fill="url(#core)"/>')

    # ---------- 品牌标识 ----------
    # 放在盘顶上方的空白带，像古星图的题名牌。
    # 这是靠截图传播的产品唯一的获客路径——看到图的人得知道去哪能做一张。
    # 刻意做得很轻：它服务于传播，不能和星盘抢视觉。
    if brand:
        p.append('<g class="c-brand">')
        bl = width * 0.052
        p.append(f'<text x="{cx:.1f}" y="{cy - R - width * 0.062:.1f}" '
                 f'font-size="{width * 0.023:.1f}" fill="{theme.ring}" '
                 f'font-family="{FONT_SERIF}" text-anchor="middle" '
                 f'letter-spacing="10" opacity="0.78">{escape(brand)}</text>')
        # 两侧细线，把题名夹住
        for sx in (-1, 1):
            x1 = cx + sx * (width * 0.070)
            x2 = cx + sx * (width * 0.070 + bl)
            y = cy - R - width * 0.0685
            p.append(f'<line x1="{x1:.1f}" y1="{y:.1f}" x2="{x2:.1f}" y2="{y:.1f}" '
                     f'stroke="{theme.ring}" stroke-width="0.8" opacity="0.45"/>')
        p.append("</g>")

    # ---------- 星座环带 ----------
    p.append('<g class="c-rings">')
    p.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{rr(R_OUT):.1f}" fill="{theme.sign_band}" '
             f'stroke="{theme.ring}" stroke-width="{theme.ring_w}"/>')
    p.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{rr(R_ZOD_IN):.1f}" fill="{theme.bg_inner}" '
             f'stroke="{theme.ring}" stroke-width="{theme.ring_w}"/>')
    p.append("</g>")

    # 5° 刻度
    p.append('<g class="c-ticks">')
    for d in range(0, 360, 5):
        long_tick = (d % 30 == 0)
        r1 = rr(R_ZOD_IN)
        r2 = rr(R_OUT if long_tick else R_ZOD_IN + 0.035)
        x1, y1 = _xy(cx, cy, r1, d, asc)
        x2, y2 = _xy(cx, cy, r2, d, asc)
        p.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                 f'stroke="{theme.ring}" stroke-width="{theme.ring_w * (1.0 if long_tick else 0.5):.2f}" '
                 f'opacity="{1.0 if long_tick else 0.42}"/>')

    p.append("</g>")

    # 星座符号
    p.append('<g class="c-signs">')
    for i, g in enumerate(SIGN_GLYPHS):
        x, y = _xy(cx, cy, rr((R_OUT + R_ZOD_IN) / 2), i * 30 + 15, asc)
        p.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{R * 0.085:.1f}" '
                 f'fill="{theme.sign_glyph}" font-family="{sym_font}" '
                 f'text-anchor="middle" dominant-baseline="central">{g}</text>')

    p.append("</g>")

    # ---------- 宫位 ----------
    # 出生时间未知时不画宫位：宫位完全由出生时刻决定，画出来就是编的
    p.append('<g class="c-houses">')
    p.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{rr(R_ASP):.1f}" fill="none" '
             f'stroke="{theme.ring_soft}" stroke-width="{theme.ring_w:.2f}"/>')
    for i, cusp in enumerate(chart.houses or []):
        is_axis = i in (0, 3, 6, 9)   # 上升 / 天底 / 下降 / 天顶
        x1, y1 = _xy(cx, cy, rr(R_ASP), cusp, asc)
        x2, y2 = _xy(cx, cy, rr(R_ZOD_IN), cusp, asc)
        p.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                 f'stroke="{theme.accent if is_axis else theme.ring_soft}" '
                 f'stroke-width="{theme.ring_w * (1.9 if is_axis else 0.85):.2f}" '
                 f'{"" if is_axis else 'stroke-dasharray="3 5" '}opacity="{1.0 if is_axis else 0.75}"/>')
        # 宫号放在两条宫头线的中间
        mid = cusp + ((chart.houses[(i + 1) % 12] - cusp) % 360.0) / 2
        hx, hy = _xy(cx, cy, rr(R_ASP + 0.042), mid, asc)
        p.append(f'<text x="{hx:.1f}" y="{hy:.1f}" font-size="{R * 0.038:.1f}" '
                 f'fill="{theme.label}" text-anchor="middle" dominant-baseline="central">{i + 1}</text>')

    p.append("</g>")

    # ---------- 相位线 ----------
    p.append('<g class="c-aspects">')
    colors = {"hard": theme.aspect_hard, "soft": theme.aspect_soft, "major": theme.aspect_major}
    for a in sorted(chart.aspects, key=lambda x: x.strength):
        pa, pb = chart.get(a.a), chart.get(a.b)
        if not pa or not pb:
            continue
        x1, y1 = _xy(cx, cy, rr(R_ASP), pa.lon, asc)
        x2, y2 = _xy(cx, cy, rr(R_ASP), pb.lon, asc)
        op = theme.aspect_alpha * (0.28 + 0.72 * a.strength)
        p.append(f'<line class="c-asp" x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                 f'stroke="{colors[a.nature]}" stroke-width="{theme.aspect_w:.2f}" '
                 f'opacity="{op:.3f}" data-op="{op:.3f}"/>')
    p.append("</g>")

    # ---------- 行星 ----------
    p.append('<g class="c-planets">')
    disp = _spread([pl.lon for pl in chart.positions])
    gl = R * 0.062
    for pl, d in zip(chart.positions, disp):
        p.append(f'<g class="c-planet" data-name="{escape(pl.name)}">')
        # 真实位置的刻度 + 引线到显示位置
        tx1, ty1 = _xy(cx, cy, rr(R_ASP), pl.lon, asc)
        tx2, ty2 = _xy(cx, cy, rr(R_ASP + 0.03), pl.lon, asc)
        px, py = _xy(cx, cy, rr(R_PLANET), d, asc)
        lx, ly = _xy(cx, cy, rr(R_DEG), d, asc)
        # 引线单独成组：动画时它走「描线」，字形走「显影」，两者不能混
        p.append('<g class="c-lead">')
        p.append(f'<line x1="{tx1:.1f}" y1="{ty1:.1f}" x2="{tx2:.1f}" y2="{ty2:.1f}" '
                 f'stroke="{theme.planet}" stroke-width="1.4" opacity="0.65"/>')
        p.append(f'<line x1="{tx2:.1f}" y1="{ty2:.1f}" x2="{lx:.1f}" y2="{ly:.1f}" '
                 f'stroke="{theme.planet}" stroke-width="1" opacity="0.30"/>')
        p.append("</g>")
        # 逆行标记保留（它是「有信息量」的），但度数小字已删——见下方说明

        fx = ' filter="url(#glow)"' if theme.glow else ""
        p.append(f'<g class="c-glyph" style="transform-origin:{px:.1f}px {py:.1f}px">')
        p.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{gl * 0.95:.1f}" '
                 f'fill="{theme.planet_halo}" opacity="0.9"/>')
        p.append(f'<text x="{px:.1f}" y="{py:.1f}" font-size="{gl * 1.5:.1f}" '
                 f'fill="{theme.planet}" font-family="{sym_font}" text-anchor="middle" '
                 f'dominant-baseline="central"{fx}>{pl.glyph}</text>')
        p.append("</g>")

        # 度数小字已删除：在 375px 手机上实测只有 5.4px，永远读不清，放大又会挤爆
        # 行星环。用户不需要知道「太阳在双子 23°52′」，只需要知道「太阳在双子」。
        # 逆行是例外——它有信息量且能用符号表达，所以保留为一个角标。
        if pl.retrograde:
            rx, ry = _xy(cx, cy, rr(R_PLANET), d, asc)
            p.append(f'<text class="c-retro" x="{rx + gl * 0.92:.1f}" y="{ry + gl * 0.88:.1f}" '
                     f'font-size="{R * 0.030:.1f}" fill="{theme.accent}" '
                     f'text-anchor="middle" dominant-baseline="central">R</text>')
        p.append("</g>")
    p.append("</g>")

    # ---------- 底部信息 ----------
    # 垂直预算：盘底在 cy+R，到画布底还有约 266px，要塞下标题/副标题/坐标/缺时提示/免责声明。
    # 这里很挤，改任何一个 y 都要重跑间距检查（tools 里有脚本），肉眼看不出重叠。
    p.append('<g class="c-footer">')
    # 带二维码时整组文字上移，把底部让给码区；不带码时可以放得从容些
    by = cy + R * (1.04 if qr else 1.09)
    if title:
        p.append(f'<text x="{cx:.1f}" y="{by:.1f}" font-size="{width * 0.044:.1f}" '
                 f'fill="{theme.sign_glyph}" font-family="{FONT_SERIF}" '
                 f'text-anchor="middle" letter-spacing="3">{escape(title)}</text>')
    if subtitle:
        p.append(f'<text x="{cx:.1f}" y="{by + width * 0.058:.1f}" font-size="{width * 0.026:.1f}" '
                 f'fill="{theme.footer}" text-anchor="middle" letter-spacing="1">'
                 f'{escape(subtitle)}</text>')

    # 唯一性标记：坐标 + 儒略日。
    # 这一行是「仪式感」里最便宜也最有效的一笔——它证明这张图是为这一分钟、
    # 这一个坐标算出来的。儒略日是真实的天文时间戳，用等宽字体排出来有仪器读数的质感。
    # 注意：唯一性靠这行「真实数字」表达，不靠「此前不存在」这类断言——后者容易被
    # 读成命运预言，而数字只是陈述事实。
    lat, lon, jd = chart.meta.get("lat"), chart.meta.get("lon"), chart.meta.get("jd")
    if lat is not None and lon is not None and jd is not None:
        ns, ew = ("N" if lat >= 0 else "S"), ("E" if lon >= 0 else "W")
        stamp = f"{abs(lat):.4f}°{ns}  {abs(lon):.4f}°{ew}   JD {jd:.5f}"
        p.append(f'<text x="{cx:.1f}" y="{by + width * 0.096:.1f}" '
                 f'font-size="{width * 0.0195:.1f}" fill="{theme.footer}" '
                 f'font-family="{FONT_MONO}" text-anchor="middle" '
                 f'letter-spacing="0.5" opacity="0.62">{stamp}</text>')

    # 出生时间未知：必须在图上说清楚缺了什么，不能让用户以为拿到的是完整盘
    if not chart.time_known:
        p.append(f'<text x="{cx:.1f}" y="{by + width * 0.134:.1f}" '
                 f'font-size="{width * 0.025:.1f}" fill="{theme.accent}" '
                 f'text-anchor="middle" opacity="0.9">'
                 f'未提供出生时间 · 本图不含上升星座与宫位</text>')

    # 获客闭环：二维码。图是唯一的传播资产，看到截图的人必须有路径回到我们这。
    # 深底上二维码必须垫白底——反色 QR 很多扫码器不认。
    if qr:
        # 居中放在底部，像印刷品的版权页。挂在右下角会让整张图重心偏斜，
        # 而且会和坐标行挤在一起。
        qs = width * 0.098                      # 码区边长
        pad = qs * 0.09                         # 白底内边距（quiet zone）
        x0 = (width - qs) / 2
        # 码区顶端必须落在最后一行文字下方。之前用「距画布底固定距离」定位，
        # 结果盖住了副标题和坐标行；时间未知时下面还多一行提示，也要让开。
        last_text_y = by + width * (0.134 if not chart.time_known else 0.096)
        y0 = last_text_y + width * 0.030
        n = len(qr)
        cell = qs / n
        p.append(f'<g class="c-qr">')
        p.append(f'<rect x="{x0 - pad:.1f}" y="{y0 - pad:.1f}" '
                 f'width="{qs + 2*pad:.1f}" height="{qs + 2*pad:.1f}" '
                 f'rx="8" fill="#F5F2EA"/>')
        # 逐行合并连续模块，SVG 体积能省一半以上
        for r, row in enumerate(qr):
            c = 0
            while c < n:
                if row[c]:
                    c2 = c
                    while c2 < n and row[c2]:
                        c2 += 1
                    p.append(f'<rect x="{x0 + c*cell:.2f}" y="{y0 + r*cell:.2f}" '
                             f'width="{(c2-c)*cell:.2f}" height="{cell:.2f}" fill="#12162A"/>')
                    c = c2
                else:
                    c += 1
        if qr_label:
            p.append(f'<text x="{cx:.1f}" y="{y0 + qs + pad + width*0.028:.1f}" '
                     f'font-size="{width*0.019:.1f}" fill="{theme.footer}" '
                     f'text-anchor="middle" dominant-baseline="central" '
                     f'letter-spacing="1" opacity="0.8">{escape(qr_label)}</text>')
        p.append("</g>")

    # 图上不再印免责声明。它是用户要收藏和转发的东西，一句「仅供娱乐参考」
    # 既掉价，又和「我们真的按天文历法计算」的定位互相打架。
    # 合规说明改放在 App 内（见 demo 的 .chint），不占用这张图。
    p.append("</g>")

    p.append("</svg>")
    return "\n".join(p)
