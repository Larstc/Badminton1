"""Enhedstests på syntetisk HTML (opdigtede navne, samme struktur som badmintonplayer.dk)."""
from datetime import date

from bpmedal import parse
from bpmedal.fetch import default_week, in_week, season_id_for, week_saturday
from bpmedal.medals import club_table, compute_medals, event_medals, find_preliminary_events
from bpmedal.report import club_report, display_name


def _p(pid, name, club, winner=False):
    cls = "player winner" if winner else "player"
    return (f"<td class='{cls}'><a href='http://www.badmintonplayer.dk/DBF/Spiller/VisSpiller/#{pid}' "
            f"title='Vis spiller'>{name}</a>, {club}<br /></td>")


def _dbl(a, b, winner=False):
    cls = "player winner" if winner else "player"
    inner = "".join(
        f"<a href='http://www.badmintonplayer.dk/DBF/Spiller/VisSpiller/#{pid}'>{n}</a>, {c}<br />"
        for pid, n, c in (a, b))
    return f"<td class='{cls}'>{inner}</td>"


def _row(no, s1, s2, result):
    return (f"<tr><td class='matchtime'>{no}</td>{s1}<td class='sep'>-</td>{s2}"
            f"<td class='result'>{result}</td><td class='matchtime'></td></tr>")


def _head(t):
    return f"<tr class='headrow'><td colspan='6'>{t} - <a href='#'>Se spilletræ</a></td></tr>"


KO_HTML = ("<div><table class='matchlist'>"
           + _head("Finale")
           + _row(1, _p(1, "(1) Anna Test", "Højbjerg", True), _p(2, "Bo Prøve", "HOG Badminton, Hinnerup"), "21/10,21/12")
           + _head("Semifinaler")
           + _row(2, _p(1, "(1) Anna Test", "Højbjerg", True), _p(3, "Cille Eks (Afbud)", "Viby J"), "W.O.")
           + _row(3, _p(2, "Bo Prøve", "HOG Badminton, Hinnerup", True), _p(4, "Dan Demo", "Højbjerg"), "21/19,21/18")
           + _head("1 / 8")
           + _row(4, _p(4, "Dan Demo", "Højbjerg", True), _p(5, "Eva Fiktiv", "Gug"), "21/5,21/5")
           + "</table></div>")


def test_parse_matches_basics():
    ms = parse.parse_matches(KO_HTML)
    assert [m.section_kind for m in ms] == ["final", "semi", "semi", "knockout"]
    f = ms[0]
    assert f.side1[0].seed == "1" and f.side1[0].name == "Anna Test"
    assert f.side2[0].club == "HOG Badminton, Hinnerup"
    assert f.winner == 1
    wo = ms[1]
    assert wo.walkover and wo.side2[0].status == "Afbud" and wo.side2[0].name == "Cille Eks"


def test_parse_doubles():
    html = ("<table class='matchlist'>" + _head("Finale")
            + _row(1, _dbl((1, "A A", "Højbjerg"), (2, "B B", "Gug"), True),
                   _dbl((3, "C C", "Viby J"), (4, "D D", "HOG Badminton, Hinnerup")), "21/1,21/1")
            + "</table>")
    m = parse.parse_matches(html)[0]
    assert [p.id for p in m.side1] == [1, 2]
    assert [p.club for p in m.side2] == ["Viby J", "HOG Badminton, Hinnerup"]


def _ev(html, pools=None):
    return {"event_id": 1, "name": "Herresingle", "discipline": "HS",
            "matches": [parse.to_dict(m) for m in parse.parse_matches(html)], "pools": pools or {}}


def test_knockout_medals_wo_semi_gets_bronze():
    fmt, medals, warn = event_medals(_ev(KO_HTML))
    assert fmt == "knockout" and not warn
    got = {(m, side[0]["name"]) for m, side, _ in medals}
    assert got == {("gold", "Anna Test"), ("silver", "Bo Prøve"),
                   ("bronze", "Cille Eks"), ("bronze", "Dan Demo")}


def test_final_without_semis_no_bronze():
    html = ("<table class='matchlist'>" + _head("Finale")
            + _row(1, _p(1, "A", "X", True), _p(2, "B", "Y"), "21/1,21/1")
            + _head("Pulje 1") + _row("", _p(1, "A", "X", True), _p(3, "C", "Z"), "21/1,21/1")
            + "</table>")
    fmt, medals, _ = event_medals(_ev(html))
    assert fmt == "final_only"
    assert sorted(m for m, _, _ in medals) == ["gold", "silver"]


def test_several_finals_only_first_tree_gives_medals():
    """Flere finaler = placeringsspil (puljevindere i første træ, 2'ere i næste ...)."""
    html = ("<table class='matchlist'>" + _head("Finale")
            + _row(1, _p(1, "A", "X", True), _p(2, "B", "Y"), "21/1,21/1")
            + _row(2, _p(5, "E", "X", True), _p(6, "F", "Y"), "21/1,21/1")
            + _head("Semifinaler")
            + _row(3, _p(1, "A", "X", True), _p(3, "C", "Z"), "21/1,21/1")
            + _row(4, _p(2, "B", "Y", True), _p(4, "D", "Z"), "21/1,21/1")
            + _row(5, _p(5, "E", "X", True), _p(7, "G", "Z"), "21/1,21/1")
            + _row(6, _p(6, "F", "Y", True), _p(8, "H", "Z"), "21/1,21/1")
            + "</table>")
    _, medals, warn = event_medals(_ev(html))
    assert not warn
    assert sorted((m, s[0]["name"]) for m, s, _ in medals) == [
        ("bronze", "C"), ("bronze", "D"), ("gold", "A"), ("silver", "B")]


def test_placement_finals_without_semis():
    html = ("<table class='matchlist'>" + _head("Finale")
            + _row(1, _p(1, "A", "X", True), _p(2, "B", "Y"), "21/1,21/1")
            + _row(2, _p(3, "C", "X", True), _p(4, "D", "Y"), "21/1,21/1")
            + _row(3, _p(5, "Pulje 1 #4", "", False), _p(6, "F", "Y"), "Hovedturnering")
            + "</table>")
    fmt, medals, warn = event_medals(_ev(html))
    assert fmt == "final_only" and not warn
    assert sorted((m, s[0]["name"]) for m, s, _ in medals) == [("gold", "A"), ("silver", "B")]


def _pool_html(n_players):
    rows = "".join(_row("", _p(i, f"P{i}", "X", True), _p(i + 1, f"P{i+1}", "Y"), "21/1,21/1")
                   for i in range(1, n_players))
    return "<table class='matchlist'>" + _head("Pulje 1") + rows + "</table>"


def _standings(n):
    return {"1": [{"rank": r, "players": [{"id": r, "name": f"P{r}", "club": "X", "seed": None,
                                           "status": None}],
                   "points": "", "played": "", "won_lost": "", "sets": "", "balls": ""}
                  for r in range(1, n + 1)]}


def test_single_pool_top3_and_bronze_needs_three():
    fmt, medals, _ = event_medals(_ev(_pool_html(4), _standings(4)))
    assert fmt == "single_pool"
    assert [m for m, _, _ in medals] == ["gold", "silver", "bronze"]
    _, medals2, _ = event_medals(_ev(_pool_html(2), _standings(2)))
    assert [m for m, _, _ in medals2] == ["gold", "silver"]


def test_multi_pool_no_medals():
    html = ("<table class='matchlist'>" + _head("Pulje 1")
            + _row("", _p(1, "A", "X", True), _p(2, "B", "Y"), "21/1")
            + _head("Pulje 2") + _row("", _p(3, "C", "X", True), _p(4, "D", "Y"), "21/1")
            + "</table>")
    fmt, medals, _ = event_medals(_ev(html))
    assert fmt == "multi_pool" and medals == []


def _dataset():
    final_html = ("<table class='matchlist'>" + _head("Finale")
                  + _row(1, _p(1, "Anna Test", "Højbjerg", True), _p(10, "Z", "Gug"), "21/1,21/1")
                  + "</table>")
    prelim_html = _pool_html(3)  # spiller 1-3, én pulje -> ville give medaljer
    return {"weekend": "2026-11-28", "tournaments": [
        {"tournament_id": 100, "title": "Finaler i By", "classes": [
            {"class_id": 11, "name": "U13 B", "age": "U13", "level": "B",
             "events": [_ev(final_html)]}]},
        {"tournament_id": 200, "title": "Indledende sted", "classes": [
            {"class_id": 21, "name": "U13 B", "age": "U13", "level": "B",
             "events": [_ev(prelim_html, _standings(3))]}]},
    ]}


def test_preliminary_detected_by_player_overlap():
    ds = _dataset()
    assert find_preliminary_events(ds) == {(21, 1)}
    res = compute_medals(ds)
    assert {m["tournament_id"] for m in res["medals"]} == {100}
    assert res["prelim"][0]["medals_removed"] == 3


def test_club_report_and_table():
    ds = {"weekend": "2026-11-28", "tournaments": [{"tournament_id": 1, "title": "T", "classes": [
        {"class_id": 1, "name": "U15 A", "age": "U15", "level": "A", "events": [_ev(KO_HTML)]}]}]}
    res = compute_medals(ds)
    rep = club_report(ds, res, "Højbjerg")
    assert rep["medals_per_player"] == {"gold": 1, "silver": 0, "bronze": 1}
    placements = {e["club_players"][0]["name"]: e["placement"] for e in rep["entries"]}
    assert placements == {"Anna Test": "Guld", "Dan Demo": "Bronze"}
    tbl = club_table(res["medals"])
    assert tbl[0]["club"] == "Højbjerg" and tbl[0]["total"] == 2


def test_display_name():
    assert display_name("Valdemar H. Nielsen", "short") == "Valdemar N."
    assert display_name("Valdemar H. Nielsen", "full") == "Valdemar H. Nielsen"
    assert display_name("Valdemar H. Nielsen", "none") == ""


def test_dates():
    # Ugen der indeholder i går
    assert default_week(date(2026, 11, 30)) == date(2026, 11, 28)   # mandag nat: ugen der lige sluttede
    assert default_week(date(2026, 11, 29)) == date(2026, 11, 28)   # søndag kl. 17: igangværende uge
    assert default_week(date(2026, 12, 29)) == date(2027, 1, 2)     # tirsdag: ugen der startede i går
    assert week_saturday(date(2026, 12, 28)) == date(2027, 1, 2)    # mandag i uge 53
    assert week_saturday(date(2026, 11, 29)) == date(2026, 11, 28)  # søndag hører til ugen før
    mon, sun = date(2026, 12, 28), date(2027, 1, 3)
    assert in_week("2026-12-28", "2026-12-30", mon, sun)            # Rønde man–ons
    assert not in_week("2026-12-27", "2026-12-27", mon, sun)        # søndagen før
    assert not in_week("2026-12-27", "2026-12-29", mon, sun)        # tæller i ugen, hvor det starter
    assert in_week("2027-01-03", "2027-01-04", mon, sun)
    assert in_week("2026-11-28", "2026-12-02", date(2026, 11, 23), date(2026, 11, 29))  # KBH KM
    assert season_id_for(date(2026, 11, 28)) == 2026
    assert season_id_for(date(2027, 2, 6)) == 2026


def test_week_title():
    from bpmedal.site import week_title
    assert week_title("2026-11-28") == "Uge 48 · 23.–29. november 2026"
    assert week_title("2027-01-02") == "Uge 53 · 28. december 2026–3. januar 2027"
    assert week_title("2026-10-31") == "Uge 44 · 26. oktober–1. november 2026"


def test_preliminary_whole_venue_when_majority_flagged():
    """Et puljested uden spilleroverlap i én disciplin regnes stadig som indledende,
    når resten af stedets discipliner er det (fx en finale der ikke blev registreret)."""
    ds = _dataset()
    lonely = _ev(_pool_html(3).replace("#1'", "#91'").replace("#2'", "#92'")
                 .replace("#3'", "#93'"), _standings(3))
    lonely["event_id"] = 2
    lonely["discipline"] = "DS"
    second = _ev(_pool_html(3), _standings(3))
    second["event_id"] = 3
    ds["tournaments"][1]["classes"][0]["events"] += [second]
    ds["tournaments"][0]["classes"][0]["events"] += [dict(_ev(
        "<table class='matchlist'>" + _head("Finale")
        + _row(1, _p(1, "Anna Test", "Højbjerg", True), _p(10, "Z", "Gug"), "21/1") + "</table>"),
        event_id=3)]
    ds["tournaments"][1]["classes"][0]["events"].append(lonely)
    assert find_preliminary_events(ds) == {(21, 1), (21, 2), (21, 3)}


def test_discipline_codes():
    assert parse.discipline_code("Herresingle") == "HS"
    assert parse.discipline_code("Double (M/K)") == "D"


def test_site_rows_carry_filter_data():
    from bpmedal.site import render_week
    ds = {"weekend": "2026-11-28", "tournaments": [{"tournament_id": 1, "title": "T", "classes": [
        {"class_id": 1, "name": "U15 A", "age": "U15", "level": "A", "events": [_ev(KO_HTML)]}]}]}
    rep = club_report(ds, compute_medals(ds), "Højbjerg")
    page = render_week(rep, "short", ["2026-11-28"], "nu", is_index=True)
    assert 'data-age="U15" data-level="A" data-disc="HS" data-medal="gold" data-n="1"' in page
    assert "Anna T." in page and "Anna Test" not in page


def test_week_selector_updates_all_pages(tmp_path):
    from bpmedal.site import write_site
    ds = {"weekend": "2026-11-28", "tournaments": [{"tournament_id": 1, "title": "T", "classes": [
        {"class_id": 1, "name": "U15 A", "age": "U15", "level": "A", "events": [_ev(KO_HTML)]}]}]}
    res = compute_medals(ds)
    for w in ("2026-11-28", "2026-12-05", "2026-11-21"):   # sidste er en ældre weekend hentet senere
        rep = club_report({**ds, "weekend": w}, res, "Højbjerg")
        write_site(tmp_path, rep, "short", "nu")
    idx = (tmp_path / "index.html").read_text()
    assert 'value="uger/2026-12-05.html" selected>Uge 49' in idx
    assert idx.index("2026-12-05") < idx.index("2026-11-28") < idx.index("2026-11-21")
    old = (tmp_path / "uger" / "2026-11-28.html").read_text()
    assert 'value="2026-11-28.html" selected' in old
    assert 'value="2026-12-05.html"' in old and 'value="2026-11-21.html"' in old


def test_post_line_like_club_post():
    from bpmedal.site import post_line, render_week
    base = {"class": "U13 M", "discipline": "MD", "medal": "silver",
            "club_players": [{"name": "Ester Lind Eks"}], "partners": [
                {"name": "Ditlev Prøve", "club": "Kolding BK"}]}
    assert post_line(base) == "U13M MD 🥈 Ester med makker Ditlev fra Kolding BK"
    both = {**base, "discipline": "DD", "partners": [],
            "club_players": [{"name": "Ester Eks"}, {"name": "Mathilde Test"}]}
    assert post_line(both) == "U13M DD 🥈 Ester og Mathilde"
    ds = {"weekend": "2026-11-28", "tournaments": [{"tournament_id": 1, "title": "T", "classes": [
        {"class_id": 1, "name": "U15 A", "age": "U15", "level": "A", "events": [_ev(KO_HTML)]}]}]}
    rep = club_report(ds, compute_medals(ds), "Højbjerg")
    assert 'data-line="U15A HS 🥇 Anna"' in render_week(rep, "short", ["2026-11-28"], "nu", True)
    assert "Tekst til opslag" not in render_week(rep, "none", ["2026-11-28"], "nu", True)


def test_week_without_club_entries_is_skipped(tmp_path):
    from bpmedal.site import write_site
    ds = {"weekend": "2026-11-28", "tournaments": [{"tournament_id": 1, "title": "T", "classes": [
        {"class_id": 1, "name": "U15 A", "age": "U15", "level": "A", "events": [_ev(KO_HTML)]}]}]}
    write_site(tmp_path, club_report(ds, compute_medals(ds), "Højbjerg"), "short", "28-11-2026 kl. 20:00")
    before = (tmp_path / "index.html").read_text(encoding="utf-8")
    empty = {"weekend": "2026-12-05", "tournaments": []}
    written = write_site(tmp_path, club_report(empty, compute_medals(empty), "Højbjerg"), "short",
                         "06-12-2026 kl. 17:00")
    after = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert written == [tmp_path / "index.html"]
    assert not (tmp_path / "uger" / "2026-12-05.html").exists()
    assert "Opdateret 06-12-2026 kl. 17:00" in after and "kl. 20:00</time>" not in after
    assert after.replace("06-12-2026 kl. 17:00", "28-11-2026 kl. 20:00") == before
