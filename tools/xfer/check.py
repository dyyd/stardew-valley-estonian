"""Check translated batch files: python3 check.py <batch.json> [...]  (reads NNNN.out.json next to each)."""
import json, re, sys, pathlib
PH = re.compile(r'<x id="(\d+)"/>')
INSERT = re.compile(r'^(@|%[a-z][a-z0-9]*|\{\d+\}|\[[^\]]+\]|\{[A-Za-z][^{}]*\})$')
BAD_CHARS = set("šžŠŽ–—„“”’… ")
def check(batch_path):
    b = json.loads(pathlib.Path(batch_path).read_text(encoding="utf-8"))
    outp = pathlib.Path(str(batch_path).replace(".json", ".out.json"))
    if not outp.exists():
        return [f"{batch_path}: no out file"]
    o = json.loads(outp.read_text(encoding="utf-8"))
    probs = []
    if o.get("batch") != b.get("batch"):
        probs.append("batch name mismatch")
    got = {int(r["id"]): r.get("et") or "" for r in o.get("rows", [])}
    for row in b["rows"]:
        rid = int(row["id"]); et = got.get(rid)
        if not et:
            probs.append(f"{rid}: missing"); continue
        want = sorted(int(i) for i in PH.findall(row["en"]))
        have = sorted(int(i) for i in PH.findall(et))
        if want != have:
            probs.append(f"{rid}: placeholders {want} vs {have}")
        codes = row.get("codes") or {}
        for m in PH.finditer(et):
            c = codes.get(m.group(1), "")
            if c != "[#]" and INSERT.match(c) and re.match(r"-?[^\W\d_]", et[m.end():]) and not re.match(r"g(?![^\W\d_])", et[m.end():]):
                probs.append(f"{rid}: case ending glued to {c}")
        if PH.sub("", row["en"]).count("/") != PH.sub("", et).count("/"):
            probs.append(f"{rid}: '/' count differs")
        bad = sorted(set(et) & BAD_CHARS)
        if bad:
            probs.append(f"{rid}: forbidden chars {bad}")
    return [f"{batch_path}: {p}" for p in probs]
if __name__ == "__main__":
    allp = [p for f in sys.argv[1:] for p in check(f)]
    print("\n".join(allp) if allp else "OK")
    sys.exit(1 if allp else 0)
