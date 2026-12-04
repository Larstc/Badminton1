# Badminton medaljeoversigt

Henter weekendens ungdomsresultater (U09–U19) fra badmintonplayer.dk, beregner
medaljer efter medaljeregler v2 og bygger en statisk side med ugens
Højbjerg-resultater: medaljer først, derefter øvrige placeringer.

Siden ligger i `docs/` og publiceres med GitHub Pages. Et GitHub Actions-job
kører hver mandag nat og committer den nye side. Derudover kører det søndag
kl. 17 dansk tid for den igangværende weekend, så resultaterne kommer samme dag.
Søndagens side kan mangle kampe, der stadig spilles; mandagens kørsel henter alt
forfra og overskriver den.

## Kør lokalt

```bash
pip install -r requirements.txt
python -m bpmedal                        # seneste afsluttede weekend
python -m bpmedal --weekend 2026-11-28   # bestemt weekend (lørdagens dato)
python -m bpmedal --weekend 2026-11-28 --offline   # genberegn kun fra cache
python -m pytest -q
```

En weekend er ca. 1.000–1.300 kald med 1 sekunds pause, altså 20–30 minutter.
Alle svar gemmes i `cache/raw/`, så en ny kørsel af samme weekend ikke kalder
siden igen (brug `--refresh` for at hente forfra).

Til validering mod testweekenden 28.–29. nov. 2026:

```bash
python scripts/valider_testweekend.py
```

## Navne og data

Repoet er offentligt. Derfor:

* `cache/` er gitignored. Den indeholder rå svar og alle kampe som JSON/CSV
  (`cache/data/<weekend>/`) med navne på alle spillere.
* I git ligger kun siden (`docs/`) og klubtal uden navne (`docs/data/`).
* Navnevisning styres af `BP_NAME_MODE` i `.github/workflows/ugentlig.yml`:
  `short` = "Fornavn E." (standard), `full` = fulde navne, `none` = ingen navne.
  Skift først til `full`, når Højbjerg har sagt ja.
* Siden har `noindex`, så søgemaskiner bliver bedt om ikke at indeksere den.

## Medaljeregler v2

| Situation | Regel |
| --- | --- |
| Finale og semifinaler | Guld, sølv, begge tabende semifinalister bronze (også ved W.O./afbud) |
| Finale tabt på W.O./afbud | Sølv |
| Finale uden semifinaler | Guld og sølv, ingen bronze |
| Flere finaler i samme disciplin | Placeringsspil: puljevinderne spiller første spilletræ, 2'erne det næste osv. Kun første træ giver medaljer |
| Kun én pulje, intet slutspil | Top 3 efter den officielle puljestilling (bronze kun ved mindst 3) |
| Flere puljer uden finale | Ingen medaljer |
| Indledende puljesteder | Tæller ikke |

**Indledende puljesteder** genkendes uden navnematch: et event uden en spillet
finale er indledende, hvis mindst én af dets spillere samme weekend spiller samme
række og disciplin i en anden turnering, som har en spillet finale. Er over
halvdelen af et stævnes events indledende, regnes hele stævnet som puljested.

Alle ungdomsstævner tæller, også introstævner (fx Introturnering Grindsted).
Det og reglen om W.O. i finalen er bekræftet af Lars 3. dec. 2026.

**v1 → v2 (3. dec. 2026):** v1 gav medaljer for hver finale. Puljestillingerne for
KMU U11 B HS og Brabrand (21. nov.) viser, at de ekstra finaler er placeringskampe
mellem puljernes 2'ere, 3'ere osv. Et puljested kræver nu, at over halvdelen af
stævnets discipliner overlapper et finalestævne. Et enkelt overlap var ikke nok,
fordi spillere kan spille to stævner samme weekend.

Medaljer tælles per spiller. En double fra samme klub giver klubben 2 medaljer.

## Datakilde

Badmintonplayer.dk har intet officielt API. Scriptet bruger den interne
ASMX-tjeneste, som siden selv bruger (`GetSeasonPlan`,
`SearchTournamentResults`, `SearchTournamentMatches`). Nøglen
`callbackcontextkey` hentes frisk ved hver kørsel. Takten er rolig (1 kald/sek.).

## GitHub Pages

Settings → Pages → Source: *Deploy from a branch*, branch `main`, mappe `/docs`.
