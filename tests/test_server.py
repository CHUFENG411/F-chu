import json
import time
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from engine import guard
from server import Handler


class DailyLimitTests(unittest.TestCase):
    def setUp(self):
        self._per_ip = guard.PER_IP_PER_DAY
        self._global = guard.GLOBAL_PER_DAY
        guard.PER_IP_PER_DAY = 100
        guard.GLOBAL_PER_DAY = 1000
        guard._hits.clear()
        guard._day.clear()
        guard._day_stamp[0] = time.strftime("%Y-%m-%d")
        guard._global_day[0] = 0

    def tearDown(self):
        guard.PER_IP_PER_DAY = self._per_ip
        guard.GLOBAL_PER_DAY = self._global
        guard._hits.clear()
        guard._day.clear()
        guard._global_day[0] = 0

    def test_allows_exactly_one_hundred_user_questions_per_day(self):
        for _ in range(100):
            self.assertEqual(guard.check("203.0.113.8"), (True, ""))

        allowed, message = guard.check("203.0.113.8")

        self.assertFalse(allowed)
        self.assertIn("100", message)

    def test_opening_generation_does_not_consume_user_question_quota(self):
        self.assertEqual(
            guard.check("203.0.113.8", count_for_ip=False),
            (True, ""),
        )

        for _ in range(100):
            self.assertEqual(guard.check("203.0.113.8"), (True, ""))

        self.assertFalse(guard.check("203.0.113.8")[0])


class ChatPostTests(unittest.TestCase):
    def test_large_chat_history_is_sent_in_post_body(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        history = json.dumps([
            {"role": "user", "content": "问" * 4000},
            {"role": "assistant", "content": "答" * 4000},
        ], ensure_ascii=False)
        body = urlencode({
            "date": "2000-01-01",
            "time": "12:00",
            "city": "北京",
            "msg": "继续聊聊。",
            "history": history,
        }).encode()
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/chat",
            data=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )

        try:
            with patch("server.guard_check", return_value=(True, "")), patch(
                "server.stream_chat",
                return_value=iter([
                    "你现在卡住的不是能力，是节奏。\n---\n",
                    "- 我可以先调整哪个具体动作？\n",
                    "- 我怎么判断自己又在旧模式里？\n",
                    "- 哪种环境更适合我的节奏？",
                ]),
            ):
                with urlopen(request, timeout=5) as response:
                    payload = response.read().decode()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

        self.assertIn('"t": "done"', payload)
        self.assertIn("哪种环境更适合我的节奏", payload)


if __name__ == "__main__":
    unittest.main()
