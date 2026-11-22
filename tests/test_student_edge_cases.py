"""Собственные пограничные (edge case) тесты для corpus_auditor.

Каждый тест фиксирует одно правило, которое я сформулировала сама,
и объясняет, почему это правило важно для корпусного аудита.
"""
import sys
import unicodedata
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from corpus_auditor import normalize_text, jaccard, audit_rows, query_token, query_regex


def make_row(key, text, source="s"):
    """Минимальная корректная запись со всеми обязательными полями."""
    return {"record_key": key, "source_key": source, "source_name": "S",
            "license": "CC0", "genre": "g", "date": "2026", "text": text}


class StudentEdgeCases(unittest.TestCase):

    def test_case_only_difference_is_exact(self):
        # EXACT определяется по normalized_sha256, где текст в нижнем регистре.
        # «Язык» и «язык» — EXACT, хотя raw_sha256 разные.
        audit, relations = audit_rows([make_row("r1", "Язык меняется."),
                                       make_row("r2", "язык меняется.")])
        self.assertNotEqual(audit[0]["raw_sha256"], audit[1]["raw_sha256"])
        self.assertEqual(relations[0][2], "EXACT")
        self.assertEqual(audit[1]["duplicate_status"], "EXACT_DUPLICATE")

    def test_nfd_and_nfc_forms_are_exact(self):
        # «й» можно записать одним символом (NFC) или как «и» + знак (NFD).
        # На экране одинаково; normalize_text приводит к NFC.
        nfc = unicodedata.normalize("NFC", "Мой корпус")
        nfd = unicodedata.normalize("NFD", "Мой корпус")
        self.assertNotEqual(nfc, nfd)
        self.assertEqual(normalize_text(nfc), normalize_text(nfd))
        _, relations = audit_rows([make_row("r1", nfc), make_row("r2", nfd)])
        self.assertEqual(relations[0][2], "EXACT")

    def test_yo_and_ye_are_different_tokens(self):
        # Ограничение: аудитор не отождествляет «ё» и «е».
        self.assertEqual(jaccard("ёж", "еж"), 0.0)

    def test_word_order_gives_jaccard_one_but_near(self):
        # Jaccard сравнивает множества слов, порядок не учитывается.
        self.assertEqual(jaccard("кот видит собаку", "собаку видит кот"), 1.0)
        _, relations = audit_rows([make_row("r1", "кот видит собаку"),
                                   make_row("r2", "собаку видит кот")])
        self.assertEqual(relations[0][2], "NEAR")

    def test_digits_only_texts_become_near(self):
        # В текстах только цифры, буквенных токенов нет:
        # jaccard двух пустых множеств = 1.0 → ложный NEAR.
        self.assertEqual(jaccard("2026", "1999"), 1.0)
        audit, _ = audit_rows([make_row("r1", "2026"), make_row("r2", "1999")])
        self.assertEqual(audit[1]["duplicate_status"], "NEAR_DUPLICATE")

    def test_phone_number_not_flagged_as_privacy_risk(self):
        # Флаг ставится только по «@»: телефон получает NO.
        audit, _ = audit_rows([make_row("r1", "Звоните: +7 900 000-00-00")])
        self.assertEqual(audit[0]["privacy_risk"], "NO")

    def test_threshold_boundaries(self):
        # Пороги 0 и 1 допустимы, -0.01 и 1.01 — нет.
        rows = [make_row("r1", "текст")]
        audit_rows(rows, 0.0)
        audit_rows(rows, 1.0)
        for bad in (-0.01, 1.01):
            with self.subTest(threshold=bad), self.assertRaises(ValueError):
                audit_rows(rows, bad)

    def test_token_vs_regex_on_yazykovoy(self):
        # TOKEN_EXACT не находит «язык» внутри «языковой», REGEX_SUBSTRING находит.
        rows = [{"text": "Языковой стиль важен."}]
        self.assertEqual(len(query_token(rows, "язык")), 0)
        self.assertEqual(len(query_regex(rows, r"язык")), 1)


if __name__ == "__main__":
    unittest.main()