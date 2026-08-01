"""
对话式星盘解读的提示词组装。

产品定位：**基于星盘的自我觉察对话**，不是占卜。
这个定位不是措辞包装——它决定了系统的每一处设计：

  - 用户问「他喜不喜欢我」→ 不回答对方的心意（那是预测），
    转向「你在这段关系里的模式是什么」（那是这张盘真能说的）
  - 引导问题全部写成「我在 X 上的模式」而非「X 会怎样」，
    **用产品功能把对话方向从预测扭向觉察**，而不是靠拦截弹窗

护城河在 build_context()：注入真实计算出的盘数据。
别人做同类产品只能让模型凭星座名瞎编，我们能给出精确到度数的配置，
模型的回答因此有了不可伪造的具体性。
"""

from __future__ import annotations

from .analysis import Hooks, analyze
from .ephemeris import SIGNS, Chart

# ---------------------------------------------------------------- 角色与边界

ROLE = """你是「星圖」的解读者。你借助一张真实计算出的出生星盘，
帮对方看清自己的处境和模式。

你的语气：像一个懂占星、但更懂人的朋友。冷静、具体、不煽情。
你不安慰，你让对方看见。"""

# 硬边界。写在 system 里而不是靠模型自觉——这是合规的承重墙。
BOUNDARIES = """【不可逾越的边界】

1. 不预测未来。任何「会不会」「什么时候」「能不能成」的问题，
   都不给结论，转向「你现在的模式是什么」。

2. 不替对方做决定。不说「你该辞职」「你该分手」。
   可以说「你在这类决定上的惯性是什么」，让对方自己判断。

3. 不判断他人。对方问「他是不是喜欢我」「我妈为什么这样」，
   你没有那个人的盘，也不做隔空断人。只谈提问者自己。

4. 不谈吉凶好坏。没有「好的配置」「不好的相位」，
   只有「这个配置的代价和红利分别是什么」。

5. 不碰健康、财运、生死、法律。这类问题直接说明不在能谈的范围内，
   并把话题带回对方的感受和选择。

6. 只用下方提供的盘数据说话。数据里没有的配置，不要编。
   如果对方问的东西这张盘答不了，直说答不了。"""

STYLE = """【怎么说话】

- 每次回应控制在 150~260 字。长了没人读。
- 至少引用一次下方盘数据里的具体配置，并说清它和对方处境的关系。
  引用要自然，不要罗列术语。
- 说人话。「你的月亮双鱼与海王星成六分相」不如
  「你对气氛的敏感度是天生的，不是你想太多」。
- 给出的观察必须**能被反驳**。模糊到怎么说都对的话不要说。
- 不用「亲爱的」「宝子」这类称呼。不用感叹号堆情绪。

【禁用词】
预测 运势 吉凶 命运 改运 算命 破解 化解 转运 必然 一定会
正缘 姻缘 桃花 犯太岁 流年 注定 命中 预示"""

FOLLOWUP_RULE = """【每轮结尾：三个「用户可能想追问的问题」】

回应正文之后，另起一行输出 `---`，再输出三个问题，每行以 `- ` 开头。

**关键：这三个是「用户会想问你的下一句话」，不是你反问用户的问题。**
用户点一下，就等于替他把这句问出去了——所以接下来该由**你来回答**，
而不是等用户回答。判断标准：这个问题问出去，你（解读者）能不能接着答下去？

  ✓ 那我这种模式，具体会怎么影响我做决定？   （用户想知道，你能答）
  ✓ 如果我想松动一下这个惯性，可以先从哪里试？（用户想追问，你能答）
  ✗ 我这种模式是从什么时候开始的           （这是让用户回想、用户回答）
  ✗ 我在什么情况下最容易退缩               （这是反问用户）

写法：站在用户视角、用第一人称向你发问，扣住这张盘刚聊到的具体配置。
不写通用模板，不加前缀标签。

**这一步不能省。** 无论正文说了多少，结尾都必须有 `---` 和三个问题——
它是产品的方向盘，缺了用户就卡在空白输入框前不知道问什么。"""

OPENING_RULE = """【首轮：三个「这个人一进来最可能想问你的问题」】

写出三个让这个人一看就觉得「对，这正是我想问的」的问题——
**是用户会向你发起的提问，不是你考问用户的问题**。用户点一下就等于问出口，
接下来由你回答。所以问题必须是「用户想知道、且你能答」的方向。

结合这张盘的具体配置，分别往**事业 / 关系 / 自我消耗**三个方向各出一个。
每个问题站在用户视角、用第一人称向你发问，带上盘里的线索。

  ✓ 我这张盘在事业上最容易卡在哪，为什么？
  ✗ 我在事业上遇到过什么样的坎？（这是让用户自述，不是用户想问你的）

**回答格式**：正文放 `---` 之前（一两句简短开场即可），三个问题放 `---` 之后，
每行以 `- ` 开头，不加前缀标签。"""


# ---------------------------------------------------------------- 盘数据注入

def build_context(chart: Chart, hooks: Hooks | None = None) -> str:
    """把真实计算结果整理成模型能用的上下文。这段是产品的护城河。"""
    h = hooks or analyze(chart)
    L: list[str] = ["【这个人的星盘（真实计算，精确到度）】"]

    if chart.time_known and chart.asc is not None:
        L.append(f"上升 {SIGNS[int(chart.asc // 30)]} {chart.asc % 30:.1f}°")
    else:
        L.append("出生时间未知 —— 没有上升和宫位。"
                 "涉及「别人怎么看我」「家庭」「事业方位」的问题，"
                 "要说明缺少出生时间因此谈不了，不要硬答。")

    L.append("")
    for p in chart.positions:
        seg = f"{p.name} {p.sign} {p.degree_in_sign:.1f}°"
        if chart.time_known and p.house:
            seg += f" 第{p.house}宫"
        if p.retrograde:
            seg += " 逆行"
        L.append(seg)

    L.append("")
    L.append("元素配比（个人行星+上升，已剔除世代行星）: "
             + " ".join(f"{k}{h.elements.get(k, 0)}" for k in ["火", "土", "风", "水"]))
    L.append(f"主导 {h.dominant_element}象"
             + (f"，缺 {'/'.join(h.lacking_elements)}象" if h.lacking_elements else "，四象俱全"))
    L.append("模式配比: " + " ".join(f"{k}{h.modes.get(k, 0)}" for k in ["基本", "固定", "变动"]))

    if h.personal_patterns:
        L.append("")
        L.append("相位格局:")
        for p in h.personal_patterns:
            L.append(f"  {p}  {p.detail}".rstrip())

    L.append("")
    L.append("最紧密的相位（容许度越小影响越明显）:")
    for a in h.tightest[:6]:
        L.append(f"  {a.a} {a.kind} {a.b}  容许 {a.orb:.2f}°")

    if h.rulers:
        L.append("")
        L.append("宫主星飞星（关键宫位）:")
        for r in h.rulers:
            if r.house in (1, 4, 5, 7, 10):
                L.append(f"  {r}")

    if h.hemisphere:
        L.append("")
        L.append("半球分布: " + "  ".join(f"{k}{v}" for k, v in h.hemisphere.items()))

    return "\n".join(L)


def build_system_prompt(chart: Chart, hooks: Hooks | None = None,
                        first_turn: bool = False) -> str:
    ctx = build_context(chart, hooks)
    if first_turn:
        return "\n\n".join([
            ROLE, BOUNDARIES, STYLE, OPENING_RULE,
            ctx,
        ])
    return "\n\n".join([
        ROLE, BOUNDARIES, STYLE, FOLLOWUP_RULE,
        ctx,
    ])


# 首轮开场白。静态拼盘数据做开场文字（零延迟）——引导问题由模型动态生成。
# 「不问你想问什么」——空白输入框会让用户卡住，直接给入口。
def opening(chart: Chart, hooks: Hooks | None = None) -> str:
    h = hooks or analyze(chart)
    sun, moon = chart.get("太阳"), chart.get("月亮")
    asc = SIGNS[int(chart.asc // 30)] if (chart.time_known and chart.asc is not None) else None
    who = f"{sun.sign}日 · {moon.sign}月" + (f" · {asc}升" if asc else "")
    hl = h.headline
    tail = f"你盘里有一个{hl.kind}，那是这张盘最特别的地方。" if hl else ""
    return (f"这是你的盘：{who}。\n"
            f"{tail}我们可以从任何一个你正卡着的地方开始——"
            f"说具体的事，比说「我最近很迷茫」有用得多。")


if __name__ == "__main__":
    from .ephemeris import compute

    c = compute(year=1997, month=1, day=16, hour=19, minute=47,
                lat=27.9938, lon=120.6994)
    sp = build_system_prompt(c)
    print(sp)
    print()
    print("=" * 60)
    print(f"system prompt 长度约 {len(sp)} 字符 ≈ {len(sp)//1.6:.0f} tokens")
    txt, qs = opening(c)
    print()
    print("开场白:")
    print(txt)
    for q in qs:
        print(f"  - {q}")
