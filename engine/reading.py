"""
解读组装：把 analyze() 的钩子 + copy.toml 的文案 拼成用户看到的那篇东西。

文案全部来自预写模板库，不做 AI 实时生成——零边际成本、可人工全量预审、
被抽查时你事先知道内容是什么。
"""

from __future__ import annotations

import pathlib
import tomllib
from dataclasses import dataclass

from .analysis import Hooks, analyze
from .ephemeris import SIGNS, Chart

COPY_PATH = pathlib.Path(__file__).parent.parent / "content" / "copy.toml"

CN_NUM = ["", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二"]


def _load() -> dict:
    with COPY_PATH.open("rb") as f:
        return tomllib.load(f)


COPY = _load()


@dataclass
class Section:
    key: str          # 用于定位是哪条模板，方便审校和 A/B
    heading: str      # 「太阳 双子 · 第9宫」
    title: str        # 「你的核心驱力」
    text: str

    def chars(self) -> int:
        return len(self.text)


def _house_phrase(house: int, time_known: bool) -> str:
    """有出生时间才写宫位。没有时间硬写宫位就是编的。"""
    if not time_known or not house:
        return ""
    return f"第{CN_NUM[house]}宫"


# 个人行星。只有两端都在这里面的相位才拿来写文案——
# 掺进外行星，组合会从 10 种炸到 53 种，而且最高频的是冥王-海王这类世代相位，
# 同代人全都一样，写了等于没写。
KEY_PLANETS = {"太阳", "月亮", "水星", "金星", "火星"}


def _key_aspect(chart: Chart):
    """取两端都是个人行星、且最精确的那个相位。约 97.3% 的盘有。"""
    cand = [a for a in chart.aspects if a.a in KEY_PLANETS and a.b in KEY_PLANETS]
    return min(cand, key=lambda a: a.orb) if cand else None


def _variant(entry: dict, seed: int) -> str:
    """
    从一个钩子的变体池里确定性地取一条。

    撞车发生在单段：所有「太阳双子」的人共享同一段文案，用户一对比就祛魅。
    解法是给每个钩子写多条变体，用盘里的稳定数字（行星在星座内的度数 0~29）
    做种子来选——同星座、不同度数的人拿到不同变体，把「随便两个朋友一对比就撞」
    推远到「生辰非常接近才撞」。

    关键：种子必须来自盘本身（确定性），否则同一次出生信息会得到不同文案，
    破坏「输入同样信息即可找回」。绝不能用 random。
    """
    variants = entry.get("variants")
    if variants:
        return variants[seed % len(variants)]
    return entry["text"]


def build(chart: Chart, hooks: Hooks | None = None) -> list[Section]:
    h = hooks or analyze(chart)
    out: list[Section] = []

    # ---- 太阳：核心驱力 ----
    sun = chart.get("太阳")
    if sun and sun.sign in COPY.get("sun", {}):
        e = COPY["sun"][sun.sign]
        hp = _house_phrase(sun.house, chart.time_known)
        out.append(Section(
            key=f"sun.{sun.sign}",
            heading=f"太阳 {sun.sign}" + (f" · {hp}" if hp else ""),
            title=e["title"],
            text=_variant(e, int(sun.degree_in_sign)).replace("{house}", hp),
        ))

    # ---- 月亮：情绪底色 ----
    moon = chart.get("月亮")
    if moon and moon.sign in COPY.get("moon", {}):
        e = COPY["moon"][moon.sign]
        hp = _house_phrase(moon.house, chart.time_known)
        text = _variant(e, int(moon.degree_in_sign)).replace("{house}", hp)
        # 时间未知且月亮当天跨星座 → 连月亮星座都不能给准话，必须说明
        if chart.moon_uncertain:
            text += "（你出生当天月亮正好跨越星座边界，没有出生时间无法确定落在哪一边，这段仅供参考。）"
        out.append(Section(
            key=f"moon.{moon.sign}",
            heading=f"月亮 {moon.sign}" + (f" · {hp}" if hp else ""),
            title=e["title"],
            text=text,
        ))

    # ---- 上升：社交界面。没有出生时间就没有上升，直接跳过 ----
    if chart.time_known and chart.asc is not None:
        asc_sign = SIGNS[int(chart.asc // 30)]
        if asc_sign in COPY.get("asc", {}):
            e = COPY["asc"][asc_sign]
            out.append(Section(
                key=f"asc.{asc_sign}",
                heading=f"{asc_sign} 上升",
                title=e["title"],
                text=_variant(e, int(chart.asc % 30)),
            ))

    # ---- 元素配比：覆盖率 100%，是所有解读的兜底底座 ----
    if h.dominant_element and h.dominant_element in COPY.get("element_dom", {}):
        e = COPY["element_dom"][h.dominant_element]
        n = h.elements.get(h.dominant_element, 0)
        out.append(Section(
            key=f"element_dom.{h.dominant_element}",
            heading=f"{h.dominant_element}象 {n} 颗",
            title=e["title"],
            text=e["text"],
        ))
    # 缺某一象也是信息，但只写第一个，写多了变成罗列
    for lack in h.lacking_elements[:1]:
        if lack in COPY.get("element_lack", {}):
            e = COPY["element_lack"][lack]
            out.append(Section(
                key=f"element_lack.{lack}",
                heading=f"没有{lack}象",
                title=e["title"],
                text=e["text"],
            ))

    # ---- 个人行星相位：覆盖率 97.3% ----
    a = _key_aspect(chart)
    if a:
        pair = "-".join(sorted([a.a, a.b]))
        tone = "紧张" if a.nature == "hard" else "和谐"
        for k in (f"{pair}-{tone}", f"{pair}-和谐"):   # 紧张相没写就退回和谐
            if k in COPY.get("aspect", {}):
                e = COPY["aspect"][k]
                out.append(Section(
                    key=f"aspect.{k}",
                    heading=f"{a.a} {a.kind} {a.b}",
                    title=e["title"],
                    text=e["text"].replace("{aspect}", f"成{a.kind}（容许 {a.orb:.2f}°）"),
                ))
                break

    # ---- 相位格局：覆盖率 52%，有就写，没有不留空 ----
    hl = h.headline
    if hl and hl.kind in COPY.get("pattern", {}):
        e = COPY["pattern"][hl.kind]
        out.append(Section(
            key=f"pattern.{hl.kind}",
            heading=f"{hl.kind}" + (f" · {hl.detail}" if hl.detail else ""),
            title=e["title"],
            text=e["text"].replace("{members}", "、".join(hl.members)),
        ))

    return out


def render_text(sections: list[Section]) -> str:
    parts = []
    for s in sections:
        parts.append(f"## {s.heading} —— {s.title}\n\n{s.text}")
    return "\n\n".join(parts)


if __name__ == "__main__":
    from .ephemeris import compute

    print("=" * 62)
    print("有出生时间（完整版）")
    print("=" * 62)
    c = compute(year=1990, month=6, day=15, hour=14, minute=30,
                lat=31.2304, lon=121.4737)
    secs = build(c)
    print(render_text(secs))
    print(f"\n[{len(secs)} 段，共 {sum(s.chars() for s in secs)} 字]")

    print()
    print("=" * 62)
    print("时间未知（免费版）—— 上升段自动消失，太阳段不带宫位")
    print("=" * 62)
    u = compute(year=1990, month=6, day=15, hour=None, lat=31.2304, lon=121.4737)
    usecs = build(u)
    print(render_text(usecs))
    print(f"\n[{len(usecs)} 段，共 {sum(s.chars() for s in usecs)} 字]")
