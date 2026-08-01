"""
星盘视觉主题。

设计前提：这张图唯一的目的是「被用户截图发出去」。因此所有取舍围绕一条标准——
在手机屏幕上缩到一半大小时，它还好不好看、认不认得出。

由此推出三条硬约束，所有主题必须遵守：
  1. 相位线是背景纹理，不是主体。永远比行星符号弱。
  2. 行星符号是视觉焦点，字号最大、对比最强。
  3. 底部署名区是社交货币（"这是我的图"），必须留，但要轻。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    key: str
    name: str
    blurb: str                # 一句话说明这套风格卖给谁

    bg: str                   # 画布底色
    bg_inner: str             # 内圈底色（制造纵深）
    ring: str                 # 主结构线
    ring_soft: str            # 次级结构线（宫位分隔）
    sign_glyph: str           # 星座符号
    sign_band: str            # 星座环带底色
    planet: str               # 行星符号
    planet_halo: str          # 行星符号背后的衬底
    label: str                # 度数/宫位小字
    accent: str               # 上升/天顶轴线
    aspect_hard: str          # 四分/对分
    aspect_soft: str          # 三分/六分
    aspect_major: str         # 合相
    footer: str               # 底部署名

    ring_w: float = 1.0       # 主线宽
    aspect_w: float = 0.9     # 相位线宽
    aspect_alpha: float = 0.5 # 相位线整体不透明度上限
    glow: bool = False        # 是否给行星加发光滤镜
    grain: bool = False       # 是否加纸张颗粒


DEEP_SPACE = Theme(
    key="deep_space",
    name="深空鎏金",
    blurb="当代占星产品主流方向。深底金线，截图发朋友圈最出片，客单价撑得住。",
    bg="#0B0E1A",
    bg_inner="#111527",
    ring="#C9A961",
    ring_soft="#3A4060",
    sign_glyph="#E8D5A3",
    sign_band="#161B30",
    planet="#F5E6C8",
    planet_halo="#1C2138",
    label="#7A82A8",
    accent="#E0B84C",
    aspect_hard="#C4644F",
    aspect_soft="#5B8FA8",
    aspect_major="#C9A961",
    footer="#5A6188",
    ring_w=1.1,
    aspect_w=0.85,
    aspect_alpha=0.55,
    glow=True,
)

ANTIQUE = Theme(
    key="antique",
    name="古典铜版",
    blurb="羊皮纸+铜版画。有收藏感和权威感，适合走「专业占星」而非「娱乐测试」的定位。",
    bg="#F2EAD8",
    bg_inner="#EFE5CF",
    ring="#5A4632",
    ring_soft="#B8A98C",
    sign_glyph="#4A3826",
    sign_band="#E7DAC0",
    planet="#33261A",
    planet_halo="#F2EAD8",
    label="#8A7658",
    accent="#9C5B2E",
    aspect_hard="#9C5B2E",
    aspect_soft="#5E7A6B",
    aspect_major="#5A4632",
    footer="#9A8268",
    ring_w=1.3,
    aspect_w=0.75,
    aspect_alpha=0.42,
    grain=True,
)

SOFT_MIST = Theme(
    key="soft_mist",
    name="柔雾莫兰迪",
    blurb="浅色低饱和。小红书审美，女性向转化最好，但高级感天花板低一点。",
    bg="#F7F4F2",
    bg_inner="#FFFFFF",
    ring="#B9A9A0",
    ring_soft="#E2D9D4",
    sign_glyph="#8C7A72",
    sign_band="#F0EAE6",
    planet="#5C4E48",
    planet_halo="#FFFFFF",
    label="#B0A29B",
    accent="#C08B7A",
    aspect_hard="#C79A90",
    aspect_soft="#9DB0AE",
    aspect_major="#B9A9A0",
    footer="#C2B6B0",
    ring_w=1.0,
    aspect_w=0.8,
    aspect_alpha=0.40,
)

THEMES = {t.key: t for t in (DEEP_SPACE, ANTIQUE, SOFT_MIST)}
