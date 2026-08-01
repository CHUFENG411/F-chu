"""
生成三套主题的星盘对比预览页。

跑法：./.venv/bin/python build_preview.py
产物：out/*.svg + preview/index.html
"""

from __future__ import annotations

import pathlib

from engine.chart_svg import render
from engine.ephemeris import SIGNS, compute
from engine.themes import THEMES

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "out"
PREVIEW = ROOT / "preview"

# 样例盘：1990-06-15 14:30 上海
SAMPLE = dict(year=1990, month=6, day=15, hour=14, minute=30, lat=31.2304, lon=121.4737)
TITLE = "双子座 · 天秤上升"
SUBTITLE = "1990.06.15  14:30  上海"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    PREVIEW.mkdir(exist_ok=True)

    chart = compute(**SAMPLE)
    sun, moon = chart.get("太阳"), chart.get("月亮")
    title = f"{sun.sign}日 · {moon.sign}月 · {SIGNS[int(chart.asc // 30)]}升"

    cards = []
    for key, theme in THEMES.items():
        svg = render(chart, theme, title=title, subtitle=SUBTITLE)
        (OUT / f"{key}.svg").write_text(svg, encoding="utf-8")
        cards.append(f"""
      <figure class="card" data-theme="{key}">
        <div class="frame">{svg}</div>
        <figcaption>
          <h2>{theme.name}</h2>
          <p>{theme.blurb}</p>
          <button class="pick" data-k="{key}">选这个</button>
        </figcaption>
      </figure>""")

    # 出生时间未知的免费版：无上升、无宫位，图上必须写清楚缺了什么
    nt = compute(**{**SAMPLE, "hour": None, "minute": 0})
    nt_title = f"{nt.get('太阳').sign}日 · {nt.get('月亮').sign}月"
    nt_svg = render(nt, THEMES["deep_space"],
                    title=nt_title, subtitle="1990.06.15  上海  ·  时间未知")
    (OUT / "deep_space_notime.svg").write_text(nt_svg, encoding="utf-8")
    cards.append(f"""
      <figure class="card" data-theme="notime">
        <div class="frame">{nt_svg}</div>
        <figcaption>
          <h2>时间未知 · 免费版</h2>
          <p>上升每约 2 小时换一个星座，没有出生时间就只能是编的。所以这版
             <strong style="color:#C9A961">不画宫位、不给上升</strong>，
             并在图上写清缺了什么。它的定位是引流，不是残次品。</p>
          <button class="pick" data-k="notime">选这个</button>
        </figcaption>
      </figure>""")

    html = f"""<!doctype html>
<meta charset="utf-8">
<title>星盘视觉方案对比</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; background:#08090D; color:#E8E8EC; padding:48px 32px 96px;
         font-family:'PingFang SC','Hiragino Sans GB',system-ui,sans-serif; }}
  header {{ max-width:1400px; margin:0 auto 44px; }}
  h1 {{ font-size:26px; font-weight:600; margin:0 0 10px; letter-spacing:1px; }}
  header p {{ margin:0; color:#7B8098; font-size:14px; line-height:1.75; max-width:70ch; }}
  .grid {{ display:grid; gap:32px; max-width:1400px; margin:0 auto;
           grid-template-columns:repeat(auto-fit,minmax(340px,1fr)); }}
  .card {{ margin:0; background:#0F1117; border:1px solid #1E2130; border-radius:16px;
           overflow:hidden; transition:border-color .25s, transform .25s; }}
  .card:hover {{ border-color:#3A4058; transform:translateY(-3px); }}
  .card.sel {{ border-color:#C9A961; }}
  .frame svg {{ display:block; width:100%; height:auto; }}
  figcaption {{ padding:20px 22px 24px; }}
  figcaption h2 {{ font-size:17px; margin:0 0 8px; font-weight:600; }}
  figcaption p {{ font-size:13px; line-height:1.75; color:#7B8098; margin:0 0 16px; }}
  .pick {{ background:none; border:1px solid #333A52; color:#A8AEC8; padding:8px 18px;
           border-radius:999px; font-size:13px; cursor:pointer; font-family:inherit; }}
  .pick:hover {{ border-color:#C9A961; color:#E8D5A3; }}
  .card.sel .pick {{ background:#C9A961; border-color:#C9A961; color:#0B0E1A; }}
  /* 缩到手机尺寸检查可读性——这是唯一重要的验收标准 */
  .mini {{ max-width:1400px; margin:56px auto 0; }}
  .mini h3 {{ font-size:14px; color:#7B8098; font-weight:500; margin:0 0 16px; }}
  .mini .row {{ display:flex; gap:20px; flex-wrap:wrap; }}
  .mini .row > div {{ width:180px; }}
  .mini svg {{ width:100%; height:auto; border-radius:8px; }}
</style>
<header>
  <h1>星盘视觉方案 · 三选一</h1>
  <p>同一张盘（1990.06.15 14:30 上海），三套主题。判断标准只有一条：
     <strong style="color:#C9A961">缩到手机截图大小时还认不认得出、好不好看</strong>——
     所以一定要看页面底部的缩略对比，那个才是用户真实看到的尺寸。</p>
</header>
<div class="grid">{''.join(cards)}</div>
<div class="mini">
  <h3>↓ 手机分享尺寸实测（180px 宽）</h3>
  <div class="row">{''.join(f'<div>{(OUT / f"{k}.svg").read_text(encoding="utf-8")}</div>' for k in THEMES)}</div>
</div>
<script>
  document.querySelectorAll('.pick').forEach(b => b.onclick = () => {{
    document.querySelectorAll('.card').forEach(c => c.classList.remove('sel'));
    b.closest('.card').classList.add('sel');
    console.log('选定主题:', b.dataset.k);
  }});
</script>
"""
    (PREVIEW / "index.html").write_text(html, encoding="utf-8")
    print(f"生成 {len(THEMES)} 套主题 → out/")
    for k in THEMES:
        print(f"  out/{k}.svg  {(OUT / f'{k}.svg').stat().st_size / 1024:.1f} KB")
    print(f"预览页 → preview/index.html")


if __name__ == "__main__":
    main()
