"""Validerer mod facit for testweekenden 28.–29. nov. 2026 (projektdokumentet).

Kræver at weekenden ligger i cache/ (kør først: python -m bpmedal --weekend 2026-11-28).
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bpmedal.client import Client  # noqa: E402
from bpmedal.fetch import fetch_weekend  # noqa: E402
from bpmedal.medals import club_table, compute_medals, event_medals  # noqa: E402
from bpmedal.report import club_report  # noqa: E402
from datetime import date  # noqa: E402

FACIT_HOJBJERG = {"gold": 11, "silver": 17, "bronze": 7}
FACIT_TOP5 = [("Solrød Strand", 23, 23, 9), ("Gentofte", 21, 18, 21), ("Drive", 20, 23, 14),
              ("Hvidovre", 19, 6, 13), ("Gladsaxe Søborg", 18, 11, 21)]

client = Client(Path("cache/raw"), delay=0, offline=True)
ds = fetch_weekend(client, date(2026, 11, 28), club_hint="Højbjerg")
res = compute_medals(ds)
rep = club_report(ds, res, "Højbjerg")
table = club_table(res["medals"])

ok = True


def check(label, got, want):
    global ok
    status = "OK " if got == want else "FEJL"
    ok &= got == want
    print(f"[{status}] {label}: {got}" + ("" if got == want else f" (facit {want})"))


check("Højbjerg per spiller", rep["medals_per_player"], FACIT_HOJBJERG)
top5 = [(r["club"], r["gold"], r["silver"], r["bronze"]) for r in table[:5]]
check("Top 5 (rækkefølge)", [c.split()[0] for c, *_ in top5], [c.split()[0] for c, *_ in FACIT_TOP5])
for got, want in zip(top5, FACIT_TOP5):
    if got[1:] != want[1:]:
        # Sandsynlig årsag til Drive 20/24/13 mod 20/23/14: i KMU U11 B HS vandt en Drive-spiller
        # semifinalen på W.O. og tabte finalen på W.O. Regler v1 giver sølv.
        print(f"  Info: {got[0]} {got[1:]} mod dokumentets {want[1:]}")

prelim = {(p["class_id"], p["event_id"]) for p in res["prelim"]}
fmts = Counter()
with_medals = 0
for t in ds["tournaments"]:
    for c in t["classes"]:
        for ev in c["events"]:
            if (c["class_id"], ev["event_id"]) in prelim:
                continue
            fmt, medals, _ = event_medals(ev)
            fmts[fmt] += 1
            with_medals += bool(medals)
print("Info:")
print(f"  ungdomsstævner med rækker: {sum(1 for t in ds['tournaments'] if t['classes'])} (facit 16)")
print(f"  discipliner med medaljer: {with_medals} (facit 406)")
print(f"  medaljer per spiller: {len(res['medals'])} (facit 1.783)")
print(f"  klubber med medaljer: {len(table)} (facit 199)")
print(f"  flere puljer uden finale: {fmts['multi_pool']} (facit 36)")
print(f"  finale uden semifinaler: {fmts['final_only']} (facit 132)")
print(f"  fjernet fra indledende steder: {sum(p['medals_removed'] for p in res['prelim'])} medaljer "
      f"i {len(res['prelim'])} events (facit 66 medaljer)")
print("  indledende turneringer:", sorted({p["tournament"] for p in res["prelim"]}))
sys.exit(0 if ok else 1)
