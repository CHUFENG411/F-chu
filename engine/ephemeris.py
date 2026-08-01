"""
星盘计算引擎。

授权说明：全程强制 swe.FLG_MOSEPH（Moshier 解析星历），不加载 Swiss Ephemeris
数据文件。Moshier 模式免费可商用，精度约 0.1 角秒，对占星用途远超所需。
切勿改用 FLG_SWIEPH——那会触发 Swiss Ephemeris 的 AGPL 授权义务。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

import swisseph as swe

# 只用 Moshier + 速度（速度用于判断逆行）
FLAGS = swe.FLG_MOSEPH | swe.FLG_SPEED

SIGNS = [
    "白羊", "金牛", "双子", "巨蟹", "狮子", "处女",
    "天秤", "天蝎", "射手", "摩羯", "水瓶", "双鱼",
]
SIGN_GLYPHS = ["♈", "♉", "♊", "♋", "♌", "♍", "♎", "♏", "♐", "♑", "♒", "♓"]

# (显示名, swisseph id, 字形)
PLANETS: list[tuple[str, int, str]] = [
    ("太阳", swe.SUN, "☉"),
    ("月亮", swe.MOON, "☽"),
    ("水星", swe.MERCURY, "☿"),
    ("金星", swe.VENUS, "♀"),
    ("火星", swe.MARS, "♂"),
    ("木星", swe.JUPITER, "♃"),
    ("土星", swe.SATURN, "♄"),
    ("天王星", swe.URANUS, "♅"),
    ("海王星", swe.NEPTUNE, "♆"),
    ("冥王星", swe.PLUTO, "♇"),
    ("北交点", swe.TRUE_NODE, "☊"),
]

# 相位定义：(名称, 精确角度, 容许度, 性质)
# 容许度按主流占星实践取值；涉及日月时通常放宽，这里用统一值保持可预期。
ASPECTS: list[tuple[str, float, float, str]] = [
    ("合相", 0.0, 8.0, "major"),
    ("六分相", 60.0, 4.0, "soft"),
    ("四分相", 90.0, 6.0, "hard"),
    ("三分相", 120.0, 6.0, "soft"),
    ("对分相", 180.0, 8.0, "hard"),
]


def _norm360(x: float) -> float:
    return x % 360.0


@dataclass
class Position:
    """一颗行星（或轴点）在黄道上的位置。"""

    name: str
    glyph: str
    lon: float           # 黄经 0-360
    speed: float = 0.0   # 每日黄经变化，负值即逆行
    house: int = 0       # 落入宫位 1-12

    @property
    def sign_index(self) -> int:
        return int(self.lon // 30)

    @property
    def sign(self) -> str:
        return SIGNS[self.sign_index]

    @property
    def sign_glyph(self) -> str:
        return SIGN_GLYPHS[self.sign_index]

    @property
    def degree_in_sign(self) -> float:
        return self.lon % 30

    @property
    def retrograde(self) -> bool:
        return self.speed < 0

    def label(self) -> str:
        """例：太阳 15°23′ 狮子（R 表示逆行）"""
        d = int(self.degree_in_sign)
        m = int(round((self.degree_in_sign - d) * 60))
        if m == 60:  # 进位，避免出现 15°60′
            d, m = d + 1, 0
        r = " R" if self.retrograde else ""
        return f"{self.name} {d}°{m:02d}′ {self.sign}{r}"


@dataclass
class Aspect:
    a: str
    b: str
    kind: str
    angle: float
    orb: float       # 偏离精确角度的度数
    nature: str      # major / soft / hard

    @property
    def strength(self) -> float:
        """0-1，越接近精确角度越强。用于渲染时决定线条不透明度。"""
        allowed = next(a[2] for a in ASPECTS if a[0] == self.kind)
        return max(0.0, 1.0 - self.orb / allowed)


@dataclass
class Chart:
    positions: list[Position]
    houses: list[float] | None       # 12 个宫头黄经，索引 0 = 第 1 宫。时间未知时为 None
    asc: float | None
    mc: float | None
    aspects: list[Aspect] = field(default_factory=list)
    time_known: bool = True
    moon_uncertain: bool = False     # 时间未知，且月亮当天跨了星座边界
    meta: dict = field(default_factory=dict)

    def get(self, name: str) -> Position | None:
        return next((p for p in self.positions if p.name == name), None)

    @property
    def orientation(self) -> float:
        """渲染时放在正左方的黄经。有上升用上升，没有就用白羊 0°（平面盘惯例）。"""
        return self.asc if self.asc is not None else 0.0


def _house_of(lon: float, cusps: list[float]) -> int:
    """判断黄经落在第几宫。宫头列表首尾相接，需处理跨 0° 的情况。"""
    for i in range(12):
        start = cusps[i]
        end = cusps[(i + 1) % 12]
        span = _norm360(end - start)
        offset = _norm360(lon - start)
        if offset < span:
            return i + 1
    return 12


def _find_aspects(positions: list[Position]) -> list[Aspect]:
    out: list[Aspect] = []
    for i in range(len(positions)):
        for j in range(i + 1, len(positions)):
            p, q = positions[i], positions[j]
            sep = abs(_norm360(p.lon - q.lon))
            if sep > 180:
                sep = 360 - sep
            for kind, exact, orb_max, nature in ASPECTS:
                orb = abs(sep - exact)
                if orb <= orb_max:
                    out.append(Aspect(p.name, q.name, kind, sep, orb, nature))
                    break  # 一对行星只取一个相位
    return out


def _jd_of(y: int, mo: int, d: int, h: int, mi: int, tz: str) -> tuple[float, datetime, datetime]:
    local = datetime(y, mo, d, h, mi, tzinfo=ZoneInfo(tz))
    utc = local.astimezone(ZoneInfo("UTC"))
    jd = swe.julday(utc.year, utc.month, utc.day,
                    utc.hour + utc.minute / 60 + utc.second / 3600, swe.GREG_CAL)
    return jd, local, utc


def _moon_lon(jd: float) -> float:
    (plon, *_), _ = swe.calc_ut(jd, swe.MOON, FLAGS)
    return _norm360(plon)


def compute(
    *,
    year: int,
    month: int,
    day: int,
    hour: int | None,
    minute: int = 0,
    lat: float,
    lon: float,
    tz: str = "Asia/Shanghai",
    house_system: bytes = b"P",  # Placidus
) -> Chart:
    """
    由出生地方时计算星盘。lat 北正南负，lon 东正西负。

    `hour=None` 表示出生时间未知：改用当地正午为参考时刻，并且**不返回上升、天顶
    和宫位**。这三样完全由出生时刻决定（上升每约 2 小时换一个星座），没有时间就
    只能是编的——宁可不给，也不能给个看起来像真的的假值。
    """
    time_known = hour is not None
    jd, local, utc = _jd_of(year, month, day,
                            hour if time_known else 12,
                            minute if time_known else 0, tz)

    positions: list[Position] = []
    for name, pid, glyph in PLANETS:
        (plon, _plat, _dist, slon, *_), _flag = swe.calc_ut(jd, pid, FLAGS)
        positions.append(Position(name, glyph, _norm360(plon), slon))

    cusps: list[float] | None = None
    asc = mc = None
    used_hsys = None
    axes: list[Position] = []

    if time_known:
        # Placidus 在极圈附近（|lat| ≳ 66°）数学上无定义，会直接抛异常。
        # 退化到 Whole Sign：任何纬度都成立，代价只是宫位变成等分 30°。
        for hsys in (house_system, b"W"):
            try:
                raw_cusps, ascmc = swe.houses_ex(jd, lat, lon, hsys, FLAGS)
                cusps = [_norm360(c) for c in raw_cusps[:12]]
                asc, mc = _norm360(ascmc[0]), _norm360(ascmc[1])
                used_hsys = hsys.decode()
                break
            except Exception:
                continue
        if cusps is None:
            raise RuntimeError(f"宫位计算失败：lat={lat} lon={lon} jd={jd}")

        for p in positions:
            p.house = _house_of(p.lon, cusps)
        axes = [
            Position("上升", "Asc", asc, 0.0, 1),
            Position("天顶", "MC", mc, 0.0, _house_of(mc, cusps)),
        ]

    # 时间未知时，月亮当天可能跨星座（月亮约 13°/天）——那样连月亮星座都不能给准话
    moon_uncertain = False
    if not time_known:
        j0, *_ = _jd_of(year, month, day, 0, 0, tz)
        j1, *_ = _jd_of(year, month, day, 23, 59, tz)
        moon_uncertain = int(_moon_lon(j0) // 30) != int(_moon_lon(j1) // 30)

    return Chart(
        positions=positions,
        houses=cusps,
        asc=asc,
        mc=mc,
        aspects=_find_aspects(positions),
        time_known=time_known,
        moon_uncertain=moon_uncertain,
        meta={
            "local_time": local.isoformat(),
            "utc": utc.isoformat(),
            "jd": jd,
            "lat": lat,
            "lon": lon,
            "house_system": used_hsys,
            "house_system_fallback": bool(used_hsys and used_hsys != house_system.decode()),
            "axes": axes,
            "ephemeris": "Moshier",
        },
    )


if __name__ == "__main__":
    # 冒烟测试：1990-06-15 14:30 上海
    c = compute(
        year=1990, month=6, day=15, hour=14, minute=30,
        lat=31.2304, lon=121.4737,
    )
    print(f"UTC {c.meta['utc']}  JD {c.meta['jd']:.5f}  [{c.meta['ephemeris']}]"
          f"  宫位制 {c.meta['house_system']}")
    print(f"上升 {SIGNS[int(c.asc // 30)]} {c.asc % 30:.2f}°   "
          f"天顶 {SIGNS[int(c.mc // 30)]} {c.mc % 30:.2f}°")
    print("-" * 46)
    for p in c.positions:
        print(f"  {p.label():<24} 第{p.house}宫")
    print("-" * 46)
    print(f"相位 {len(c.aspects)} 条：")
    for a in sorted(c.aspects, key=lambda x: x.orb)[:6]:
        print(f"  {a.a}-{a.b} {a.kind} 容许{a.orb:.2f}° 强度{a.strength:.2f}")

    # 时间未知：只给得出太阳和外行星，上升/宫位一律不给
    print()
    u = compute(year=1990, month=6, day=15, hour=None, lat=31.2304, lon=121.4737)
    print(f"[时间未知] asc={u.asc}  houses={u.houses}  月亮跨星座={u.moon_uncertain}")
    print(f"           太阳 {u.get('太阳').sign}  月亮 {u.get('月亮').sign}"
          f"{' (当天跨星座，不可给准话)' if u.moon_uncertain else ''}")
