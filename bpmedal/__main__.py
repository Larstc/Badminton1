"""Kommandolinje: hent en uge, beregn medaljer og byg siden.

Eksempler:
    python -m bpmedal                       # ugen der indeholder i går (man–søn)
    python -m bpmedal --weekend 2026-11-28  # ugen med denne dato (alle dage i ugen virker)
    python -m bpmedal --weekend 2026-11-28 --offline   # kun cache, ingen kald
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .client import Client
from .fetch import default_week, fetch_weekend, week_saturday
from .medals import RULESET, club_table, compute_medals
from .report import club_report
from .site import write_site

log = logging.getLogger("bpmedal")


def write_match_files(dataset: dict, out: Path) -> None:
    """Alle kampe som JSON (fuldt datasæt) og CSV (én række per kamp)."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "dataset.json").write_text(json.dumps(dataset, ensure_ascii=False, indent=1),
                                      encoding="utf-8")
    with open(out / "matches.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["tournament_id", "tournament", "class_id", "class", "event_id", "discipline",
                    "section", "section_kind", "group", "match_no",
                    "side1_ids", "side1_names", "side1_clubs",
                    "side2_ids", "side2_names", "side2_clubs", "winner", "result", "walkover"])
        for t in dataset["tournaments"]:
            for c in t["classes"]:
                for ev in c["events"]:
                    for m in ev["matches"]:
                        def j(side, k):
                            return "|".join(str(p[k] or "") for p in side)
                        w.writerow([t["tournament_id"], t["title"], c["class_id"], c["name"],
                                    ev["event_id"], ev["discipline"], m["section"],
                                    m["section_kind"], m["group"] or "", m["match_no"],
                                    j(m["side1"], "id"), j(m["side1"], "name"), j(m["side1"], "club"),
                                    j(m["side2"], "id"), j(m["side2"], "name"), j(m["side2"], "club"),
                                    m["winner"] or "", m["result"], int(m["walkover"])])


def write_medal_files(result: dict, out: Path) -> None:
    with open(out / "medals.csv", "w", newline="", encoding="utf-8") as f:
        cols = ["tournament_id", "tournament", "class_id", "class", "age", "level", "event_id",
                "discipline", "medal", "how", "player_id", "player", "club", "ruleset"]
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(result["medals"])
    for name in ("skipped", "warnings", "prelim"):
        (out / f"{name}.json").write_text(json.dumps(result[name], ensure_ascii=False, indent=1),
                                          encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="bpmedal", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--weekend", help="en dato i ugen, YYYY-MM-DD (standard: ugen der indeholder i går)")
    ap.add_argument("--club", default=os.environ.get("BP_CLUB", "Højbjerg"))
    ap.add_argument("--names", choices=["full", "short", "none"],
                    default=os.environ.get("BP_NAME_MODE", "short"),
                    help="navnevisning på siden: full, short (Fornavn E.) eller none")
    ap.add_argument("--cache", type=Path, default=Path("cache"),
                    help="mappe til rå svar (gitignored)")
    ap.add_argument("--data", type=Path, default=Path("cache/data"),
                    help="mappe til kampe/medaljer som JSON/CSV (indeholder navne, gitignored)")
    ap.add_argument("--site", type=Path, default=Path("docs"), help="mappe til GitHub Pages")
    ap.add_argument("--delay", type=float, default=1.0, help="sekunder mellem kald")
    ap.add_argument("--refresh", action="store_true", help="ignorér cache og hent alt igen")
    ap.add_argument("--offline", action="store_true", help="brug kun cachen (fejler ved manglende svar)")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    tz = ZoneInfo("Europe/Copenhagen")
    today = datetime.now(tz).date()
    saturday = week_saturday(date.fromisoformat(args.weekend)) if args.weekend else default_week(today)
    log.info("Uge med lørdag %s, klub: %s, navne: %s", saturday, args.club, args.names)

    client = Client(args.cache / "raw", delay=0 if args.offline else args.delay,
                    refresh=args.refresh, offline=args.offline)
    dataset = fetch_weekend(client, saturday, club_hint=args.club)
    result = compute_medals(dataset)

    data_dir = args.data / saturday.isoformat()
    write_match_files(dataset, data_dir)
    write_medal_files(result, data_dir)

    report = club_report(dataset, result, args.club)
    generated = datetime.now(tz).strftime("%d-%m-%Y kl. %H:%M")
    written = write_site(args.site, report, args.names, generated)
    if not report["entries"]:
        log.info("Ingen %s-deltagelser i ugen: ingen ny side, forsiden bliver stående", args.club)

    # Klubtal uden navne kan trygt ligge offentligt.
    pub = args.site / "data"
    pub.mkdir(parents=True, exist_ok=True)
    if result["medals"]:
        (pub / f"klubber-{saturday.isoformat()}.json").write_text(json.dumps({
            "weekend": saturday.isoformat(), "ruleset": RULESET,
            "clubs": club_table(result["medals"]),
        }, ensure_ascii=False, indent=1), encoding="utf-8")

    c = report["medals_per_player"]
    print(f"{args.club} {saturday}: {c['gold']} G / {c['silver']} S / {c['bronze']} B per spiller "
          f"({len(report['entries'])} deltagelser)")
    print(f"Kald: {client.calls}, cache: {client.cache_hits}, fejl: {len(dataset['errors'])}, "
          f"advarsler: {len(result['warnings'])}, indledende events: {len(result['prelim'])}")
    for p in written:
        print("Skrev", p)
    if dataset["errors"]:
        for e in dataset["errors"]:
            log.error(e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
