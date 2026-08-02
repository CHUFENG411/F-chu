import unittest

from engine.llm import FLASH_MODEL, PRO_MODEL, choose_model, split_reply


class SplitReplyTests(unittest.TestCase):
    def test_extracts_three_trailing_questions_without_separator(self):
        full = (
            "这段模糊感不是你不够关心，而是你接住了太多外界情绪。\n\n"
            "– 如果我正在一段亲近关系里，这种模糊感会更严重吗？\n"
            "– 为什么我能感知到别人的情绪，却更难说清自己需要什么？\n"
            "– 如果我不去分析这些吸来的情绪，会不会显得我不够关心？"
        )

        body, chips = split_reply(full)

        self.assertEqual(body, "这段模糊感不是你不够关心，而是你接住了太多外界情绪。")
        self.assertEqual(chips, [
            "如果我正在一段亲近关系里，这种模糊感会更严重吗？",
            "为什么我能感知到别人的情绪，却更难说清自己需要什么？",
            "如果我不去分析这些吸来的情绪，会不会显得我不够关心？",
        ])


class ModelRoutingTests(unittest.TestCase):
    def test_opening_and_followup_use_flash(self):
        self.assertEqual(choose_model("开始吧", purpose="opening"), FLASH_MODEL)
        self.assertEqual(choose_model("给三个追问", purpose="followup"), FLASH_MODEL)

    def test_single_direct_question_uses_flash(self):
        self.assertEqual(choose_model("我为什么总在最后关头犹豫？"), FLASH_MODEL)

    def test_multi_topic_deep_question_uses_pro(self):
        question = "请结合我的事业、亲密关系和原生家庭，系统分析这个长期模式的根源。"
        self.assertEqual(choose_model(question), PRO_MODEL)


if __name__ == "__main__":
    unittest.main()
