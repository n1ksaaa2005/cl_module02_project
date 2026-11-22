"""Пограничные тесты, связанные с моим вопросом ЛР1 (дефисные существительные)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from corpus_auditor import tokens, query_token, query_regex, jaccard


class HyphenTests(unittest.TestCase):

    def test_hyphen_splits_token(self):
        # Ограничение для моего вопроса ЛР1: дефис разрезает слово на два токена
        self.assertEqual(tokens("Чат-бот"), ["чат", "бот"])

    def test_token_query_misses_hyphenated_noun(self):
        # TOKEN_EXACT никогда не находит дефисное слово, regex находит
        rows = [{"text": "Чат-бот помог"}]
        self.assertEqual(len(query_token(rows, "чат-бот")), 0)
        self.assertEqual(len(query_regex(rows, r"чат-бот")), 1)

    def test_hyphen_vs_space_indistinguishable(self):
        # «чат-бот» и «чат бот» для метрики Жаккара одинаковы
        self.assertEqual(jaccard("чат-бот работает", "чат бот работает"), 1.0)


if __name__ == "__main__":
    unittest.main()