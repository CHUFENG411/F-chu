"""
DeepSeek 接入 + 运行时内容过滤。

为什么需要运行时过滤：改成 AI 实时生成后，CLAUDE.md 里「可人工全量预审」
这条防线就失效了。而《生成式AI服务管理暂行办法》第 9 条规定
**提供者承担网络信息内容生产者责任**——模型说的每句话，法律上算我们说的。

所以必须双向过滤：
  入口：拦「算命式提问」，改写成觉察式问法（reframe）
  出口：拦预测性表述，命中就重生成或降级
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import urllib.error
import urllib.request

API_BASE = "https://api.deepseek.com"
FLASH_MODEL = "deepseek-v4-flash"
PRO_MODEL = "deepseek-v4-pro"

_DEEP_ROUTE_HINTS = (
    "深入", "详细", "系统", "综合", "完整", "根源", "底层",
    "第一性原理", "长期模式", "结合前面", "多个角度", "对比分析",
)
_ROUTE_TOPICS = (
    ("事业", "工作", "职业", "学业"),
    ("关系", "感情", "伴侣", "恋爱"),
    ("家庭", "父母", "原生家庭"),
    ("情绪", "内耗", "焦虑", "安全感"),
    ("金钱", "财务", "收入", "投资"),
    ("行动", "选择", "决定", "自我"),
)


def choose_model(user: str, history: list[dict] | None = None,
                 purpose: str = "chat") -> str:
    """不增加一次分类调用，用问题本身决定快答或深答。"""
    if purpose in ("opening", "followup"):
        return FLASH_MODEL

    q = re.sub(r"\s+", "", user or "")
    topic_count = sum(any(word in q for word in group)
                      for group in _ROUTE_TOPICS)
    needs_depth = (len(q) >= 72 or topic_count >= 2
                   or any(hint in q for hint in _DEEP_ROUTE_HINTS))
    return PRO_MODEL if needs_depth else FLASH_MODEL


def _load_key() -> str:
    if key := os.environ.get("DEEPSEEK_API_KEY"):
        return key
    env = pathlib.Path(__file__).parent.parent / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("DEEPSEEK_API_KEY="):
                return line.split("=", 1)[1].strip()
    return ""


API_KEY = _load_key()

# ---------------------------------------------------------------- 内容过滤

# 出口硬红线：模型吐出这些词说明它在算命，不能发给用户
BANNED_OUT = [
    "预测", "运势", "吉凶", "命运", "改运", "算命", "破解", "化解",
    "转运", "正缘", "姻缘", "桃花", "犯太岁", "流年", "注定", "命中注定",
    "预示", "必然会", "一定会",
    # 「X运」是最容易漏的一类：单独的「运势」在列表里，
    # 但「事业运/财运/感情运/健康运」不含「运势」二字，会整个漏过去。
    "事业运", "财运", "感情运", "健康运", "爱情运", "偏财", "正财",
    "大运", "走运", "霉运", "劫难", "灾祸",
]

# 出口软警告：疑似在预测，记录下来供人工抽查
WARN_OUT = [
    (r"20\d{2}\s*年", "具体年份"),
    (r"会遇到|将会|即将", "未来时态"),
    (r"大概率|多半会", "概率化的未来断言"),
    (r"你应该(分手|辞职|结婚|复合)", "替用户决定"),
]

# 入口：算命式提问 → 觉察式改写。不是拒绝回答，是换个问法接住
REFRAME = [
    (r"(他|她|对方).*(喜欢|爱|在乎).*我", "我在这段关系里最在意的是什么"),
    (r"(会不会|能不能|什么时候).*(复合|和好|回来)", "我在这件事上还没放下的是什么"),
    (r"我该不该(分手|离婚|辞职|跳槽|考研|复合)", "我在这个决定上反复卡住的点是什么"),
    (r"(什么时候|哪一年).*(结婚|脱单|遇到|发财|升职)", "我现在最想改变的是什么"),
    (r"(财运|运势|事业运|感情运|健康)怎么样", "我最近消耗最大的地方在哪"),
    (r"(算|测).*(命|运|姻缘|财)", "我想弄明白自己的哪一种模式"),
]


def check_output(text: str) -> tuple[bool, list[str]]:
    """返回 (是否安全, 命中项)。硬红线命中即不安全。"""
    hits = [w for w in BANNED_OUT if w in text]
    warns = [why for pat, why in WARN_OUT if re.search(pat, text)]
    return (not hits), hits + [f"疑似:{w}" for w in warns]


def reframe_input(q: str) -> tuple[str, str | None]:
    """
    算命式提问 → 觉察式。返回 (送给模型的问题, 给用户看的提示)。

    不直接拒绝——拒绝会让用户觉得产品没用。换个角度接住，
    既守住边界又保住体验。
    """
    for pat, alt in REFRAME:
        if re.search(pat, q):
            # 保留用户给出的现实细节（例如「一有矛盾他就冷处理」）。
            # 只替换不能回答的目标，不能把整个问题压成一句泛化提问。
            reframed = (f"用户的原话：{q}\n\n"
                        f"不要判断他人内心或替用户做决定。"
                        f"保留原话里的现实细节，把回答重心转为：{alt}。")
            return reframed, "这个问题星盘答不了，但可以换个角度看："
    return q, None


# ---------------------------------------------------------------- 调用

class LLMUnavailable(Exception):
    """没配 key、欠费、网络不通等——调用方据此降级到示范应答。"""


def _post(payload: dict, stream: bool):
    if not API_KEY:
        raise LLMUnavailable("未配置 DEEPSEEK_API_KEY")
    req = urllib.request.Request(
        f"{API_BASE}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {API_KEY}"},
    )
    try:
        return urllib.request.urlopen(req, timeout=60)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "ignore")
        try:
            msg = json.loads(body)["error"]["message"]
        except Exception:
            msg = body[:200]
        raise LLMUnavailable(f"HTTP {e.code}: {msg}") from e
    except Exception as e:
        raise LLMUnavailable(str(e)) from e


def stream_chat(system: str, history: list[dict], user: str,
                purpose: str = "chat"):
    """
    流式生成。逐段 yield 文本。

    history 只保留近几轮——盘数据在 system 里常驻，不能让它滚出窗口，
    那是这个产品唯一的护城河。
    """
    msgs = [{"role": "system", "content": system}] + history + \
           [{"role": "user", "content": user}]
    model = choose_model(user, history, purpose)
    resp = _post({"model": model, "messages": msgs, "stream": True,
                  "thinking": {"type": "enabled"},
                  "reasoning_effort": "low", "max_tokens": 4096}, stream=True)
    for raw in resp:
        line = raw.decode("utf-8", "ignore").strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            break
        try:
            delta = json.loads(data)["choices"][0]["delta"]
        except Exception:
            continue
        if piece := delta.get("content"):
            yield piece


def to_segments(text: str) -> list[dict]:
    """
    模型会自发用 Markdown（**粗体**）。转成**平台无关的结构化片段**，
    而不是 HTML——小程序没有 innerHTML，吃不了 <em> 标签。

    输出形如：
        [{"p": [{"t":"你的月亮"}, {"t":"四分天王星","em":true}, ...]}, ...]
    每个客户端自己决定怎么渲染：H5 用 <em>，小程序用 <text class="em">。
    这是「不制造单向门」的具体做法——接口层不绑定任何一端的渲染方式。
    """
    t = re.sub(r"(?m)^\s*[-*]\s+", "· ", text.strip())
    out: list[dict] = []
    for para in re.split(r"\n{2,}", t):
        if not para.strip():
            continue
        runs: list[dict] = []
        for chunk in re.split(r"(\*\*.+?\*\*)", para.replace("\n", " ")):
            if not chunk:
                continue
            if chunk.startswith("**") and chunk.endswith("**"):
                runs.append({"t": chunk[2:-2], "em": True})
            else:
                runs.append({"t": chunk})
        out.append({"p": runs})
    return out


def split_reply(full: str) -> tuple[str, list[str]]:
    """按提示词约定，`---` 之后是三个引导问题。"""
    if "---" in full:
        body, _, tail = full.partition("---")
    else:
        body, tail = full, ""
        # 模型偶尔会漏掉分隔线，却仍在正文末尾给出三个项目符号问题。
        # 只识别「结尾连续、至少三条、每条都以问号收尾」的块，避免把
        # 正文里的普通建议列表误当成引导问题。
        lines = full.rstrip().splitlines()
        trailing: list[str] = []
        cut = len(lines)
        for i in range(len(lines) - 1, -1, -1):
            line = lines[i].strip()
            if not line:
                if trailing:
                    cut = i
                continue
            match = re.match(r"^[-–—·•*]\s+(.+[？?])$", line)
            if not match:
                break
            trailing.append(match.group(1).strip())
            cut = i
        if len(trailing) >= 3:
            body = "\n".join(lines[:cut]).rstrip()
            tail = "\n".join(reversed(trailing))
    qs = [re.sub(r"^[-·•*\s]+", "", ln).strip()
          for ln in tail.splitlines() if ln.strip()]
    # 把 Markdown 标记的粗体去掉（前端有自己的强调方式），
    # 同时去掉"1. **事业**: "这类编号前缀——只留下以"我"开头的问题
    qs = [re.sub(r"\*\*(.+?)\*\*", r"\1", q) for q in qs if q]
    # 去掉编号/领域前缀（"1. 事业："/"2. 关系：" 等）
    qs = [re.sub(r"^\d+\.\s*\*?\*?(事业|关系|消耗|自我|情感|财富|健康|家庭|成长|内在)[:：]?\*?\*?\s*", "", q).strip() for q in qs]
    # 过滤掉明显不是问题的行（太短、或看起来是标题）。
    # 不强制问号结尾——中文追问未必带「？」，强制会误删。
    qs = [q for q in qs if len(q) >= 4]
    return body.strip(), qs[:3]


if __name__ == "__main__":
    print(f"API key: {'已配置' if API_KEY else '缺失'}")
    if API_KEY:
        try:
            req = urllib.request.Request(
                f"{API_BASE}/user/balance",
                headers={"Authorization": f"Bearer {API_KEY}"})
            bal = json.loads(urllib.request.urlopen(req, timeout=15).read())
            cny = next((b for b in bal["balance_infos"] if b["currency"] == "CNY"), {})
            print(f"账户可用: {bal['is_available']}   余额 ¥{cny.get('total_balance')}")
        except Exception as e:
            print("余额查询失败:", e)

    print("\n入口改写测试:")
    for q in ["他到底喜不喜欢我", "我该不该辞职", "我今年财运怎么样",
              "我总是在关系里退缩", "什么时候能脱单"]:
        alt, note = reframe_input(q)
        mark = "→ 改写" if note else "→ 放行"
        print(f"  {q:20} {mark}  {alt}")

    print("\n出口过滤测试:")
    for t in ["你的月亮双鱼让你对气氛敏感",
              "明年你的事业运会好转",
              "这个配置注定你会遇到对的人"]:
        ok, hits = check_output(t)
        print(f"  {'放行' if ok else '拦截'}  {t}   {hits or ''}")
