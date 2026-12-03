"""Medaljeregler v2 og genkendelse af indledende puljesteder.

Regler (fra projektdokumentet):
* Udslag med finale og semifinaler: finalevinder guld, finaletaber sølv,
  begge tabende semifinalister bronze (også ved W.O./afbud).
* Finale uden semifinaler: guld og sølv, ingen bronze.
* Flere finaler i samme disciplin er placeringsspil (puljernes 1'ere, 2'ere,
  3'ere ... i hvert sit spilletræ). Kun det første træ giver medaljer (v2).
* Kun én pulje uden slutspil: top 3 efter puljestilling (bronze kun ved >= 3).
* Flere puljer uden finale: ingen medaljer.
* Indledende puljesteder: tæller ikke (medaljerne afgøres ved finalestævnet).
"""
from __future__ import annotations

import re
from collections import defaultdict

RULESET = "v2"
MEDALS = ("gold", "silver", "bronze")


def _ids(side: list[dict]) -> frozenset:
    return frozenset(p["id"] if p["id"] is not None else f"name:{p['name']}" for p in side)


def _side(m: dict, n: int) -> list[dict]:
    return m["side1"] if n == 1 else m["side2"]


def norm_class(name: str) -> str:
    return re.sub(r"[\s\xa0*]", "", name).upper()


# ------------------------------------------------- indledende puljesteder
def find_preliminary_events(dataset: dict) -> set[tuple[int, int]]:
    """Returnerer {(class_id, event_id)} for events på indledende puljesteder.

    Et event ligner en indledende runde, hvis det ikke selv har en spillet finale, og mindst
    én af dets spillere samme weekend spiller samme række og disciplin i en
    anden turnering, som har en spillet finale. Det kræver ingen navnematch på
    stævnet. (Indledende steder kan have en tom "Finale"-pladsholder uden
    vinder, fordi finalen spilles på finalestævnet.)
    """
    index: dict[tuple[str, str], list[tuple[int, int, int, frozenset, bool]]] = defaultdict(list)
    for t in dataset["tournaments"]:
        for c in t["classes"]:
            for ev in c["events"]:
                players = set()
                for m in ev["matches"]:
                    for p in m["side1"] + m["side2"]:
                        if p["id"] is not None:
                            players.add(p["id"])
                has_final = any(m["section_kind"] == "final" and m["winner"] in (1, 2)
                                for m in ev["matches"])
                key = (norm_class(c["name"]), ev["discipline"])
                index[key].append((t["tournament_id"], c["class_id"], ev["event_id"],
                                   frozenset(players), has_final))
    prelim = set()
    per_tournament: dict[int, list[tuple[int, int, bool]]] = defaultdict(list)
    for entries in index.values():
        for tid, cid, eid, players, has_final in entries:
            hit = False
            if not has_final and players:
                hit = any(tid2 != tid and has_final2 and players & players2
                          for tid2, _, _, players2, has_final2 in entries)
            if players:
                per_tournament[tid].append((cid, eid, hit))
    # Et puljested er en egenskab ved stævnet: er over halvdelen af stævnets
    # events indledende, er hele stævnet det (fx en pulje hvis finale ikke blev
    # registreret på finalestævnet). Et enkelt overlap alene tæller ikke, for en
    # spiller kan godt spille to stævner samme weekend (fx Brande og Brabrand 21. nov.).
    for events in per_tournament.values():
        if sum(hit for _, _, hit in events) * 2 > len(events):
            prelim.update((cid, eid) for cid, eid, _ in events)
    return prelim


# --------------------------------------------------------------- medaljer
def _final_medals(ev: dict) -> tuple[list[tuple[str, list[dict], str]], list[str]]:
    """Medaljer fra finaler og semifinaler. Returnerer (medaljer, advarsler).

    Har en disciplin flere finaler, er det placeringsspil: puljevinderne spiller
    det første spilletræ, 2'erne det næste osv. (verificeret mod puljestillinger
    på KMU og Brabrand, nov. 2026). Kun det første træ, altså den finale der står
    øverst på siden, giver medaljer. Semifinaler kobles til den finale, deres
    vindere spiller, så tabere i senere træer ikke får bronze.
    """
    out, warn = [], []
    finals = sorted((m for m in ev["matches"] if m["section_kind"] == "final"),
                    key=lambda m: m["raw_index"])
    semis = [m for m in ev["matches"] if m["section_kind"] == "semi"]
    used_semis = set()
    for n, f in enumerate(finals):
        medal_tree = n == 0
        if f["winner"] not in (1, 2):
            if medal_tree:
                warn.append(f"finale uden vinder: {f['result']!r}")
            continue
        w, l = _side(f, f["winner"]), _side(f, 3 - f["winner"])
        if medal_tree:
            out.append(("gold", w, "Finale"))
            out.append(("silver", l, "Finale"))
        finalists = {_ids(w), _ids(l)}
        for i, s in enumerate(semis):
            if s["winner"] not in (1, 2) or i in used_semis:
                continue
            if _ids(_side(s, s["winner"])) in finalists:
                used_semis.add(i)
                if medal_tree:
                    out.append(("bronze", _side(s, 3 - s["winner"]), "Semifinale"))
    if len(used_semis) != len(semis):
        warn.append(f"{len(semis) - len(used_semis)} semifinale(r) kunne ikke kobles til en finale")
    return out, warn


def _pool_medals(ev: dict) -> tuple[list[tuple[str, list[dict], str]], list[str]]:
    pools = ev.get("pools") or {}
    groups = {m["group"] for m in ev["matches"] if m["section_kind"] == "pool"}
    if len(groups) != 1:
        return [], []
    g = str(next(iter(groups)))
    standings = pools.get(g)
    if not standings:
        return [], [f"mangler puljestilling for pulje {g}"]
    n = len(standings)
    out = []
    warn = []
    # Kampe uden vinder, hvor ingen har meldt afbud, betyder at puljen ikke er færdig.
    if any(m["winner"] not in (1, 2) and not any(p.get("status") for p in m["side1"] + m["side2"])
           for m in ev["matches"]):
        warn.append("puljen er ikke færdigspillet; medaljer efter den aktuelle stilling")
    for row in standings:
        rank = row["rank"]
        if rank == 1:
            out.append(("gold", row["players"], "Pulje nr. 1"))
        elif rank == 2:
            out.append(("silver", row["players"], "Pulje nr. 2"))
        elif rank == 3 and n >= 3:
            out.append(("bronze", row["players"], "Pulje nr. 3"))
    return out, warn


def event_medals(ev: dict) -> tuple[str, list[tuple[str, list[dict], str]], list[str]]:
    """Returnerer (format, medaljer, advarsler).

    format: knockout | final_only | single_pool | multi_pool | empty
    """
    kinds = {m["section_kind"] for m in ev["matches"]}
    if not ev["matches"]:
        return "empty", [], []
    if "final" in kinds:
        medals, warn = _final_medals(ev)
        fmt = "knockout" if "semi" in kinds else "final_only"
        return fmt, medals, warn
    groups = {m["group"] for m in ev["matches"] if m["section_kind"] == "pool"}
    if kinds <= {"pool"} and len(groups) == 1:
        medals, warn = _pool_medals(ev)
        return "single_pool", medals, warn
    if kinds <= {"pool"}:
        return "multi_pool", [], []
    return "other", [], [f"ukendt format: {sorted(kinds)}"]


def compute_medals(dataset: dict) -> dict:
    """Beregner medaljer for hele datasættet.

    Returnerer {'medals': [...], 'skipped': [...], 'warnings': [...], 'prelim': [...]}
    hvor hver medalje er én spiller (en double giver to rækker).
    """
    prelim = find_preliminary_events(dataset)
    medals, skipped, warnings = [], [], []
    prelim_list = []
    for t in dataset["tournaments"]:
        for c in t["classes"]:
            for ev in c["events"]:
                ctx = {
                    "tournament_id": t["tournament_id"], "tournament": t["title"],
                    "class_id": c["class_id"], "class": c["name"], "age": c.get("age"),
                    "level": c.get("level"), "event_id": ev["event_id"],
                    "discipline": ev["discipline"],
                }
                fmt, ev_medals, warn = event_medals(ev)
                if (c["class_id"], ev["event_id"]) in prelim:
                    prelim_list.append({**ctx, "format": fmt, "medals_removed":
                                        sum(len(s) for _, s, _ in ev_medals)})
                    continue
                for w in warn:
                    warnings.append({**ctx, "warning": w})
                if fmt == "multi_pool":
                    skipped.append({**ctx, "reason": "flere puljer uden finale"})
                for medal, side, how in ev_medals:
                    for p in side:
                        medals.append({**ctx, "medal": medal, "how": how,
                                       "player_id": p["id"], "player": p["name"],
                                       "club": p["club"], "partner": [q["name"] for q in side if q is not p],
                                       "ruleset": RULESET})
    return {"medals": medals, "skipped": skipped, "warnings": warnings, "prelim": prelim_list}


def club_table(medals: list[dict]) -> list[dict]:
    agg: dict[str, dict] = defaultdict(lambda: {"gold": 0, "silver": 0, "bronze": 0})
    for m in medals:
        agg[m["club"]][m["medal"]] += 1
    rows = [{"club": k, **v, "total": sum(v.values())} for k, v in agg.items()]
    rows.sort(key=lambda r: (-r["gold"], -r["silver"], -r["bronze"], r["club"]))
    return rows
