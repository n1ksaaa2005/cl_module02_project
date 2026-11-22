import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from corpus_auditor import audit_rows

class MyTest2(unittest.TestCase):
    def test_id_stable(self):
        # Проверяем, что ID не меняются при перестановке строк
        rows = [
            {"record_key":"1","source_key":"s","source_name":"S","license":"CC0","genre":"g","date":"2026","text":"А"},
            {"record_key":"2","source_key":"s","source_name":"S","license":"CC0","genre":"g","date":"2026","text":"Б"}
        ]
        a, _ = audit_rows(rows)
        b, _ = audit_rows(list(reversed(rows)))
        self.assertEqual(a[0]["document_id"], b[1]["document_id"])