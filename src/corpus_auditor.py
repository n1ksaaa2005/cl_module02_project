from __future__ import annotations
import csv, hashlib, re, unicodedata
from pathlib import Path
WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё]+", re.UNICODE)

def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def stable_id(prefix: str, value: str, n: int = 12) -> str:
    return prefix + "_" + sha256_text(value)[:n]

def normalize_text(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).strip().split())

def tokens(text: str) -> list[str]:
    return WORD_RE.findall(normalize_text(text).lower())

def jaccard(a: str, b: str) -> float:
    sa, sb = set(tokens(a)), set(tokens(b))
    if not sa and not sb: return 1.0
    if not sa or not sb: return 0.0
    return len(sa & sb) / len(sa | sb)

REQUIRED_FIELDS = ("record_key","source_key","source_name","license","genre","date","text")

def validate_rows(rows):
    if not rows: raise ValueError("Пустой корпус: нет записей для аудита")
    for i, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise ValueError(f"Некорректная запись {i}: ожидался словарь")
        missing = set(REQUIRED_FIELDS) - set(row)
        if missing:
            raise ValueError(f"Запись {i}: отсутствуют обязательные поля: {sorted(missing)}")
        empty = [k for k in REQUIRED_FIELDS if not isinstance(row[k], str) or not row[k].strip()]
        if empty:
            raise ValueError(f"Запись {i}: пустые или некорректные значения: {empty}")

def load_csv(path: Path) -> list[dict[str,str]]:
    with path.open(encoding="utf-8", newline="") as f:
        rows=list(csv.DictReader(f))
    required={"record_key","source_key","source_name","license","genre","date","text"}
    if not rows: raise ValueError("Пустой corpus")
    missing=required-set(rows[0])
    if missing: raise ValueError(f"Нет обязательных столбцов: {sorted(missing)}")
    validate_rows(rows)
    return rows

def audit_rows(rows, near_threshold: float=0.80):
    if not 0 <= near_threshold <= 1: raise ValueError("near_threshold должен быть между 0 и 1")
    validate_rows(rows)
    audit=[]
    seen_records=set()
    for row in rows:
        record_key=row.get("record_key","").strip()
        if not record_key: raise ValueError("Нужен устойчивый record_key каждой исходной записи")
        source_id=stable_id("src",row["source_key"])
        record_id=stable_id("rec",source_id+"|"+record_key)
        if record_id in seen_records: raise ValueError("Повтор record_key внутри источника")
        seen_records.add(record_id)
        raw_hash=sha256_text(row["text"])
        norm_hash=sha256_text(normalize_text(row["text"]).lower())
        document_id=stable_id("doc",source_id+"|"+raw_hash)
        audit.append({**row,"source_id":source_id,"record_id":record_id,"document_id":document_id,
                      "unit_id":stable_id("unit",document_id+"|1"),
                      "raw_sha256":raw_hash,"normalized_sha256":norm_hash,
                      "privacy_risk":"YES" if "@" in row["text"] else "NO"})
    parent=list(range(len(audit)))
    def find(x):
        while parent[x]!=x:
            parent[x]=parent[parent[x]]; x=parent[x]
        return x
    def union(a,b):
        a,b=find(a),find(b)
        if a!=b: parent[b]=a
    relations=[]
    for i in range(len(audit)):
        for j in range(i+1,len(audit)):
            exact=audit[i]["normalized_sha256"]==audit[j]["normalized_sha256"]
            sim=jaccard(audit[i]["text"],audit[j]["text"])
            if exact or sim>=near_threshold:
                union(i,j); relations.append((i,j,"EXACT" if exact else "NEAR",sim))
    fam={}
    for i in range(len(audit)):
        root=find(i)
        if root not in fam:
            members=sorted(audit[k]["document_id"] for k in range(len(audit)) if find(k)==root)
            fam[root]=stable_id("fam","|".join(members))
    members_by_family={}
    for i,row in enumerate(audit):
        row["family_id"]=fam[find(i)]
        row["duplicate_status"]="UNIQUE"
        members_by_family.setdefault(row["family_id"], []).append(i)
    # Choose a stable representative per family; never use CSV row position.
    for members in members_by_family.values():
        ordered=sorted(members,key=lambda k:(audit[k]["source_key"],
                                          audit[k]["record_key"],audit[k]["record_id"]))
        seen_hashes={audit[ordered[0]]["normalized_sha256"]}
        for k in ordered[1:]:
            norm=audit[k]["normalized_sha256"]
            if norm in seen_hashes:
                audit[k]["duplicate_status"]="EXACT_DUPLICATE"
            else:
                audit[k]["duplicate_status"]="NEAR_DUPLICATE"
                seen_hashes.add(norm)
    return audit,relations

def query_token(rows, token: str):
    token=token.lower()
    return [r for r in rows if token in tokens(r["text"])]

def query_regex(rows, pattern: str):
    rx=re.compile(pattern,re.IGNORECASE)
    return [r for r in rows if rx.search(r["text"])]

def annotation_audit(path_a: Path, path_b: Path):
    def read(p):
        with p.open(encoding="utf-8",newline="") as f:
            reader=csv.DictReader(f)
            if not reader.fieldnames or not {"item_id","label"} <= set(reader.fieldnames):
                raise ValueError(f"Missing annotation columns: {p}")
            records={}
            for line_no, row in enumerate(reader,start=2):
                item=(row.get("item_id") or "").strip()
                label=(row.get("label") or "").strip()
                if not item or not label:
                    raise ValueError(f"Missing annotation item/label: {p}, row {line_no}")
                if item in records:
                    raise ValueError(f"Duplicate annotation item_id: {p}, {item}")
                records[item]=row
            return records
    a,b=read(path_a),read(path_b)
    if set(a)!=set(b):
        raise ValueError(f"Annotation item_id mismatch: only A={sorted(set(a)-set(b))}; only B={sorted(set(b)-set(a))}")
    ids=sorted(a); out=[]; agree=0
    for item in ids:
        if a[item].get("text") != b[item].get("text"):
            raise ValueError(f"Annotation text mismatch for item_id={item}")
        same=a[item]["label"]==b[item]["label"]; agree+=int(same)
        out.append({"item_id":item,"label_a":a[item]["label"],"label_b":b[item]["label"],
                    "agreement":"AGREE" if same else "DISAGREE"})
    return out, agree/len(ids) if ids else 0.0
