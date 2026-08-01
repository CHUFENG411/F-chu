"""
解读钩子层：把星历数据翻译成「这张盘能说什么」。

与 ephemeris.py 的分工：那边是纯天文计算，这边是占星学解释。
文案模板库直接对着本模块的输出写——每个 hook 对应一批文案条目。
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field

from .ephemeris import SIGNS, Aspect, Chart, Position, _norm360

# 四元素、三模式，按黄道顺序循环
ELEMENTS = ["火", "土", "风", "水"] * 3
MODES = ["基本", "固定", "变动"] * 4

# 现代守护星（中文占星圈通用：天蝎→冥王、水瓶→天王、双鱼→海王）
RULERS = [
    "火星", "金星", "水星", "月亮", "太阳", "水星",
    "金星", "冥王星", "木星", "土星", "天王星", "海王星",
]

# 个人行星 + 社会行星。外行星（天王/海王/冥王）公转极慢，同代人星座相同，
# 计入元素配比会让「1990 年生的人都是土象」——那是世代特征，不是个人特征。
PERSONAL = ["太阳", "月亮", "水星", "金星", "火星", "木星", "土星"]
GENERATIONAL = ["天王星", "海王星", "冥王星"]


@dataclass
class Pattern:
    kind: str                  # 大三角 / T三角 / 大十字 / 上帝之指 / 星群
    members: list[str]
    detail: str = ""
    tightness: float = 0.0     # 0-1，构成该格局的相位平均精确度

    @property
    def generational(self) -> bool:
        """
        成员里外行星占了一半以上 → 这是世代特征，不是个人特征。
        同代人都有，写成「你很特别」就是骗人，而且所有同龄用户会读到同一段话。
        文案层必须据此降权或直接跳过。
        """
        outer = sum(1 for m in self.members if m in GENERATIONAL)
        return outer * 2 > len(self.members)

    def __str__(self) -> str:
        tag = "（世代）" if self.generational else ""
        return f"{self.kind}{tag}（{' – '.join(self.members)}）"


@dataclass
class RulerLink:
    house: int                 # 第几宫
    cusp_sign: str             # 宫头星座
    ruler: str                 # 宫主星
    ruler_sign: str            # 宫主星落座
    ruler_house: int           # 宫主星落宫

    def __str__(self) -> str:
        return (f"{self.house}宫宫主{self.ruler}落{self.ruler_sign}"
                f"第{self.ruler_house}宫")


@dataclass
class Hooks:
    """文案模板库的全部输入。每个字段对应一批可写的条目。"""

    elements: dict[str, int]
    modes: dict[str, int]
    dominant_element: str
    lacking_elements: list[str]
    dominant_mode: str
    elements_all: dict[str, int]        # 含外行星，仅供对照，不要拿来写文案
    hemisphere: dict[str, int]
    patterns: list[Pattern]
    rulers: list[RulerLink] = field(default_factory=list)
    tightest: list[Aspect] = field(default_factory=list)
    stelliums: list[Pattern] = field(default_factory=list)

    @property
    def personal_patterns(self) -> list[Pattern]:
        """文案层只应该消费这个——已剔除世代格局。"""
        return [p for p in self.patterns if not p.generational]

    @property
    def personal_stelliums(self) -> list[Pattern]:
        return [s for s in self.stelliums if not s.generational]

    @property
    def headline(self) -> Pattern | None:
        """全盘最值得写的一个个人格局。没有就返回 None，文案退回相位。"""
        return self.personal_patterns[0] if self.personal_patterns else None


def _count(items: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for i in items:
        out[i] = out.get(i, 0) + 1
    return out


def _aspect_pairs(aspects: list[Aspect], kinds: set[str]) -> dict[frozenset[str], Aspect]:
    return {frozenset([a.a, a.b]): a for a in aspects if a.kind in kinds}


def _quincunx(positions: list[Position], orb: float = 3.0) -> dict[frozenset[str], float]:
    """
    补十二分相（150°）。只用于上帝之指检测，不加进主相位表——
    否则星盘上会多出一堆线，破坏「相位线是背景纹理」的层级。
    """
    out: dict[frozenset[str], float] = {}
    for p, q in itertools.combinations(positions, 2):
        sep = abs(_norm360(p.lon - q.lon))
        if sep > 180:
            sep = 360 - sep
        if abs(sep - 150.0) <= orb:
            out[frozenset([p.name, q.name])] = abs(sep - 150.0)
    return out


def _find_patterns(chart: Chart) -> list[Pattern]:
    """检测相位格局。这是「你这张盘很特别」的唯一来源。"""
    out: list[Pattern] = []
    names = [p.name for p in chart.positions]
    trine = _aspect_pairs(chart.aspects, {"三分相"})
    square = _aspect_pairs(chart.aspects, {"四分相"})
    oppos = _aspect_pairs(chart.aspects, {"对分相"})
    sextile = _aspect_pairs(chart.aspects, {"六分相"})
    quin = _quincunx(chart.positions)

    def tight(pairs: list[Aspect]) -> float:
        return sum(a.strength for a in pairs) / len(pairs) if pairs else 0.0

    # 大三角：三颗行星两两三分
    for trio in itertools.combinations(names, 3):
        legs = [trine.get(frozenset(p)) for p in itertools.combinations(trio, 2)]
        if all(legs):
            elem = ELEMENTS[chart.get(trio[0]).sign_index]
            out.append(Pattern("大三角", list(trio), f"{elem}象大三角", tight(legs)))

    # T三角：一组对分，两端各与第三点四分
    for pair, opp in oppos.items():
        a, b = tuple(pair)
        for c in names:
            if c in pair:
                continue
            s1, s2 = square.get(frozenset([a, c])), square.get(frozenset([b, c]))
            if s1 and s2:
                out.append(Pattern("T三角", [a, b, c],
                                   f"焦点在{c}", tight([opp, s1, s2])))

    # 大十字：两组对分互相四分
    for (p1, o1), (p2, o2) in itertools.combinations(oppos.items(), 2):
        if p1 & p2:
            continue
        quad = list(p1) + list(p2)
        legs = [square.get(frozenset([x, y]))
                for x in p1 for y in p2]
        if all(legs):
            out.append(Pattern("大十字", quad, "", tight(legs + [o1, o2])))

    # 上帝之指：两颗六分，同时各与第三颗成 150°
    for pair, sx in sextile.items():
        a, b = tuple(pair)
        for c in names:
            if c in pair:
                continue
            if frozenset([a, c]) in quin and frozenset([b, c]) in quin:
                out.append(Pattern("上帝之指", [a, b, c], f"指向{c}", sx.strength))

    # 去重（同一组成员只保留一次），强度高的优先
    seen: dict[tuple, Pattern] = {}
    for p in sorted(out, key=lambda x: -x.tightness):
        key = (p.kind, tuple(sorted(p.members)))
        seen.setdefault(key, p)
    return sorted(seen.values(), key=lambda x: -x.tightness)


def _find_stelliums(chart: Chart, min_n: int = 3) -> list[Pattern]:
    """星群：3 颗以上行星挤在同一星座或同一宫。"""
    out: list[Pattern] = []
    by_sign: dict[int, list[str]] = {}
    by_house: dict[int, list[str]] = {}
    for p in chart.positions:
        if p.name == "北交点":
            continue
        by_sign.setdefault(p.sign_index, []).append(p.name)
        if p.house:
            by_house.setdefault(p.house, []).append(p.name)

    for si, members in by_sign.items():
        if len(members) >= min_n:
            out.append(Pattern("星群", members, f"{SIGNS[si]}座"))
    for h, members in by_house.items():
        if len(members) >= min_n:
            out.append(Pattern("星群", members, f"第{h}宫"))
    return out


def _rulers(chart: Chart) -> list[RulerLink]:
    """宫主星飞星。范例文案里「7宫宫主水星飞9宫」用的就是这个。"""
    if not chart.houses:
        return []
    out = []
    for i, cusp in enumerate(chart.houses):
        si = int(cusp // 30)
        ruler = RULERS[si]
        p = chart.get(ruler)
        if p:
            out.append(RulerLink(i + 1, SIGNS[si], ruler, p.sign, p.house))
    return out


def analyze(chart: Chart) -> Hooks:
    """把一张星盘翻译成文案模板库能直接消费的钩子集合。"""
    personal = [p for p in chart.positions if p.name in PERSONAL]
    everyone = [p for p in chart.positions if p.name != "北交点"]

    # 上升点参与元素统计（它由出生时刻决定，是强个人特征）
    elem_items = [ELEMENTS[p.sign_index] for p in personal]
    mode_items = [MODES[p.sign_index] for p in personal]
    if chart.asc is not None:
        elem_items.append(ELEMENTS[int(chart.asc // 30)])
        mode_items.append(MODES[int(chart.asc // 30)])

    elements = _count(elem_items)
    modes = _count(mode_items)
    lacking = [e for e in ["火", "土", "风", "水"] if elements.get(e, 0) == 0]

    hemisphere: dict[str, int] = {}
    if chart.houses:
        above = sum(1 for p in everyone if 7 <= p.house <= 12)
        east = sum(1 for p in everyone if p.house in (10, 11, 12, 1, 2, 3))
        hemisphere = {"地平线上": above, "地平线下": len(everyone) - above,
                      "东半球": east, "西半球": len(everyone) - east}

    return Hooks(
        elements=elements,
        modes=modes,
        dominant_element=max(elements, key=elements.get) if elements else "",
        lacking_elements=lacking,
        dominant_mode=max(modes, key=modes.get) if modes else "",
        elements_all=_count([ELEMENTS[p.sign_index] for p in everyone]),
        hemisphere=hemisphere,
        patterns=_find_patterns(chart),
        rulers=_rulers(chart),
        tightest=sorted(chart.aspects, key=lambda a: a.orb)[:5],
        stelliums=_find_stelliums(chart),
    )


if __name__ == "__main__":
    from .ephemeris import compute

    c = compute(year=1990, month=6, day=15, hour=14, minute=30,
                lat=31.2304, lon=121.4737)
    h = analyze(c)

    print("元素配比（个人行星+上升，用这个写文案）")
    print("  " + "  ".join(f"{k}{h.elements.get(k, 0)}" for k in ["火", "土", "风", "水"]))
    print(f"  主导 {h.dominant_element}象" + (f"，缺 {'/'.join(h.lacking_elements)}象"
                                              if h.lacking_elements else "，四象俱全"))
    print("\n元素配比（含外行星，仅对照）")
    print("  " + "  ".join(f"{k}{h.elements_all.get(k, 0)}" for k in ["火", "土", "风", "水"]))
    print("  ↑ 外行星是世代特征，同代人相同。拿它写文案 = 所有同龄用户读到一样的话")

    print(f"\n模式配比  " + "  ".join(f"{k}{h.modes.get(k, 0)}" for k in ["基本", "固定", "变动"]))
    print(f"主导 {h.dominant_mode}宫")

    print(f"\n半球分布  {h.hemisphere}")

    print(f"\n相位格局 {len(h.patterns)} 个（其中个人格局 {len(h.personal_patterns)} 个）：")
    for p in h.patterns:
        mark = "  ← 世代，不写" if p.generational else ""
        print(f"  {p}  {p.detail}  紧密度{p.tightness:.2f}{mark}")

    print(f"\n星群 {len(h.stelliums)} 组：")
    for s in h.stelliums:
        mark = "  ← 世代，不写" if s.generational else ""
        print(f"  {s.detail}: {'、'.join(s.members)}{mark}")

    print(f"\n本盘头条：{h.headline or '无个人格局，文案退回最紧密相位'}")

    print("\n宫主星飞星（关键宫位）：")
    for r in h.rulers:
        if r.house in (1, 4, 7, 10):
            print(f"  {r}")

    print("\n最紧密的 5 个相位：")
    for a in h.tightest:
        print(f"  {a.a}{a.kind}{a.b}  容许{a.orb:.2f}°")
