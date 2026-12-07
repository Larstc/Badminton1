"""Statisk HTML til GitHub Pages."""
from __future__ import annotations

import html
import re
from datetime import date, timedelta
from pathlib import Path

import re as _re

from .report import AGE_ORDER, DISC_ORDER, LEVEL_ORDER, MEDAL_ORDER, display_name

MONTHS = ["januar", "februar", "marts", "april", "maj", "juni", "juli", "august",
          "september", "oktober", "november", "december"]
MEDAL_LABEL = {"gold": "Guld", "silver": "Sølv", "bronze": "Bronze"}

CSS = """
:root{--bg:#fafaf7;--fg:#1d1d1b;--muted:#6b6b66;--line:#e4e3dd;--card:#fff;
--gold:#b8860b;--gold-bg:#fbf3dc;--silver:#6e7681;--silver-bg:#eef0f2;--bronze:#a0522d;--bronze-bg:#f8e9df;--accent:#0b5cad}
@media (prefers-color-scheme:dark){:root{--bg:#141413;--fg:#ecebe6;--muted:#a3a29c;--line:#2e2e2b;--card:#1d1d1b;
--gold:#e7b93e;--gold-bg:#3a3018;--silver:#b8bec6;--silver-bg:#2a2d31;--bronze:#d98c5f;--bronze-bg:#3a271c;--accent:#6fb1f2}}
*{box-sizing:border-box}[hidden]{display:none!important}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:860px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:1.6rem;margin:0 0 4px}
.top{display:flex;justify-content:space-between;align-items:baseline;gap:4px 16px;flex-wrap:wrap}
.stamp{color:var(--muted);font-size:.8rem;white-space:nowrap}h2{font-size:1.15rem;margin:32px 0 8px}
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
.week{display:flex;flex-direction:column;gap:2px;font-size:.8rem;color:var(--muted);margin-top:16px;max-width:420px}
.week select{font:inherit;font-size:1rem;font-weight:600;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 10px}
.filters{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin:20px 0 4px}
.filters label{display:flex;flex-direction:column;gap:2px;font-size:.8rem;color:var(--muted)}
.filters select{font:inherit;font-size:.95rem;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:8px;padding:6px 8px;min-width:0}
.fstatus{display:flex;justify-content:space-between;align-items:center;gap:8px;min-height:28px;font-size:.85rem;color:var(--muted)}
.fstatus button{font:inherit;font-size:.85rem;color:var(--accent);background:none;border:0;padding:4px 0;cursor:pointer}
.empty{padding:10px 14px;color:var(--muted);font-size:.9rem}
@media (max-width:560px){.filters{grid-template-columns:repeat(2,minmax(0,1fr))}}
#posttext{width:100%;font:inherit;font-size:.95rem;line-height:1.5;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px;resize:vertical}
footer{margin-top:40px;color:var(--muted);font-size:.85rem}
a{color:var(--accent)}
@media (max-width:480px){.row{grid-template-columns:1fr}.badge{justify-self:start}}
"""


POST_SECTION = """<h2>Tekst til opslag</h2>
<p class="note">Kun fornavne. Teksten følger filtrene ovenfor og kan rettes, før du kopierer den.</p>
<textarea id="posttext" rows="12" spellcheck="false"></textarea>
<div class="fstatus"><span id="copystatus"></span><button type="button" id="copypost">Kopiér tekst</button></div>"""

# Filtre på siden. Uden JavaScript vises alt; med JavaScript kan man filtrere,
# og tallene øverst regnes om. Valgene gemmes i adressen, så et filtreret link kan deles.
JS = r"""
(function(){
var ORDER={age:["U09","U11","U13","U15","U17","U17/U19","U19"],
 level:["E","M","X","A","A*","B","C","D"],disc:["S","HS","DS","D","HD","DD","MD"]};
var PARAM={t:"turnering",age:"aargang",level:"raekke",disc:"disciplin"};
var rows=[].slice.call(document.querySelectorAll(".row[data-t]"));
var sels=[].slice.call(document.querySelectorAll("#filters select"));
if(!rows.length)return;
function sortVals(key,vals){var o=ORDER[key]||[];return vals.sort(function(a,b){
 var ia=o.indexOf(a),ib=o.indexOf(b);if(ia<0)ia=99;if(ib<0)ib=99;
 return ia-ib||a.localeCompare(b,"da");});}
var q=new URLSearchParams(location.search);
sels.forEach(function(sel){var key=sel.dataset.key,seen={};
 rows.forEach(function(r){var v=r.dataset[key];if(v)seen[v]=1;});
 sel.add(new Option("Alle",""));
 sortVals(key,Object.keys(seen)).forEach(function(v){sel.add(new Option(v,v));});
 var want=q.get(PARAM[key]);if(want&&seen[want])sel.value=want;
 sel.addEventListener("change",apply);});
document.getElementById("freset").addEventListener("click",function(){
 sels.forEach(function(s){s.value="";});apply();});
function apply(){
 var f={},active=0;sels.forEach(function(s){if(s.value){f[s.dataset.key]=s.value;active++;}});
 var shown=0,per={gold:0,silver:0,bronze:0},pm={gold:0,silver:0,bronze:0};
 rows.forEach(function(r){var ok=true;
  for(var k in f){if(r.dataset[k]!==f[k]){ok=false;break;}}
  r.hidden=!ok;if(!ok)return;shown++;
  var m=r.dataset.medal;if(m){per[m]+=+r.dataset.n;pm[m]++;}});
 for(var m in per){
  document.querySelector('[data-tally="'+m+'"]').textContent=per[m];
  document.querySelector('[data-per-medal="'+m+'"]').textContent=pm[m];}
 [].slice.call(document.querySelectorAll(".list")).forEach(function(l){
  var any=[].some.call(l.querySelectorAll(".row[data-t]"),function(r){return !r.hidden;});
  l.querySelector(".empty").hidden=any;});
 document.getElementById("fcount").textContent=active?("Viser "+shown+" af "+rows.length+" deltagelser"):"";
 document.getElementById("freset").hidden=!active;
 buildPost();
 var p=new URLSearchParams();for(var k in f)p.set(PARAM[k],f[k]);
 var qs=p.toString();history.replaceState(null,"",qs?"?"+qs:location.pathname);}
function buildPost(){
 var ta=document.getElementById("posttext");if(!ta)return;
 var vis=rows.filter(function(r){return !r.hidden&&r.dataset.line;});
 var byT={},order=[];
 vis.forEach(function(r){var t=r.dataset.t;if(!byT[t]){byT[t]=[];order.push(t);}byT[t].push(r);});
 var out=[];
 order.forEach(function(t){
  if(order.length>1)out.push(t+":");
  var last=null;
  byT[t].sort(function(a,b){return a.dataset.sort.localeCompare(b.dataset.sort);}).forEach(function(r){
   if(last!==null&&r.dataset.class!==last)out.push("");
   last=r.dataset.class;out.push(r.dataset.line);});
  out.push("");});
 ta.value=out.length?out.join("\n").trim():"Ingen medaljer med de valgte filtre.";}
var cp=document.getElementById("copypost");
if(cp)cp.addEventListener("click",function(){
 var ta=document.getElementById("posttext"),st=document.getElementById("copystatus");
 function done(){st.textContent="Kopieret";setTimeout(function(){st.textContent="";},2000);}
 if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(ta.value).then(done,function(){ta.select();document.execCommand("copy");done();});}
 else{ta.select();document.execCommand("copy");done();}});
document.getElementById("filters").hidden=false;
document.getElementById("fstatus").hidden=false;
apply();
})();
"""


def fmt_week(saturday: str) -> str:
    """Ugens datoer mandag–søndag, fx "23.–29. november 2026"."""
    sat = date.fromisoformat(saturday)
    mon, sun = sat - timedelta(days=5), sat + timedelta(days=1)
    if mon.month == sun.month:
        return f"{mon.day}.–{sun.day}. {MONTHS[mon.month - 1]} {sun.year}"
    if mon.year == sun.year:
        return f"{mon.day}. {MONTHS[mon.month - 1]}–{sun.day}. {MONTHS[sun.month - 1]} {sun.year}"
    return f"{mon.day}. {MONTHS[mon.month - 1]} {mon.year}–{sun.day}. {MONTHS[sun.month - 1]} {sun.year}"


def week_title(saturday: str) -> str:
    return f"Uge {date.fromisoformat(saturday).isocalendar()[1]} · {fmt_week(saturday)}"


WEEKS_START, WEEKS_END = "<!--uger-->", "<!--/uger-->"


def week_options(archive: list[str], current: str, prefix: str) -> str:
    """<option>-liste over alle weekender, nyeste først, mellem markører, så den
    kan skrives om i ældre sider, når en ny weekend kommer til."""
    opts = []
    for w in archive:
        sel = " selected" if w == current else ""
        opts.append(f'<option value="{_e(prefix + w)}.html"{sel}>{_e(week_title(w))}</option>')
    return WEEKS_START + "".join(opts) + WEEKS_END


def _e(s) -> str:
    return html.escape(str(s or ""))


MEDAL_EMOJI = {"gold": "🥇", "silver": "🥈", "bronze": "🥉"}


def first_name(name: str) -> str:
    return name.split()[0] if name.split() else name


def post_line(e: dict) -> str:
    """Én linje til klubopslaget, fx 'U13M MD 🥈 Ester med makker Ditlev fra Kolding BK'.
    Kun fornavne, som i klubbens egne opslag."""
    cls = e["class"].replace(" ", "")
    names = " og ".join(first_name(p["name"]) for p in e["club_players"])
    line = f'{cls} {e["discipline"]} {MEDAL_EMOJI[e["medal"]]} {names}'
    if e["partners"]:
        p = e["partners"][0]
        line += f' med makker {first_name(p["name"])} fra {p["club"]}'
    return line


def post_sort_key(e: dict) -> str:
    lvl = _re.sub(r"[^A-Z]", "", e["level"] or "")[:1]
    return "{:02d}{:02d}{:02d}{:02d}".format(
        AGE_ORDER.get(e["age"] or "", 99), LEVEL_ORDER.get(lvl, 9),
        DISC_ORDER.get(e["discipline"], 9), MEDAL_ORDER.get(e["medal"], 9))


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
    attrs = (f' data-t="{_e(e["tournament"])}" data-age="{_e(e["age"])}"'
             f' data-level="{_e(e["level"])}" data-disc="{_e(e["discipline"])}"'
             f' data-medal="{_e(medal)}" data-n="{len(e["club_players"])}"')
    if medal and name_mode != "none":
        attrs += (f' data-line="{_e(post_line(e))}" data-sort="{post_sort_key(e)}"'
                  f' data-class="{_e(e["class"])}"')
    return (f'<div class="row"{attrs}>{badge}<div><div class="who">{who if name_mode != "none" else _e(detail)}'
            f'</div><div class="what">{detail if name_mode != "none" else ""}{placement}</div></div></div>')


def render_week(report: dict, name_mode: str, archive: list[str], generated: str,
                is_index: bool) -> str:
    sat = report["weekend"]
    wk = f"i uge {date.fromisoformat(sat).isocalendar()[1]}, {fmt_week(sat)}"
    medals = [e for e in report["entries"] if e["medal"]]
    others = [e for e in report["entries"] if not e["medal"]]
    c = report["medals_per_player"]
    tally = "".join(
        f'<div class="{k}"><b data-tally="{k}">{c[k]}</b><span>{MEDAL_LABEL[k].lower()}</span></div>'
        for k in ("gold", "silver", "bronze"))
    medal_html = "".join(_row(e, name_mode) for e in medals)
    other_html = "".join(_row(e, name_mode) for e in others)
    weeks = week_options(archive, report["weekend"], "uger/" if is_index else "")
    club = _e(report["club"])
    return f"""<!doctype html>
<html lang="da"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<title>{club} ungdomsresultater</title><style>{CSS}</style></head>
<body><main>
<div class="top"><h1>{club}: ugens resultater</h1><time class="stamp">Opdateret {_e(generated)}</time></div>
<p class="sub">Ungdomsstævner {wk}</p>
<label class="week">Uge<select id="week" onchange="location.href=this.value+location.search">{weeks}</select></label>
<div class="filters" id="filters" hidden>
<label>Turnering<select data-key="t"></select></label>
<label>Årgang<select data-key="age"></select></label>
<label>Række<select data-key="level"></select></label>
<label>Disciplin<select data-key="disc"></select></label>
</div>
<div class="fstatus" id="fstatus" hidden><span id="fcount"></span><button type="button" id="freset">Nulstil filtre</button></div>
<div class="tally">{tally}</div>
<p class="note">Talt per spiller: en double med to {club}-spillere giver 2 medaljer.
Talt per medalje: <span data-per-medal="gold">{report["medals_per_medal"]["gold"]}</span> guld,
<span data-per-medal="silver">{report["medals_per_medal"]["silver"]}</span> sølv,
<span data-per-medal="bronze">{report["medals_per_medal"]["bronze"]}</span> bronze.</p>
<h2>Medaljer</h2><div class="list">{medal_html}<div class="empty"{' hidden' if medals else ''}>Ingen medaljer{'' if medals else ' denne uge'}.</div></div>
{POST_SECTION if medals and name_mode != "none" else ""}
<h2>Øvrige placeringer</h2><div class="list">{other_html}<div class="empty"{' hidden' if others else ''}>Ingen.</div></div>
<footer>Data fra badmintonplayer.dk, hentet {_e(generated)}. Medaljeregler v2: finale giver guld og sølv,
tabende semifinalister bronze (også ved W.O.), én pulje uden slutspil giver top 3.
Har en række flere finaler, giver kun puljevindernes spilletræ medaljer.
Indledende puljesteder tæller ikke. Fejl? Kontrollér på badmintonplayer.dk.</footer>
</main><script>{JS}</script></body></html>
"""


STAMP_RE = re.compile(r'(<time class="stamp">Opdateret )[^<]*(</time>)')


def touch_stamp(out_dir: Path, generated: str) -> list[Path]:
    """Opdatér kun tidsstemplet på forsiden (bruges når ugen springes over)."""
    idx = out_dir / "index.html"
    if not idx.exists():
        return []
    text = idx.read_text(encoding="utf-8")
    new = STAMP_RE.sub(lambda m: m.group(1) + html.escape(generated) + m.group(2), text, count=1)
    if new == text:
        return []
    idx.write_text(new, encoding="utf-8")
    return [idx]


def write_site(out_dir: Path, report: dict, name_mode: str, generated: str) -> list[Path]:
    """Skriver ugens side og forsiden. En uge uden deltagelser fra klubben får
    ingen side; forsiden bliver stående på den seneste uge med resultater, og
    kun tidsstemplet opdateres."""
    if not report["entries"]:
        return touch_stamp(out_dir, generated)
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
    # Opdatér ugevælgeren i alle andre sider, så de kender den nye weekend.
    pages = [(p, "") for p in weeks_dir.glob("*.html")] + [(out_dir / "index.html", "uger/")]
    for path, prefix in pages:
        if path in written or not path.exists():
            continue
        current = path.stem if prefix == "" else _current_week(path)
        text = path.read_text(encoding="utf-8")
        new = _replace_weeks(text, week_options(archive, current, prefix))
        if new != text:
            path.write_text(new, encoding="utf-8")
            written.append(path)
    (out_dir / ".nojekyll").touch()
    return written


def _replace_weeks(text: str, options: str) -> str:
    a, b = text.find(WEEKS_START), text.find(WEEKS_END)
    if a < 0 or b < 0:
        return text
    return text[:a] + options + text[b + len(WEEKS_END):]


def _current_week(index_path: Path) -> str:
    text = index_path.read_text(encoding="utf-8")
    m = re.search(r'value="uger/(\d{4}-\d{2}-\d{2})\.html" selected', text)
    return m.group(1) if m else ""
