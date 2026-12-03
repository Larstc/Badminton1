"""Klubopgørelse: alle en klubs spillere i weekendens stævner med placering."""
from __future__ import annotations

import re

MEDAL_ORDER = {"gold": 0, "silver": 1, "bronze": 2}
KO_ORDER = {"final": 0, "semi": 1, "knockout": 2}

AGE_ORDER = {"U09": 9, "U11": 11, "U13": 13, "U15": 15, "U17": 17, "U17/U19": 18, "U19": 19}
LEVEL_ORDER = {"E": 0, "M": 1, "X": 2, "A": 3, "B": 4, "C": 5, "D": 6}
DISC_ORDER = {"S": 0, "HS": 0, "DS": 1, "D": 2, "HD": 2, "DD": 3, "MD": 4}


def club_matches(player: dict, club: str) -> bool:
    return player["club"].strip().casefold() == club.strip().casefold()


def _side_has(side: list[dict], club: str) -> bool:
    return any(club_matches(p, club) for p in side)


def _key(side: list[dict]) -> tuple:
    return tuple(sorted(str(p["id"] or p["name"]) for p in side))


def _singular(section: str) -> str:
    s = section.strip()
    return {"Semifinaler": "Semifinale", "Kvartfinaler": "Kvartfinale"}.get(s, s)


def club_report(dataset: dict, medal_result: dict, club: str) -> dict:
    medal_by_side: dict[tuple, dict] = {}
    for m in medal_result["medals"]:
        k = (m["class_id"], m["event_id"], m["player_id"] or m["player"])
        medal_by_side[k] = m
    prelim = {(p["class_id"], p["event_id"]) for p in medal_result["prelim"]}

    entries = []
    for t in dataset["tournaments"]:
        for c in t["classes"]:
            for ev in c["events"]:
                # Find hver klub-side (spiller eller par) der optræder i eventet.
                sides: dict[tuple, list[dict]] = {}
                for m in ev["matches"]:
                    for side in (m["side1"], m["side2"]):
                        if _side_has(side, club):
                            sides.setdefault(_key(side), side)
                for key, side in sides.items():
                    entries.append(_entry(t, c, ev, side, key, medal_by_side,
                                          (c["class_id"], ev["event_id"]) in prelim, club))
    entries.sort(key=_sort_key)
    medal_count = {"gold": 0, "silver": 0, "bronze": 0}
    for e in entries:
        if e["medal"]:
            medal_count[e["medal"]] += len(e["club_players"])
    return {"club": club, "weekend": dataset["weekend"], "entries": entries,
            "medals_per_player": medal_count,
            "medals_per_medal": {k: sum(1 for e in entries if e["medal"] == k) for k in medal_count}}


def _entry(t, c, ev, side, key, medal_by_side, is_prelim, club) -> dict:
    medal = None
    for p in side:
        m = medal_by_side.get((c["class_id"], ev["event_id"], p["id"] or p["name"]))
        if m:
            medal = m["medal"]
            break

    # Bedste udslagsrunde og evt. puljeplacering
    ko_lost, ko_won_final = None, False
    pool_info = None
    wins = losses = 0
    for m in ev["matches"]:
        mine = 1 if _key(m["side1"]) == key else 2 if _key(m["side2"]) == key else None
        if mine is None:
            continue
        if m["winner"] == mine:
            wins += 1
        elif m["winner"] == 3 - mine:
            losses += 1
        if m["section_kind"] in KO_ORDER:
            if m["winner"] == 3 - mine:
                if ko_lost is None or KO_ORDER[m["section_kind"]] < KO_ORDER[ko_lost[0]]:
                    ko_lost = (m["section_kind"], _singular(m["section"]), m["walkover"])
            elif m["winner"] == mine and m["section_kind"] == "final":
                ko_won_final = True
        if m["section_kind"] == "pool" and pool_info is None:
            pool_info = {"group": m["group"]}

    if pool_info is not None:
        standings = (ev.get("pools") or {}).get(str(pool_info["group"]))
        if standings:
            pool_info["size"] = len(standings)
            for row in standings:
                if _key(row["players"]) == key:
                    pool_info["rank"] = row["rank"]

    tree = _tree_index(ev, key)
    parts = []
    if medal:
        parts.append({"gold": "Guld", "silver": "Sølv", "bronze": "Bronze"}[medal])
    prefix = f"Placeringsspil (spilletræ {tree + 1}): " if tree else ""
    if ko_lost and not medal:
        parts.append(prefix + f"tabt i {ko_lost[1].lower()}" + (" (W.O.)" if ko_lost[2] else ""))
    elif ko_won_final and not medal:
        parts.append(prefix + "vandt finalen")
    if parts and parts[0][0].islower():
        parts[0] = parts[0][0].upper() + parts[0][1:]
    if pool_info:
        if "rank" in pool_info:
            ptxt = f"nr. {pool_info['rank']} af {pool_info['size']} i pulje {pool_info['group']}"
        else:
            ptxt = f"pulje {pool_info['group']}"
        if is_prelim:
            ptxt = "indledende " + ptxt
        if not parts:
            parts.append(ptxt[0].upper() + ptxt[1:])
        elif not ko_lost and not medal:
            parts.append(ptxt)
    if not parts:
        parts.append("Deltog")

    return {
        "tournament": t.get("plan_title") or t["title"], "tournament_id": t["tournament_id"],
        "class": c["name"], "age": c.get("age"), "level": c.get("level"),
        "discipline": ev["discipline"], "class_id": c["class_id"], "event_id": ev["event_id"],
        "club_players": [p for p in side if club_matches(p, club)],
        "partners": [p for p in side if not club_matches(p, club)],
        "medal": medal, "placement": ", ".join(parts), "wins": wins, "losses": losses,
        "prelim": is_prelim,
        "_rank": (MEDAL_ORDER.get(medal, 9),
                  (KO_ORDER.get(ko_lost[0], 5) if ko_lost else (4 if pool_info else 6)) + 10 * tree,
                  pool_info.get("rank", 99) if pool_info else 99),
    }


def _tree_index(ev: dict, key: tuple) -> int:
    """Hvilket spilletræ (0 = medaljetræet) siden spiller i, når der er flere finaler.

    Finalerne står i rækkefølge: puljevindere først, så 2'erne osv. En side hører
    til træ k, hvis den spiller finale k eller taber en semifinale til en af
    finale k's spillere. Ukendt eller kun én finale giver 0.
    """
    finals = sorted((m for m in ev["matches"] if m["section_kind"] == "final"),
                    key=lambda m: m["raw_index"])
    if len(finals) < 2:
        return 0
    trees = [{_key(f["side1"]), _key(f["side2"])} for f in finals]
    for k, members in enumerate(trees):
        if key in members:
            return k
    for m in ev["matches"]:
        if m["section_kind"] != "semi" or m["winner"] not in (1, 2):
            continue
        sides = {_key(m["side1"]), _key(m["side2"])}
        if key in sides:
            winner = _key(m["side1"] if m["winner"] == 1 else m["side2"])
            for k, members in enumerate(trees):
                if winner in members:
                    return k
    return 0


def _sort_key(e: dict):
    age = AGE_ORDER.get(e["age"] or "", 99)
    lvl = LEVEL_ORDER.get(re.sub(r"[^A-Z]", "", e["level"] or "")[:1], 9)
    return (e["_rank"], -age, lvl, DISC_ORDER.get(e["discipline"], 9), e["tournament"])


# ------------------------------------------------------------- navnevisning
def display_name(name: str, mode: str) -> str:
    """mode: full | short (fornavn + efternavnsinitial) | none."""
    if mode == "full":
        return name
    if mode == "none":
        return ""
    parts = name.split()
    if len(parts) <= 1:
        return name
    return f"{parts[0]} {parts[-1][0]}."
