"""Additional corpus-audit cases beyond the teaching fixtures."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from corpus_auditor import audit_rows,jaccard

def row(key,text,source="s"):
    return dict(record_key=key,source_key=source,source_name=source,license="CC0",
                genre="synthetic",date="2026-11-29",text=text)

class AdditionalAuditTests(unittest.TestCase):
    def test_exact_across_sources_preserves_provenance(self):
        audit,links=audit_rows([row("1","Один текст","a"),row("1","Один текст","b")])
        self.assertNotEqual(audit[0]["document_id"],audit[1]["document_id"])
        self.assertNotEqual(audit[0]["record_id"],audit[1]["record_id"])
        self.assertEqual(audit[0]["family_id"],audit[1]["family_id"])
        self.assertEqual(links[0][2],"EXACT")

    def test_family_can_be_transitive(self):
        rows=[row("1","кот дом"),row("2","кот дом сад"),row("3","дом сад")]
        self.assertLess(jaccard(rows[0]["text"],rows[2]["text"]),.6)
        audit,links=audit_rows(rows,.6)
        self.assertEqual(len(links),2)
        self.assertEqual(len({r["family_id"] for r in audit}),1)

    def test_repeated_record_key_rejected_within_source(self):
        with self.assertRaisesRegex(ValueError,"Повтор record_key"):
            audit_rows([row("1","Первый"),row("1","Второй")])

    def test_missing_license_is_rejected(self):
        r=row("1","Текст");r["license"]=""
        with self.assertRaises(ValueError):
            audit_rows([r])
