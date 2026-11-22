import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from corpus_auditor import normalize_text

class MyTest1(unittest.TestCase):
    def test_extra_spaces(self):
        # Проверяем, что лишние пробелы удаляются
        self.assertEqual(normalize_text("  Привет   мир  "), "Привет мир")