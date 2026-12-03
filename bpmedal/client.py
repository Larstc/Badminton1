"""HTTP-klient til badmintonplayer.dk's interne ASMX-tjeneste.

Alle svar caches som filer, så en kørsel kan genoptages og parses om uden
nye kald. Takten er rolig (standard 1 kald/sek.).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import logging
import re
import time
from pathlib import Path

import requests

BASE = "https://www.badmintonplayer.dk"
WS = BASE + "/SportsResults/Components/WebService1.asmx/"
KEY_PAGE = BASE + "/DBF/Turnering/VisResultater/"
USER_AGENT = "Badminton1-medaljeoversigt/1.0 (hobbyprojekt; rolig takt)"

log = logging.getLogger(__name__)


class ApiError(RuntimeError):
    pass


class Client:
    def __init__(self, cache_dir: Path | None, delay: float = 1.0, refresh: bool = False,
                 retries: int = 3, offline: bool = False):
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.delay = delay
        self.refresh = refresh
        self.retries = retries
        self.offline = offline
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self._key: str | None = None
        self._last_call = 0.0
        self.calls = 0
        self.cache_hits = 0
        self.errors: list[str] = []

    # -- infrastruktur -------------------------------------------------
    def _throttle(self) -> None:
        wait = self.delay - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()

    @property
    def key(self) -> str:
        if self._key is None:
            self._throttle()
            r = self.session.get(KEY_PAGE, timeout=30)
            r.raise_for_status()
            self.calls += 1
            m = re.search(r"SR_CallbackContext\s*=\s*'([0-9A-Fa-f]+)'", r.text)
            if not m:
                raise ApiError("Fandt ikke SR_CallbackContext på " + KEY_PAGE)
            self._key = m.group(1)
        return self._key

    def _cache_path(self, method: str, params: dict) -> Path | None:
        if not self.cache_dir:
            return None
        ident = json.dumps(params, sort_keys=True)
        h = hashlib.sha1(ident.encode()).hexdigest()[:16]
        return self.cache_dir / method / f"{h}.json.gz"

    def call(self, method: str, **params) -> dict:
        """Kald en ASMX-metode og returnér feltet ``d``."""
        path = self._cache_path(method, params)
        if path and path.exists() and not self.refresh:
            self.cache_hits += 1
            with gzip.open(path, "rt", encoding="utf-8") as f:
                return json.load(f)["d"]
        if self.offline:
            raise ApiError(f"offline: {method} {params} findes ikke i cachen")

        last_exc: Exception | None = None
        for attempt in range(1, self.retries + 1):
            body = {"callbackcontextkey": self.key, **params}
            self._throttle()
            try:
                r = self.session.post(WS + method, json=body, timeout=60)
                self.calls += 1
                data = r.json() if r.content else {}
                if r.status_code == 200 and "d" in data:
                    if path:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        with gzip.open(path, "wt", encoding="utf-8") as f:
                            json.dump({"method": method, "params": params, "d": data["d"]}, f,
                                      ensure_ascii=False)
                    return data["d"]
                last_exc = ApiError(f"{method} {params}: HTTP {r.status_code} {str(data)[:200]}")
            except (requests.RequestException, ValueError) as exc:
                last_exc = exc
            log.warning("Forsøg %d fejlede: %s", attempt, last_exc)
            # Nøglen kan være udløbet: hent en ny og vent lidt længere.
            self._key = None
            time.sleep(self.delay * 3 * attempt)
        self.errors.append(str(last_exc))
        raise ApiError(str(last_exc))

    # -- endpoints -----------------------------------------------------
    def season_plan(self, season_id: int, date_from: str, date_to: str) -> str:
        """Datoer som dd-mm-yyyy. Returnerer HTML."""
        d = self.call(
            "GetSeasonPlan", seasonid=season_id, regionids=None, agegroupids=None,
            classids=None, strfrom=date_from, strto=date_to, strweekno="", strweekno2="",
            georegionids=None, clubid=None, disciplines=None, playerid=None, birthdate="",
            age=None, points=None, gender="", publicseasonplan=True, showleague=False,
            selectclientfunction="x", page=0)
        return d["html"]

    def tournament_results(self, class_id: int) -> dict:
        """Returnerer dict med 'Html' (events) og 'ClassInfo' (turneringsinfo + rækker)."""
        return self.call("SearchTournamentResults", tournamentclassid=class_id,
                         clientselectfunction="x")

    def matches(self, class_id: int, event_id: int, tab: int = 0, group: int = 0) -> str:
        d = self.call("SearchTournamentMatches", tournamentclassid=class_id,
                      tournamenteventid=event_id, clubid=0, playerid=0, tabnumber=tab,
                      groupnumber=group, locationnumber=0, clientselectfunction="x")
        return d["Html"]

    def pool_standings(self, class_id: int, event_id: int, group: int) -> str:
        return self.matches(class_id, event_id, tab=5, group=group)
