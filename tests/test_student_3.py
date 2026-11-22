import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from corpus_auditor import audit_rows

class MyTest3(unittest.TestCase):
    def test_email_privacy(self):
        # Проверяем, что символ @ помечается как риск
        row = {"record_key":"1","source_key":"s","source_name":"S","license":"CC0","genre":"g","date":"2026","text":"test@email.com"}
        audit, _ = audit_rows([row])
        self.assertEqual(audit[0]["privacy_risk"], "YES")