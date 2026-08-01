"""
为交互原型导出真实数据。

这一步模拟的是生产环境里服务端 API 会返回的东西：一张星盘 PNG/SVG +
一段由模板库组装的解读。原型不再用硬编码假文案。

跑法：./.venv/bin/python build_demo_data.py
"""

from __future__ import annotations

import json
import pathlib

from engine.analysis import analyze
from engine.chart_svg import render
from engine.ephemeris import SIGNS, compute
from engine.reading import build
from engine.themes import THEMES

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "out"

SAMPLE = dict(year=1990, month=6, day=15, hour=14, minute=30,
              lat=31.2304, lon=121.4737)


def payload(chart, subtitle: str) -> dict:
    h = analyze(chart)
    secs = build(chart)
    sun, moon = chart.get("太阳"), chart.get("月亮")

    title = f"{sun.sign}日 · {moon.sign}月"
    if chart.time_known and chart.asc is not None:
        title += f" · {SIGNS[int(chart.asc // 30)]}升"

    return {
        "title": title,
        "subtitle": subtitle,
        "time_known": chart.time_known,
        "sections": [
            {"key": s.key, "heading": s.heading, "title": s.title, "text": s.text}
            for s in secs
        ],
        # 钩子一并导出，方便在原型里检查哪些还没有对应文案
        "hooks": {
            "elements": h.elements,
            "dominant_element": h.dominant_element,
            "lacking_elements": h.lacking_elements,
            "dominant_mode": h.dominant_mode,
            "headline": str(h.headline) if h.headline else None,
            "patterns": [f"{p}" for p in h.personal_patterns],
            "tightest": [f"{a.a}{a.kind}{a.b} {a.orb:.2f}°" for a in h.tightest[:3]],
        },
    }


def main() -> None:
    OUT.mkdir(exist_ok=True)
    theme = THEMES["deep_space"]

    full = compute(**SAMPLE)
    data = payload(full, "1990.06.15  14:30  上海")
    (OUT / "reading_full.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "deep_space.svg").write_text(
        render(full, theme, title=data["title"], subtitle=data["subtitle"]),
        encoding="utf-8")

    free = compute(**{**SAMPLE, "hour": None, "minute": 0})
    fdata = payload(free, "1990.06.15  上海  ·  时间未知")
    (OUT / "reading_free.json").write_text(
        json.dumps(fdata, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "deep_space_notime.svg").write_text(
        render(free, theme, title=fdata["title"], subtitle=fdata["subtitle"]),
        encoding="utf-8")

    for label, d in (("完整版", data), ("免费版", fdata)):
        n = sum(len(s["text"]) for s in d["sections"])
        print(f"{label}: {len(d['sections'])} 段 / {n} 字")
        for s in d["sections"]:
            print(f"    {s['key']:<14} {s['heading']}")
        miss = [k for k, v in d["hooks"].items() if v in ([], None, "")]
        print(f"    钩子未覆盖: {miss or '无'}")
        print()


if __name__ == "__main__":
    main()
