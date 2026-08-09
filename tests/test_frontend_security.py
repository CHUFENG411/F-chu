import pathlib
import unittest


ROOT = pathlib.Path(__file__).parents[1]


class FrontendSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "demo" / "index.html").read_text(encoding="utf-8")
        cls.api = (ROOT / "web" / "api.js").read_text(encoding="utf-8")

    def test_user_and_streaming_text_are_not_written_as_html(self):
        self.assertIn("d.textContent = text;", self.html)
        self.assertIn("node.textContent = acc;", self.html)
        self.assertNotIn("node.innerHTML = acc.replace", self.html)

    def test_provider_failure_is_disclosed_instead_of_faked(self):
        self.assertIn("内容没有生成", self.html)
        self.assertIn("inp.value = q;", self.html)
        self.assertNotIn("const reply = pickReply(q);", self.html)

    def test_sensitive_requests_use_post_without_query_parameters(self):
        self.assertIn("chart:  (p) => post('/api/chart', p)", self.api)
        self.assertIn("chartPng: (p) => post('/api/chart.png', p, 'blob')", self.api)
        self.assertIn("const url = '/api/chat';", self.api)
        self.assertNotIn("/api/chart.png?", self.api)

    def test_mobile_and_data_disclosures_are_present(self):
        self.assertIn('name="viewport"', self.html)
        self.assertIn("不保存聊天记录", self.html)
        self.assertIn("不作为医疗、法律、投资或人生决定依据", self.html)


if __name__ == "__main__":
    unittest.main()
