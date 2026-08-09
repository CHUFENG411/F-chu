"""
公开体验时的防护：限流 + 花销上限。

为什么必须有：一旦把服务暴露到公网，任何人都能反复调用 /api/chat，
而每次调用都在花 DeepSeek 的真金白银。没有闸门 = 余额被刷光，
或者被人拿去当免费的通用聊天机器人用。

这是「给别人体验」的前提，不是可选项。
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

# ---- 阈值 ----
# 每个用户每天最多正式提问 100 次；开场问题不占这 100 次，仍计入全站花销。
PER_IP_PER_MIN = 0          # 单 IP 每分钟对话次数（0 = 不限）
PER_IP_PER_DAY = 100        # 单 IP 每天正式提问次数
GLOBAL_PER_DAY = 1000       # 全站每天对话次数（保护余额，唯一硬闸门）

_lock = threading.Lock()
_hits: dict[str, deque[float]] = defaultdict(deque)
_day: dict[str, int] = defaultdict(int)
_day_stamp = [time.strftime("%Y-%m-%d")]
_global_day = [0]


def _roll_day() -> None:
    today = time.strftime("%Y-%m-%d")
    if today != _day_stamp[0]:
        _day_stamp[0] = today
        _day.clear()
        _global_day[0] = 0


def check(ip: str, *, count_for_ip: bool = True) -> tuple[bool, str]:
    """返回 (是否放行, 拒绝原因)。原因是给用户看的，要说人话。"""
    now = time.time()
    with _lock:
        _roll_day()

        if _global_day[0] >= GLOBAL_PER_DAY:
            return False, "今天的体验名额用完了，明天再来。"

        if count_for_ip and PER_IP_PER_DAY and _day[ip] >= PER_IP_PER_DAY:
            return False, f"今天的 {PER_IP_PER_DAY} 次已经聊完了，明天继续。"

        q = _hits[ip]
        while q and now - q[0] > 60:
            q.popleft()
        if PER_IP_PER_MIN and len(q) >= PER_IP_PER_MIN:
            return False, "慢一点，喘口气再问。"

        q.append(now)
        if count_for_ip:
            _day[ip] += 1
        _global_day[0] += 1
        return True, ""


def stats() -> dict:
    with _lock:
        _roll_day()
        return {"date": _day_stamp[0], "global_today": _global_day[0],
                "cap": GLOBAL_PER_DAY, "per_ip_cap": PER_IP_PER_DAY,
                "unique_ips": len(_day)}
