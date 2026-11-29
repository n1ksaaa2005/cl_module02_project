from __future__ import annotations
import sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from corpus_auditor import normalize_text, stable_id, jaccard, audit_rows, query_token, annotation_audit

class AuditorTests(unittest.TestCase):
    def test_annotation_rejects_missing_id(self):
        import tempfile, csv
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td:
            a,b=Path(td)/"a.csv",Path(td)/"b.csv"
            for p,ids in [(a,["one","two"]),(b,["one"])]:
                with p.open("w",encoding="utf8",newline="") as f:
                    w=csv.DictWriter(f,fieldnames=["item_id","label"])
                    w.writeheader()
                    w.writerows({"item_id":i,"label":"CLEAR"} for i in ids)
            with self.assertRaisesRegex(ValueError,"item_id mismatch"):
                annotation_audit(a,b)
    def test_annotation_rejects_duplicate_id(self):
        import tempfile, csv
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td:
            a,b=Path(td)/"a.csv",Path(td)/"b.csv"
            for p,ids in [(a,["one","one"]),(b,["one","two"])]:
                with p.open("w",encoding="utf8",newline="") as f:
                    w=csv.DictWriter(f,fieldnames=["item_id","label"])
                    w.writeheader()
                    w.writerows({"item_id":i,"label":"CLEAR"} for i in ids)
            with self.assertRaisesRegex(ValueError,"Duplicate annotation item_id"):
                annotation_audit(a,b)
    def test_annotation_rejects_text_mismatch(self):
        import tempfile, csv
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td:
            a,b=Path(td)/"a.csv",Path(td)/"b.csv"
            for p,value in ((a,"original text"),(b,"different text")):
                with p.open("w",encoding="utf8",newline="") as f:
                    writer=csv.DictWriter(f,fieldnames=["item_id","text","label"])
                    writer.writeheader()
                    writer.writerow({"item_id":"one","text":value,"label":"CLEAR"})
            with self.assertRaisesRegex(ValueError,"Annotation text mismatch"):
                annotation_audit(a,b)
    def test_normalize_spaces(self): self.assertEqual(normalize_text("  a   b  "),"a b")
    def test_stable_id_repeatable(self): self.assertEqual(stable_id("x","abc"),stable_id("x","abc"))
    def test_stable_id_changes(self): self.assertNotEqual(stable_id("x","abc"),stable_id("x","abd"))
    def test_jaccard_identity(self): self.assertEqual(jaccard("язык и корпус","язык и корпус"),1.0)
    def test_jaccard_range(self): self.assertTrue(0 <= jaccard("a b","b c") <= 1)
    def test_exact_duplicate(self):
        rows=[{"record_key":"r1","source_key":"s","source_name":"S","license":"CC0","genre":"g","date":"2026","text":"Текст"},
              {"record_key":"r2","source_key":"s","source_name":"S","license":"CC0","genre":"g","date":"2026","text":"Текст"}]
        audit,_=audit_rows(rows); self.assertEqual(audit[1]["duplicate_status"],"EXACT_DUPLICATE")
    def test_distinct_record_identity(self):
        rows=[{"record_key":key,"source_key":"s","source_name":"S","license":"CC0","genre":"g","date":"2026","text":"same content"} for key in ("one","two")]
        audit,relations=audit_rows(rows)
        self.assertNotEqual(audit[0]["record_id"],audit[1]["record_id"])
        self.assertEqual(audit[0]["document_id"],audit[1]["document_id"])
        self.assertEqual(relations[0][2],"EXACT")
    def test_record_id_stable_on_reorder(self):
        rows=[{"record_key":key,"source_key":"s","source_name":"S","license":"CC0","genre":"g","date":"2026","text":value} for key,value in (("one","alpha"),("two","beta"))]
        a,_=audit_rows(rows)
        b,_=audit_rows(list(reversed(rows)))
        self.assertEqual({x["record_key"]:x["record_id"] for x in a},{x["record_key"]:x["record_id"] for x in b})
    def test_duplicate_status_invariant_to_csv_reorder(self):
        rows=[{"record_key":key,"source_key":"s","source_name":"S",
               "license":"CC0","genre":"news","date":"2026-09-01",
               "text":value} for key,value in
               [("a","Alpha beta gamma"),("b","Alpha beta gamma"),("c","Alpha beta gamma delta")]]
        forward,_=audit_rows(rows,0.70)
        backward,_=audit_rows(list(reversed(rows)),0.70)
        statuses=lambda result: {x["record_key"]:x["duplicate_status"] for x in result}
        self.assertEqual(statuses(forward),statuses(backward))
        self.assertEqual(statuses(forward),{"a":"UNIQUE","b":"EXACT_DUPLICATE","c":"NEAR_DUPLICATE"})
    def test_raw_preserved(self):
        text="  Текст   с пробелами "
        rows=[{"record_key":"r3","source_key":"s","source_name":"S","license":"CC0","genre":"g","date":"2026","text":text}]
        audit,_=audit_rows(rows); self.assertEqual(audit[0]["text"],text)
    def test_privacy_flag(self):
        rows=[{"record_key":"r4","source_key":"s","source_name":"S","license":"X","genre":"g","date":"2026","text":"a@b.test"}]
        audit,_=audit_rows(rows); self.assertEqual(audit[0]["privacy_risk"],"YES")
    def test_threshold_validation(self):
        with self.assertRaises(ValueError): audit_rows([],1.2)
        with self.assertRaisesRegex(ValueError,"Пустой корпус"): audit_rows([])
        valid={"record_key":"r1","source_key":"s","source_name":"S","license":"CC0","genre":"g","date":"2026","text":"Корпус"}
        for field in valid:
            incomplete={k:v for k,v in valid.items() if k!=field}
            with self.subTest(missing=field), self.assertRaisesRegex(ValueError,"отсутствуют обязательные поля"):
                audit_rows([incomplete])
            empty={**valid,field:"  "}
            with self.subTest(blank=field), self.assertRaisesRegex(ValueError,"пустые или некорректные значения"):
                audit_rows([empty])
        with self.assertRaisesRegex(ValueError,"пустые или некорректные значения"):
            audit_rows([{**valid,"text":None}])
    def test_token_query_not_substring(self):
        rows=[{"text":"язык"},{"text":"языковой"}]
        self.assertEqual(len(query_token(rows,"язык")),1)
if __name__=="__main__": unittest.main()
