"""Statisk HTML til GitHub Pages."""
from __future__ import annotations

import html
from datetime import date
from pathlib import Path

from .report import display_name

MONTHS = ["januar", "februar", "marts", "april", "maj", "juni", "juli", "august",
          "september", "oktober", "november", "december"]
MEDAL_LABEL = {"gold": "Guld", "silver": "Sølv", "bronze": "Bronze"}

CSS = """
:root{--bg:#fafaf7;--fg:#1d1d1b;--muted:#6b6b66;--line:#e4e3dd;--card:#fff;
--gold:#b8860b;--gold-bg:#fbf3dc;--silver:#6e7681;--silver-bg:#eef0f2;--bronze:#a0522d;--bronze-bg:#f8e9df;--accent:#0b5cad}
@media (prefers-color-scheme:dark){:root{--bg:#141413;--fg:#ecebe6;--muted:#a3a29c;--line:#2e2e2b;--card:#1d1d1b;
--gold:#e7b93e;--gold-bg:#3a3018;--silver:#b8bec6;--silver-bg:#2a2d31;--bronze:#d98c5f;--bronze-bg:#3a271c;--accent:#6fb1f2}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:860px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:1.6rem;margin:0 0 4px}h2{font-size:1.15rem;margin:32px 0 8px}
.sub{color:var(--muted);margin:0 0 20px}
.tally{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:16px 0 8px}
.tally div{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.tally b{display:block;font-size:1.8rem;line-height:1.1}
.tally .gold b{color:var(--gold)}.tally .silver b{color:var(--silver)}.tally .bronze b{color:var(--bronze)}
.tally span{color:var(--muted);font-size:.85rem}
.note{color:var(--muted);font-size:.85rem}
.list{background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
.row{display:grid;grid-template-columns:84px 1fr;gap:4px 12px;padding:10px 14px;border-top:1px solid var(--line)}
.row:first-child{border-top:0}
.badge{align-self:start;font-size:.8rem;font-weight:600;border-radius:999px;padding:2px 10px;text-align:center}
.b-gold{color:var(--gold);background:var(--gold-bg)}.b-silver{color:var(--silver);background:var(--silver-bg)}
.b-bronze{color:var(--bronze);background:var(--bronze-bg)}.b-none{color:var(--muted);background:transparent;border:1px solid var(--line)}
.who{font-weight:600}.what{color:var(--muted);font-size:.9rem}
footer{margin-top:40px;color:var(--muted);font-size:.85rem}
a{color:var(--accent)}
@media (max-width:480px){.row{grid-template-columns:1fr}.badge{justify-self:start}}
"""


def fmt_weekend(saturday: str) -> str:
    d = date.fromisoformat(saturday)
    sun = date.fromordinal(d.toordinal() + 1)
    if d.month == sun.month:
        return f"{d.day}.–{sun.day}. {MONTHS[d.month - 1]} {d.year}"
    return f"{d.day}. {MONTHS[d.month - 1]}–{sun.day}. {MONTHS[sun.month - 1]} {sun.year}"


def _e(s) -> str:
    return html.escape(str(s or ""))


def _row(e: dict, name_mode: str) -> str:
    names = [display_name(p["name"], name_mode) for p in e["club_players"]]
    names = [n for n in names if n]
    who = " og ".join(names) if names else ("Par" if len(e["club_players"]) > 1 else "Spiller")
    if e["partners"]:
        partner = ", ".join(
            filter(None, (display_name(p["name"], name_mode) or "makker" for p in e["partners"])))
        club = e["partners"][0]["club"]
        who += f' <span class="what">med {_e(partner)} ({_e(club)})</span>' if name_mode != "none" \
            else f' <span class="what">med makker fra {_e(club)}</span>'
    medal = e["medal"]
    badge = (f'<span class="badge b-{medal}">{MEDAL_LABEL[medal]}</span>' if medal
             else '<span class="badge b-none">–</span>')
    detail = f'{_e(e["class"])} {_e(e["discipline"])} · {_e(e["tournament"])}'
    placement = "" if medal else f' · {_e(e["placement"])}'
    if medal and e["placement"] != MEDAL_LABEL[medal]:
        placement = f' · {_e(e["placement"].split(", ", 1)[-1])}'
    return (f'<div class="row">{badge}<div><div class="who">{who if name_mode != "none" else _e(detail)}'
            f'</div><div class="what">{detail if name_mode != "none" else ""}{placement}</div></div></div>')


def render_week(report: dict, name_mode: str, archive: list[str], generated: str,
                is_index: bool) -> str:
    wk = fmt_weekend(report["weekend"])
    medals = [e for e in report["entries"] if e["medal"]]
    others = [e for e in report["entries"] if not e["medal"]]
    c = report["medals_per_player"]
    tally = "".join(
        f'<div class="{k}"><b>{c[k]}</b><span>{MEDAL_LABEL[k].lower()}</span></div>'
        for k in ("gold", "silver", "bronze"))
    medal_html = "".join(_row(e, name_mode) for e in medals) or \
        '<div class="row"><span></span><div class="what">Ingen medaljer denne weekend.</div></div>'
    other_html = "".join(_row(e, name_mode) for e in others)
    if is_index:
        arch = "".join(f'<li><a href="uger/{_e(w)}.html">{_e(fmt_weekend(w))}</a></li>'
                       for w in archive if w != report["weekend"])
        nav = f'<h2>Tidligere weekender</h2><ul>{arch}</ul>' if arch else ""
    else:
        nav = '<p><a href="../index.html">Til nyeste weekend og arkiv</a></p>'
    club = _e(report["club"])
    return f"""<!doctype html>
<html lang="da"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<title>{club} ungdomsresultater</title><style>{CSS}</style></head>
<body><main>
<h1>{club}: ugens resultater</h1>
<p class="sub">Ungdomsstævner weekenden {wk}</p>
<div class="tally">{tally}</div>
<p class="note">Talt per spiller: en double med to {club}-spillere giver 2 medaljer.
Talt per medalje: {report["medals_per_medal"]["gold"]} guld, {report["medals_per_medal"]["silver"]} sølv, {report["medals_per_medal"]["bronze"]} bronze.</p>
<h2>Medaljer</h2><div class="list">{medal_html}</div>
<h2>Øvrige placeringer</h2><div class="list">{other_html or '<div class="row"><span></span><div class="what">Ingen.</div></div>'}</div>
{nav}
<footer>Data fra badmintonplayer.dk, hentet {_e(generated)}. Medaljeregler v1: finale giver guld og sølv,
tabende semifinalister bronze (også ved W.O.), én pulje uden slutspil giver top 3.
Indledende puljesteder tæller ikke. Fejl? Kontrollér på badmintonplayer.dk.</footer>
</main></body></html>
"""


def write_site(out_dir: Path, report: dict, name_mode: str, generated: str) -> list[Path]:
    weeks_dir = out_dir / "uger"
    weeks_dir.mkdir(parents=True, exist_ok=True)
    archive = sorted({p.stem for p in weeks_dir.glob("*.html")} | {report["weekend"]}, reverse=True)
    page = render_week(report, name_mode, archive, generated, is_index=False)
    week_path = weeks_dir / f"{report['weekend']}.html"
    week_path.write_text(page, encoding="utf-8")
    written = [week_path]
    # Forsiden viser altid den nyeste weekend.
    if archive[0] == report["weekend"]:
        idx = render_week(report, name_mode, archive, generated, is_index=True)
        (out_dir / "index.html").write_text(idx, encoding="utf-8")
        written.append(out_dir / "index.html")
    (out_dir / ".nojekyll").touch()
    return written
