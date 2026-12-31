"""Copies the parts Claude writes (news, dates, brief, companies, hand-read prices) from ../mineral-watch/data into this folder.
For each price the newer quote date wins, so this never undoes an hourly update. Run: python -I tools/sync.py"""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent / "data"; FROM = HERE.parent.parent / "mineral-watch" / "data"
rd = lambda d, n: json.loads((d / f"{n}.json").read_text(encoding="utf-8"))
wr = lambda n, o: (HERE / f"{n}.json").write_text(json.dumps(o, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
P, Q, S, T = rd(HERE, "prices"), rd(FROM, "prices"), rd(HERE, "sources"), rd(FROM, "sources")
for i, new in Q["items"].items():
    old = P["items"][i]; keep = {}
    for f in ("main", "ex", "cn", "alt", "fob"):
        if old.get(f) and new.get(f) and old[f]["date"] >= new[f]["date"]:
            keep[f] = old[f]
            if f == "main": keep.update({k: old[k] for k in ("d30", "y1") if k in old})
    P["items"][i] = {**new, **keep}
for k, s in T.items():
    if k not in S or s["d"] >= S[k]["d"]: S[k] = s
P["asOf"] = max(P["asOf"], Q["asOf"])
for n in ("news", "policy", "brief", "companies", "minerals"):
    (HERE / f"{n}.json").write_bytes((FROM / f"{n}.json").read_bytes())
wr("prices", P); wr("sources", S); print("synced")
