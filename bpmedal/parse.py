"""Parsere for HTML-svarene fra badmintonplayer.dk."""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from datetime import date

from bs4 import BeautifulSoup, Tag

PLAYER_ID_RE = re.compile(r"VisSpiller/#(\d+)")
SEED_RE = re.compile(r"^\(([\d/]+)\)\s*")
STATUS_RE = re.compile(r"\s*\((Afbud|DNS|udl\.|SUB)\)\s*$", re.I)
YOUTH_RE = re.compile(r"^U\s?(09|11|13|15|17|19)(?!\d)")
DATE_RE = re.compile(r"(\d{2})-(\d{2})-(\d{4})")


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def _text(el) -> str:
    return " ".join(el.get_text(" ", strip=True).split()) if el else ""


# ---------------------------------------------------------------- sæsonplan
@dataclass
class PlanEntry:
    tournament_id: int
    first_class_id: int
    title: str
    week: str
    dates: str
    classes: list[str]


def parse_season_plan(html: str) -> list[PlanEntry]:
    out = []
    for row in _soup(html).select("tr.row"):
        m = re.search(r"\((\d+),\s*(\d+)\)", row.get("onclick", ""))
        if not m:
            continue
        out.append(PlanEntry(
            tournament_id=int(m.group(1)), first_class_id=int(m.group(2)),
            title=_text(row.select_one("td.title")),
            week=_text(row.select_one("td.week")),
            dates=_text(row.select_one("td.date")),
            classes=[_text(c).replace("\xa0", " ") for c in row.select("td.classnames")],
        ))
    return out


def plan_has_youth(entry: PlanEntry) -> bool:
    return any(YOUTH_RE.match(c) for c in entry.classes)


# ----------------------------------------------------------- turneringsinfo
@dataclass
class TournamentInfo:
    tournament_id: int
    number: str
    title: str
    date_from: str | None
    date_to: str | None
    classes: list[tuple[int, str]]  # (klasse-ID, navn)


def parse_class_info(class_info_html: str, tournament_id: int) -> TournamentInfo:
    s = _soup(class_info_html)
    h2 = s.select_one("div.selectedtournamentspan h2")
    title = _text(h2)
    title = re.sub(r"^\d{2}-\d{2}-\d{4}\s+", "", title)
    number = ""
    date_from = date_to = None
    for tr in s.select("div.selectedtournamentspan > table > tr"):
        label = _text(tr.select_one("td.label")).rstrip(":").strip()
        tds = tr.find_all("td", recursive=False)
        val = _text(tds[1]) if len(tds) > 1 else ""
        if label.startswith("Turneringsnummer"):
            number = val
        elif label.startswith("Dato"):
            ds = DATE_RE.findall(val)
            if ds:
                date_from = date(int(ds[0][2]), int(ds[0][1]), int(ds[0][0])).isoformat()
                date_to = date(int(ds[-1][2]), int(ds[-1][1]), int(ds[-1][0])).isoformat()
    classes = []
    for opt in s.select("select option"):
        try:
            classes.append((int(opt["value"]), _text(opt)))
        except (KeyError, ValueError):
            continue
    return TournamentInfo(tournament_id, number, title, date_from, date_to, classes)


def parse_events(results_html: str) -> list[tuple[int, str]]:
    """(event-ID, disciplinnavn) fra SearchTournamentResults' Html."""
    out = []
    s = _soup(results_html)
    for h2 in s.select("div.tournamentrankings h2"):
        a = h2.find_next_sibling("a")
        if not a:
            continue
        m = re.search(r"SelectEvent\('\d+','(\d+)'", a.get("onclick", ""))
        if m:
            out.append((int(m.group(1)), _text(h2)))
    return out


DISCIPLINES = {
    "herresingle": "HS", "damesingle": "DS", "herredouble": "HD",
    "damedouble": "DD", "mixdouble": "MD",
    # Åbne rækker for de yngste (begge køn sammen)
    "single (m/k)": "S", "double (m/k)": "D",
}


def discipline_code(name: str) -> str:
    return DISCIPLINES.get(name.strip().lower(), name.strip())


def parse_class_name(name: str) -> dict:
    """'U15 E' -> {'age': 'U15', 'level': 'E'}; 'U17/U19 B' -> age 'U17/U19'."""
    n = name.replace("\xa0", " ").strip()
    m = re.match(r"^(U\d{2}(?:/U\d{2})?)\s*([A-Z]+)?(.*)$", n)
    if not m:
        return {"age": None, "level": None}
    return {"age": m.group(1), "level": (m.group(2) or "") + m.group(3).strip()}


# ------------------------------------------------------------------ kampe
@dataclass
class Player:
    id: int | None
    name: str
    club: str
    seed: str | None = None
    status: str | None = None   # fx "Afbud", "DNS", "udl.", "SUB"


@dataclass
class Match:
    section: str           # fx "Finale", "Semifinaler", "Pulje 1"
    section_kind: str      # final | semi | knockout | pool | other
    group: int | None      # puljenummer, hvis pulje
    match_no: str
    side1: list[Player]
    side2: list[Player]
    winner: int | None     # 1, 2 eller None (ikke spillet)
    result: str
    walkover: bool
    raw_index: int = 0     # rækkefølge i HTML


def classify_section(section: str) -> tuple[str, int | None]:
    s = section.lower()
    m = re.match(r"pulje\s*(\d+)", s)
    if m:
        return "pool", int(m.group(1))
    if s.startswith("finale"):
        return "final", None
    if s.startswith("semifinale"):
        return "semi", None
    if re.match(r"1\s*/\s*\d+", s) or any(s.startswith(k) for k in ("kvartfinale", "runde",
                                     "ottendedels", "indledende", "kval")):
        return "knockout", None
    return "other", None


def _parse_side(td: Tag) -> list[Player]:
    players = []
    for a in td.find_all("a"):
        m = PLAYER_ID_RE.search(a.get("href", ""))
        name = _text(a)
        seed = None
        sm = SEED_RE.match(name)
        if sm:
            seed = sm.group(1)
            name = name[sm.end():]
        status = None
        stm = STATUS_RE.search(name)
        if stm:
            status = stm.group(1)
            name = name[:stm.start()]
        # Klubben er teksten efter linket frem til <br>. Den kan indeholde komma.
        club_parts = []
        for sib in a.next_siblings:
            if isinstance(sib, Tag) and sib.name in ("br", "a"):
                break
            club_parts.append(sib.get_text() if isinstance(sib, Tag) else str(sib))
        club = "".join(club_parts).strip()
        if club.startswith(","):
            club = club[1:].strip()
        players.append(Player(int(m.group(1)) if m else None, name.strip(), club, seed, status))
    if not players:
        txt = _text(td)
        if txt:
            players.append(Player(None, txt, ""))
    return players


WO_RE = re.compile(r"w\.?\s*o|walk\s*over|afbud|opgivet|retired|ret\.|diskval", re.I)


def parse_matches(html: str) -> list[Match]:
    s = _soup(html)
    out: list[Match] = []
    for table in s.select("table.matchlist"):
        section = ""
        for tr in table.find_all("tr", recursive=False):
            classes = tr.get("class") or []
            if "headrow" in classes:
                td = tr.find("td")
                section = _text(td).split(" - Se ")[0].strip()
                continue
            players_td = tr.select("td.player")
            if len(players_td) != 2:
                continue
            kind, group = classify_section(section)
            tds = tr.find_all("td", recursive=False)
            match_no = _text(tds[0]) if tds and "matchtime" in (tds[0].get("class") or []) else ""
            result = _text(tr.select_one("td.result"))
            winner = None
            if "winner" in (players_td[0].get("class") or []):
                winner = 1
            elif "winner" in (players_td[1].get("class") or []):
                winner = 2
            out.append(Match(
                section=section, section_kind=kind, group=group, match_no=match_no,
                side1=_parse_side(players_td[0]), side2=_parse_side(players_td[1]),
                winner=winner, result=result, walkover=bool(WO_RE.search(result)),
                raw_index=len(out),
            ))
    return out


# ---------------------------------------------------------- puljestilling
@dataclass
class StandingRow:
    rank: int
    players: list[Player]
    points: str
    played: str
    won_lost: str
    sets: str
    balls: str


def parse_pool_standings(html: str) -> list[StandingRow]:
    s = _soup(html)
    table = s.select_one("table.matchlistpulje")
    out = []
    if not table:
        return out
    for tr in table.find_all("tr", recursive=False):
        if "headrow" in (tr.get("class") or []):
            continue
        tds = tr.find_all("td", recursive=False)
        if len(tds) < 7:
            continue
        try:
            rank = int(_text(tds[0]))
        except ValueError:
            continue
        out.append(StandingRow(rank, _parse_side(tds[1]), *(_text(t) for t in tds[2:7])))
    return out


def to_dict(obj):
    return asdict(obj)
