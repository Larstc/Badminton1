"""Henter alle ungdomsrækker for én uge (mandag–søndag) og bygger et samlet datasæt."""
from __future__ import annotations

import logging
from datetime import date, timedelta

from . import parse
from .client import ApiError, Client

log = logging.getLogger(__name__)


def season_id_for(d: date) -> int:
    """Sæsonen starter i juli/august: 2026 = sæson 2026/27."""
    return d.year if d.month >= 7 else d.year - 1


def week_saturday(d: date) -> date:
    """Lørdagen i ugen (mandag–søndag), som ``d`` ligger i. Ugen navngives efter
    sin lørdag (fx docs/uger/2026-11-28.html), så gamle sider passer stadig."""
    return d - timedelta(days=d.weekday()) + timedelta(days=5)


def default_week(today: date) -> date:
    """Ugen der indeholder i går: mandag nat -> ugen der lige er slut, søndag
    -> den igangværende uge, tirsdag -> ugen der startede i går."""
    return week_saturday(today - timedelta(days=1))


def _fmt(d: date) -> str:
    return d.strftime("%d-%m-%Y")


def in_week(date_from: str | None, date_to: str | None, monday: date, sunday: date) -> bool:
    """Et stævne tæller i ugen, hvor det starter, så det kun tæller én gang.

    Ikke slutdatoen: nogle kredsmesterskaber står med fx 28.11.–2.12., selvom de
    spilles i weekenden (verificeret 28. nov. 2026).
    """
    d = date_from or date_to
    return d is None or monday.isoformat() <= d <= sunday.isoformat()


def fetch_weekend(client: Client, saturday: date, club_hint: str | None = None) -> dict:
    """Returnerer et JSON-venligt datasæt for weekenden.

    ``club_hint`` (fx "Højbjerg"): puljestillinger hentes for puljer hvor klubben
    deltager, så vi kan vise "nr. X i pulje". Puljestillinger hentes altid for
    rækker med kun én pulje og uden slutspil, fordi de giver medaljer.
    """
    monday, sunday = saturday - timedelta(days=5), saturday + timedelta(days=1)
    plan_html = client.season_plan(season_id_for(monday), _fmt(monday), _fmt(sunday))
    entries = [e for e in parse.parse_season_plan(plan_html) if parse.plan_has_youth(e)]
    log.info("%d turneringer med ungdomsrækker i sæsonplanen", len(entries))

    dataset = {"weekend": saturday.isoformat(), "date_from": monday.isoformat(),
               "date_to": sunday.isoformat(), "tournaments": [], "errors": []}
    for entry in entries:
        try:
            first = client.tournament_results(entry.first_class_id)
        except ApiError as exc:
            dataset["errors"].append(f"turnering {entry.tournament_id}: {exc}")
            continue
        info = parse.parse_class_info(first["ClassInfo"], entry.tournament_id)
        if not in_week(info.date_from, info.date_to, monday, sunday):
            log.info("Springer over %s (%s–%s)", info.title, info.date_from, info.date_to)
            continue
        t = {
            "tournament_id": info.tournament_id, "number": info.number,
            "title": info.title or entry.title, "plan_title": entry.title,
            "date_from": info.date_from, "date_to": info.date_to, "classes": [],
        }
        for class_id, class_name in info.classes:
            if not parse.YOUTH_RE.match(class_name.replace("\xa0", " ")):
                continue
            try:
                res = first if class_id == entry.first_class_id else client.tournament_results(class_id)
            except ApiError as exc:
                dataset["errors"].append(f"række {class_id}: {exc}")
                continue
            c = {"class_id": class_id, "name": class_name, **parse.parse_class_name(class_name),
                 "events": []}
            for event_id, ev_name in parse.parse_events(res["Html"]):
                try:
                    html = client.matches(class_id, event_id)
                except ApiError as exc:
                    dataset["errors"].append(f"event {class_id}/{event_id}: {exc}")
                    continue
                matches = parse.parse_matches(html)
                ev = {"event_id": event_id, "name": ev_name,
                      "discipline": parse.discipline_code(ev_name),
                      "matches": [parse.to_dict(m) for m in matches], "pools": {}}
                groups = sorted({m.group for m in matches if m.section_kind == "pool"})
                has_ko = any(m.section_kind in ("final", "semi", "knockout") for m in matches)
                for g in groups:
                    pool_matches = [m for m in matches if m.group == g]
                    needs = (len(groups) == 1 and not has_ko) or (
                        club_hint and any(club_hint.lower() in p.club.lower()
                                          for m in pool_matches for p in m.side1 + m.side2))
                    if not needs:
                        continue
                    try:
                        st = parse.parse_pool_standings(client.pool_standings(class_id, event_id, g))
                        ev["pools"][str(g)] = [parse.to_dict(r) for r in st]
                    except ApiError as exc:
                        dataset["errors"].append(f"pulje {class_id}/{event_id}/{g}: {exc}")
                c["events"].append(ev)
            t["classes"].append(c)
        dataset["tournaments"].append(t)
        log.info("%s: %d rækker (kald i alt %d, cache %d)", t["title"], len(t["classes"]),
                 client.calls, client.cache_hits)
    dataset["calls"] = client.calls
    return dataset
