"""Reproduce the Module 02 outputs without modifying the teaching auditor or RAW.

Run from repository root: python scripts/reproduce.py
Use --write only to save recalculated outputs and an actual run manifest.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import itertools
import json
import platform
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from corpus_auditor import audit_rows, annotation_audit, jaccard, load_csv, normalize_text, query_regex, query_token, tokens

FIELDS = ["record_key", "source_key", "source_name", "license", "genre", "date", "text"]
FORMS = re.compile(r"^(?:чат-бот(?:а|у|ом|е|ы|ов|ам|ами|ах)?|it-специалист(?:а|у|ом|е|ы|ов|ам|ами|ах)?|e-mail(?:а|у|ом|е|ы|ов|ам|ами|ах)?|веб-страниц(?:а|ы|е|у|ей|ою|ам|ами|ах)?|веб-сервер(?:а|у|ом|е|ы|ов|ам|ами|ах)?|веб-приложени(?:е|я|ю|ем|и|й|ям|ями|ях)|ip-адрес(?:а|у|ом|е|ы|ов|ам|ами|ах)?|http-запрос(?:а|у|ом|е|ы|ов|ам|ами|ах)?|dns-сервер(?:а|у|ом|е|ы|ов|ам|ами|ах)?)$", re.I)
HYPHEN = re.compile(r"[A-Za-zА-Яа-яЁё]+(?:-[A-Za-zА-Яа-яЁё]+)*")
LINEAGE = ["record_id", "record_key", "source_id", "document_id", "unit_id", "source_key", "source_name", "raw_sha256"]
RELATIONS = ["record_a", "record_b", "document_a", "document_b", "relation", "jaccard"]

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def tree_sha(root):
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
            h.update(p.relative_to(root).as_posix().encode()); h.update(b"|")
            h.update(p.read_bytes()); h.update(b"|")
    return h.hexdigest()

def csv_write(path, rows, fields=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields or list(rows[0]), lineterminator="\n")
        w.writeheader(); w.writerows(rows)

def links(audit, relations):
    return [dict(record_a=audit[i]["record_id"], record_b=audit[j]["record_id"],
                 document_a=audit[i]["document_id"], document_b=audit[j]["document_id"],
                 relation=kind, jaccard=f"{sim:.3f}") for i,j,kind,sim in relations]

def sensitivity(rows):
    out = []
    for threshold in (.70,.80,.90):
        a,r = audit_rows(rows, threshold)
        out.append(dict(threshold=f"{threshold:.2f}", document_families=len({x["family_id"] for x in a}),
                        exact_relations=sum(k=="EXACT" for _,_,k,_ in r),
                        near_relations=sum(k=="NEAR" for _,_,k,_ in r)))
    return out

def research(out):
    rows = load_csv(ROOT/"data/raw/research_from_lr1.csv")
    passport = json.loads((ROOT/"research/source_passport.json").read_text(encoding="utf-8"))
    by_id = {p["record_key"]:p for p in passport}
    assert len(by_id)==len(rows)==len(passport)
    for row in rows:
        meta = by_id[row["record_key"]]
        for key in FIELDS[:-1]:
            assert row[key]==meta[key], (row["record_key"],key)
        raw = (ROOT/meta["raw_path"]).read_bytes()
        assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==meta["git_blob_sha"]
    audit,relations = audit_rows(rows,.80)
    csv_write(out/"corpus_audit.csv",audit)
    csv_write(out/"lineage_map.csv",[{k:r[k] for k in LINEAGE} for r in audit])
    csv_write(out/"duplicate_report.csv",links(audit,relations),RELATIONS)
    csv_write(out/"threshold_sensitivity.csv",sensitivity(rows))
    pairs = [dict(record_a=a["record_key"],record_b=b["record_key"],
                  jaccard=f"{jaccard(a['text'],b['text']):.6f}",
                  exact="YES" if a["normalized_sha256"]==b["normalized_sha256"] else "NO")
             for a,b in itertools.combinations(audit,2)]
    csv_write(out/"all_pairs.csv",pairs)
    docs = []
    for r in audit:
        if r["duplicate_status"]!="UNIQUE":
            continue
        words=HYPHEN.findall(r["text"])
        a=sum(bool(FORMS.fullmatch(t)) for t in tokens(r["text"]))
        b=sum(bool(FORMS.fullmatch(t)) for t in words)
        docs.append(dict(record_key=r["record_key"],source_key=r["source_key"],family_id=r["family_id"],
                         denominator=len(words),split_hits=a,keep_hits=b,privacy_risk=r["privacy_risk"]))
    csv_write(out/"document_queries.csv",docs)
    groups=[]
    for group in ("all","mdn","doka"):
        d=[r for r in docs if group=="all" or r["source_key"]==group]
        n=sum(r["denominator"] for r in d)
        a=sum(r["split_hits"] for r in d); b=sum(r["keep_hits"] for r in d)
        groups.append(dict(group=group,families=len(d),denominator=n,split_hits=a,keep_hits=b,
                           families_with_hits=sum(r["keep_hits"]>0 for r in d),
                           keep_per_1000=f"{b*1000/n:.6f}" if n else "NA"))
    csv_write(out/"query_summary.csv",groups)
    meta_rows=[]
    for r in audit:
        p=by_id[r["record_key"]]
        meta_rows.append(dict(record_key=r["record_key"],source_key=r["source_key"],genre=r["genre"],
                              date=r["date"],date_type=p["date_type"],license=r["license"],
                              source_url=p["source_url"],attribution_url=p["attribution_url"],
                              raw_file_sha256=sha(ROOT/p["raw_path"]),privacy_risk=r["privacy_risk"]))
    csv_write(out/"metadata_audit.csv",meta_rows)
    print("RESEARCH_AUDIT",len(rows),len({r["family_id"] for r in audit}),len(relations))
    print("RESEARCH_QUERY",groups)

def generate(out):
    raw=ROOT/"data/raw"
    rows=load_csv(raw/"corpus_source.csv")
    audit,rel=audit_rows(rows,.80)
    csv_write(out/"corpus_audit.csv",audit)
    csv_write(out/"lineage_map.csv",[{k:r[k] for k in LINEAGE} for r in audit])
    csv_write(out/"duplicate_report.csv",links(audit,rel),RELATIONS)
    csv_write(out/"query_results.csv",[
        dict(method="TOKEN_EXACT",query="язык",hit_count=len(query_token(audit,"язык"))),
        dict(method="REGEX_SUBSTRING",query="язык",hit_count=len(query_regex(audit,r"язык")))])
    ann,rate=annotation_audit(raw/"annotation_a.csv",raw/"annotation_b.csv")
    csv_write(out/"annotation_audit.csv",ann)
    status=Counter(r["duplicate_status"] for r in audit)
    genres=Counter(r["genre"] for r in audit); licenses=Counter(r["license"] for r in audit)
    (out/"corpus_passport.md").write_text("\n".join([
        "# Corpus passport","",f"- Rows: {len(audit)}",
        f"- Unique document IDs: {len({r['document_id'] for r in audit})}",
        f"- Document families: {len({r['family_id'] for r in audit})}",
        f"- Duplicate status: {dict(status)}",f"- Genres: {dict(genres)}",
        f"- Licenses: {dict(licenses)}",
        f"- Privacy-risk rows: {sum(r['privacy_risk']=='YES' for r in audit)}",
        "- Near-duplicate threshold: 0.80",f"- Annotation agreement rate: {rate:.3f}",
        "- Limitation: учебный mini-corpus не репрезентирует язык или жанр в целом.",""]),encoding="utf-8")
    (out/"data_statement.md").write_text("\n".join([
        "# Data statement","","Учебный синтетический mini-corpus создан внутри Module 2.",
        "Он не содержит реальных персональных данных.",
        "student@example.test — synthetic privacy-risk fixture.",
        "Набор намеренно содержит exact/near duplicates и не предназначен для содержательных выводов о языке.",""]),encoding="utf-8")
    csv_write(out/"threshold_sensitivity.csv",sensitivity(rows))
    transfer,relations=audit_rows(load_csv(raw/"transfer_corpus.csv"),.80)
    csv_write(out/"transfer_audit.csv",transfer)
    print("LEVEL5_TRANSFER_PASS",len(transfer),len({r["family_id"] for r in transfer}),[(k,s) for _,_,k,s in relations])
    extra,exrel=audit_rows(load_csv(ROOT/"data/derived/transfer_extra.csv"),.80)
    csv_write(out/"extra_transfer_audit.csv",extra)
    csv_write(out/"extra_transfer_relations.csv",links(extra,exrel),RELATIONS)
    print("EXTRA_TRANSFER",len(extra),len({r["family_id"] for r in extra}),[(k,s) for _,_,k,s in exrel])
    text=(ROOT/"data/derived/corpus_for_tools.txt").read_text(encoding="utf-8")
    assert text=="\n\n".join(r["text"] for r in rows)
    kwic=[]
    for mode,pattern in (("WHOLE_WORD",r"\bязык\b"),("PREFIX",r"\bязык[а-яё]*\b")):
        for i,m in enumerate(re.finditer(pattern,text,re.I),1):
            kwic.append(dict(method=mode,hit=i,left=re.sub(r"\s+"," ",text[max(0,m.start()-30):m.start()]),
                             match=m.group(),right=re.sub(r"\s+"," ",text[m.end():m.end()+30])))
    csv_write(out/"jigsaw_kwic.csv",kwic)
    research(out/"research_lr1")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--write",action="store_true",help="Save verified outputs and current manifest")
    args=parser.parse_args()
    before=tree_sha(ROOT/"data/raw")
    code=sha(ROOT/"src/corpus_auditor.py")
    subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-v"],cwd=ROOT,check=True)
    with tempfile.TemporaryDirectory() as tmp:
        out=Path(tmp)
        generate(out)
        for p in sorted(out.rglob("*")):
            if not p.is_file(): continue
            target=ROOT/"outputs"/p.relative_to(out)
            if not target.is_file() or target.read_bytes()!=p.read_bytes():
                if not args.write:
                    raise RuntimeError(f"Result differs: {p.relative_to(out)}")
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(p.read_bytes())
        assert before==tree_sha(ROOT/"data/raw"),"RAW changed"
        assert code==sha(ROOT/"src/corpus_auditor.py"),"Auditor changed"
    if args.write:
        raw=ROOT/"data/raw"
        tests=tree_sha(ROOT/"tests")
        run_id=hashlib.sha256(f"{before}|{code}|{tests}|0.80".encode()).hexdigest()[:16]
        commit=subprocess.run(["git","rev-parse","HEAD"],cwd=ROOT,capture_output=True,text=True)
        manifest=dict(module="CL_MODULE_02",dataset_version="module02_synthetic_v1",
                      research_version="lr1_web_pilot_2026_11_29",auditor_version="corpus_auditor_v1",
                      near_duplicate_threshold=.8,run_id=run_id,
                      git_commit=commit.stdout.strip() if commit.returncode==0 else "not_available",
                      input_sha256=sha(raw/"corpus_source.csv"),
                      raw_files_sha256={p.name:sha(p) for p in sorted(raw.glob("*.csv"))},
                      raw_tree_sha256=before,jigsaw_input_sha256=sha(ROOT/"data/derived/corpus_for_tools.txt"),
                      extra_input_sha256=sha(ROOT/"data/derived/transfer_extra.csv"),
                      research_sources_sha256=tree_sha(ROOT/"research/raw"),
                      research_passport_sha256=sha(ROOT/"research/source_passport.json"),
                      reproduction_script_sha256=sha(Path(__file__)),
                      code_sha256=code,tests_sha256=tests,outputs_sha256=tree_sha(ROOT/"outputs"),
                      python_version=sys.version.split()[0],platform=platform.platform())
        (ROOT/"run_manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        print(json.dumps(manifest,ensure_ascii=False,indent=2))
    print("RAW_PRESERVED; CORE_AUDITOR_UNCHANGED; MODULE02_REPRODUCED")

if __name__=="__main__":
    main()
