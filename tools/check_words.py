#!/usr/bin/env python3
"""
文案禁用词检查。

用法：
    python tools/check_words.py content/            # 查目录
    python tools/check_words.py - < draft.txt       # 查标准输入
    echo "这段文案" | python tools/check_words.py -

有命中时退出码为 1，方便挂进 CI 或 git hook。
"""

from __future__ import annotations

import pathlib
import re
import sys

# 硬红线：撞上就是算命/预测，不许出现在任何用户可见文案里
BANNED = [
    "预测", "运势", "吉凶", "命运", "改运", "算命", "破解", "化解",
    "转运", "必然", "一定会", "正缘", "姻缘", "桃花", "犯太岁", "流年",
    "注定", "命中", "预示", "劫难", "灾祸",
]

# 单字词容易误伤（如「劫」在「打劫」里），用词组匹配
BANNED_CTX = [
    (r"[^\w]劫[^\w]|^劫|劫$", "劫"),
    (r"[^\w]灾[^\w]|^灾|灾$", "灾"),
]

# 软警告：不是禁词，但通常意味着在写预测而不是描述
WARN = [
    (r"20\d{2}\s*[年到\-~至]\s*20\d{2}", "具体年份区间 → 疑似时间预测"),
    (r"20\d{2}\s*年", "具体年份 → 疑似时间预测"),
    (r"会越来越", "结果预测"),
    (r"将会|即将", "未来时态"),
    (r"你会遇到|会遇到", "事件预测"),
    (r"大概率", "概率化预测仍是预测"),
]

SUFFIX = {".md", ".txt", ".json", ".py", ".html", ".ttml", ".js"}


IGNORE_MARK = "check-words: ignore-file"


def scan(text: str, label: str) -> tuple[list[str], list[str]]:
    """
    只扫「用户可见文案」。跳过三类内容，它们是在描述规则而不是投放给用户：
      - 带 ignore-file 标记的整个文件（如本规格文档本身）
      - Markdown 引用块（`>` 开头）——我们用它写批注
      - 围栏代码块
    """
    if IGNORE_MARK in text:
        return [], []

    hits, warns = [], []
    in_fence = False
    for ln, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or stripped.startswith(">"):
            continue
        for w in BANNED:
            for m in re.finditer(re.escape(w), line):
                s = max(0, m.start() - 12)
                hits.append(f"  {label}:{ln}  【{w}】  …{line[s:m.end() + 12]}…")
        for pat, w in BANNED_CTX:
            for m in re.finditer(pat, line):
                s = max(0, m.start() - 12)
                hits.append(f"  {label}:{ln}  【{w}】  …{line[s:m.end() + 12]}…")
        for pat, why in WARN:
            for m in re.finditer(pat, line):
                s = max(0, m.start() - 12)
                warns.append(f"  {label}:{ln}  ({why})  …{line[s:m.end() + 12]}…")
    return hits, warns


def main() -> int:
    args = sys.argv[1:] or ["content"]
    all_hits: list[str] = []
    all_warns: list[str] = []

    if args == ["-"]:
        h, w = scan(sys.stdin.read(), "stdin")
        all_hits, all_warns = h, w
    else:
        files: list[pathlib.Path] = []
        for a in args:
            p = pathlib.Path(a)
            if p.is_dir():
                files += [f for f in p.rglob("*") if f.suffix in SUFFIX]
            elif p.is_file():
                files.append(p)
        for f in files:
            h, w = scan(f.read_text(encoding="utf-8", errors="ignore"), str(f))
            all_hits += h
            all_warns += w

    if all_hits:
        print(f"✗ 禁用词命中 {len(all_hits)} 处：")
        print("\n".join(all_hits))
    if all_warns:
        print(f"\n⚠ 疑似预测性表述 {len(all_warns)} 处（需人工判断）：")
        print("\n".join(all_warns))
    if not all_hits and not all_warns:
        print("✓ 未发现问题")

    return 1 if all_hits else 0


if __name__ == "__main__":
    sys.exit(main())
