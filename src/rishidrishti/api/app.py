"""FastAPI service. Modes A-G of the spec map onto these endpoints.

Security posture (see docs/SECURITY_AND_PRIVACY.md):
  * Every endpoint except /health requires `X-API-Key` (constant-time compare). No key configured =>
    the app refuses to start rather than running open.
  * Per-key sliding-window rate limit (in-process; use a gateway for multi-instance deployments).
  * Birth details are stored only with explicit consent, encrypted at rest; responses to /chart do not
    persist anything unless a profile is created.
  * Input is validated by pydantic; computation errors return 422 with a message, never a stack trace.
"""
from __future__ import annotations

import hmac
import time
from collections import defaultdict, deque
from datetime import date, datetime
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from ..agents.llm import TemplateProvider
from ..agents.orchestrator import BirthRequest, run_pipeline
from ..analysis.events import LifeEvent
from ..astronomy import ephemeris as eph
from ..astronomy.timeutil import to_time_input
from ..chart.builder import ChartConfig, birth_time_sweep, build_chart
from ..forecast.engine import PERIODS
from ..knowledge.registry import Registry
from ..rules.engine import load_seed_registry
from ..validation import lab
from .store import ConsentRequired, NotFound, Store


class BirthIn(BaseModel):
    local_datetime: datetime
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    tz_name: str | None = None
    utc_offset_hours: float | None = Field(default=None, ge=-14, le=14)
    node_type: str = "mean"
    dasha_year_days: float = Field(default=365.25, gt=300, lt=400)


class SweepIn(BirthIn):
    plus_minus_minutes: float = Field(ge=0, le=720)
    step_minutes: float = Field(default=5.0, gt=0, le=120)


class ProfileIn(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    birth: BirthIn
    consent: bool
    retention_days: int = Field(default=365, ge=1, le=3650)


class EventIn(BaseModel):
    category: str
    start: date
    end: date | None = None
    description: str = Field(max_length=2000)
    date_certainty: str = "exact"


class AnalyzeIn(BaseModel):
    birth: BirthIn
    query: str | None = Field(default=None, max_length=300)
    events: list[EventIn] = Field(default_factory=list, max_length=50)
    forecast_category: str | None = None
    forecast_period: str | None = None
    today: date | None = None


LAB_MAX_PERSONS = 20
LAB_MAX_EVENTS_PER_PERSON = 60
LAB_MAX_CONTROLS = 300
LAB_MAX_PERMUTATIONS = 5000
LAB_MAX_SCORED_DATES = 4000  # ~8 ms each on the reference machine => roughly 30 s worst case


class LabPersonIn(BaseModel):
    pid: str = Field(min_length=1, max_length=64)
    birth: BirthIn
    events: list[EventIn] = Field(max_length=LAB_MAX_EVENTS_PER_PERSON)
    window_start: date
    window_end: date


class LabIn(BaseModel):
    persons: list[LabPersonIn] = Field(min_length=1, max_length=LAB_MAX_PERSONS)
    categories: list[str] | None = Field(default=None, max_length=14)
    n_controls: int = Field(default=120, ge=30, le=LAB_MAX_CONTROLS)
    n_perm: int = Field(default=2000, ge=200, le=LAB_MAX_PERMUTATIONS)
    seed: int = Field(default=0, ge=0, le=2**31)
    alpha: float = Field(default=0.05, gt=0, lt=0.5)


class RateLimiter:
    def __init__(self, limit: int, window_s: float, clock=time.monotonic) -> None:
        self.limit, self.window, self.clock = limit, window_s, clock
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = self.clock()
        q = self.hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            raise HTTPException(429, "rate limit exceeded")
        q.append(now)


def _birth_to_request(b: BirthIn) -> BirthRequest:
    return BirthRequest(local=b.local_datetime.replace(tzinfo=None), lat=b.latitude, lon=b.longitude,
                        tz_name=b.tz_name, utc_offset_hours=b.utc_offset_hours,
                        config=ChartConfig(node_type=b.node_type, dasha_year_days=b.dasha_year_days))


def create_app(api_key: str | None, store: Store, registry: Registry | None = None,
               rate_limit: int = 60) -> FastAPI:
    if not api_key or len(api_key) < 16:
        raise RuntimeError("an API key of at least 16 characters is required; refusing to start open")
    app = FastAPI(title="RishiDrishti", version="0.1.0",
                  description="Auditable Jyotisha research API. Not a source of advice; see /disclaimer.")
    reg = registry or load_seed_registry()
    limiter = RateLimiter(rate_limit, 60.0)

    def auth(request: Request, x_api_key: str | None = Header(default=None)) -> str:
        if x_api_key is None or not hmac.compare_digest(x_api_key.encode(), api_key.encode()):
            raise HTTPException(401, "invalid or missing API key")
        limiter.check(x_api_key)
        return "api-key-holder"

    def guarded(fn):
        try:
            return fn()
        except HTTPException:
            raise
        except ConsentRequired as e:
            raise HTTPException(403, str(e)) from e
        except NotFound as e:
            raise HTTPException(404, "not found") from e
        except (ValueError, KeyError) as e:
            raise HTTPException(422, str(e)) from e

    @app.get("/health")
    def health():
        return {"status": "ok"}

    ui_file = Path(__file__).resolve().parent / "ui" / "index.html"  # package data: also found when installed

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def ui():
        # The page itself holds no data and no key; it asks the user for the API key at runtime.
        if not ui_file.exists():
            raise HTTPException(404, "UI not installed")
        return HTMLResponse(ui_file.read_text(encoding="utf-8"),
                            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                                     "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                                "script-src 'self' 'unsafe-inline'; img-src 'self' data:",
                                     "Referrer-Policy": "no-referrer"})

    @app.get("/disclaimer")
    def disclaimer():
        return {"text": ("This system treats Jyotisha as a traditional interpretive framework. It does not "
                         "claim astrology has scientifically established predictive power. Do not use it for "
                         "medical, legal or financial decisions."),
                "rules": reg.verification_summary(), "periods": sorted(PERIODS)}

    # ---- Mode A / G: natal chart with every intermediate value
    @app.post("/v1/chart")
    def chart(b: BirthIn, _: str = Depends(auth)):
        def run():
            req = _birth_to_request(b)
            c = build_chart(req.local, req.lat, req.lon, tz_name=req.tz_name,
                            utc_offset_hours=req.utc_offset_hours, config=req.config)
            return c.model_dump(mode="json", exclude={"mahadashas"}) | {
                "mahadashas": [m.model_dump() for m in c.mahadashas[:9]]}
        return guarded(run)

    @app.post("/v1/chart/sweep")
    def sweep(s: SweepIn, _: str = Depends(auth)):
        def run():
            req = _birth_to_request(s)
            return birth_time_sweep(req.local, req.lat, req.lon, plus_minus_minutes=s.plus_minus_minutes,
                                    step_minutes=s.step_minutes, tz_name=req.tz_name,
                                    utc_offset_hours=req.utc_offset_hours, config=req.config
                                    ).model_dump(mode="json")
        return guarded(run)

    # ---- Modes B, C, D: full multi-agent pipeline
    @app.post("/v1/analyze")
    def analyze(a: AnalyzeIn, _: str = Depends(auth)):
        def run():
            evs = [LifeEvent(id=f"ev{i}", category=e.category, description=e.description, start=e.start,
                             end=e.end, date_certainty=e.date_certainty) for i, e in enumerate(a.events)]
            fc = (a.forecast_category, a.forecast_period) if a.forecast_category and a.forecast_period else None
            return run_pipeline(_birth_to_request(a.birth), query=a.query, events=evs or None, forecast=fc,
                                today=a.today or date.today(), registry=reg, provider=TemplateProvider())
        return guarded(run)

    # ---- Mode E: research laboratory (retrospective hypothesis test; nothing is stored or learned)
    @app.post("/v1/lab/run")
    def lab_run(body: LabIn, _: str = Depends(auth)):
        def run():
            ids = [p.pid for p in body.persons]
            if len(set(ids)) != len(ids):
                raise ValueError("duplicate person ids")
            persons = []
            for p in body.persons:
                if p.window_end <= p.window_start:
                    raise ValueError(f"person '{p.pid}': window_end must be after window_start")
                req = _birth_to_request(p.birth)
                chart_ = build_chart(req.local, req.lat, req.lon, tz_name=req.tz_name,
                                     utc_offset_hours=req.utc_offset_hours, config=req.config)
                evs = tuple(LifeEvent(id=f"{p.pid}-{i}", category=e.category, description=e.description,
                                      start=e.start, end=e.end, date_certainty=e.date_certainty)
                            for i, e in enumerate(p.events))
                persons.append(lab.Person(pid=p.pid, chart=chart_, events=evs,
                                          window_start=p.window_start, window_end=p.window_end))
            cost = lab.estimate_scored_dates(persons, body.categories, body.n_controls)
            if cost > LAB_MAX_SCORED_DATES:
                raise HTTPException(413, f"request would score {cost} dates; the limit is "
                                         f"{LAB_MAX_SCORED_DATES}. Reduce persons, categories or n_controls.")
            report = lab.run_lab(persons, body.categories, n_controls=body.n_controls, n_perm=body.n_perm,
                                 seed=body.seed, alpha=body.alpha)
            return {"report": report.model_dump(mode="json"),
                    "settings": {"n_persons": len(persons), "categories": body.categories or "all with >=3 events",
                                 "n_controls": body.n_controls, "n_perm": body.n_perm, "seed": body.seed,
                                 "alpha": body.alpha, "dates_scored": cost},
                    "mode": "E: research laboratory (retrospective)",
                    "note": ("Retrospective test on supplied data only. Nothing was stored. Running many "
                             "variants of this request and keeping the best one is p-hacking: the "
                             "'n_hypotheses_tested' in the report counts only THIS request. A prospective "
                             "test needs a pre-registered forecast log, not this endpoint.")}
        return guarded(run)

    @app.get("/v1/scripture/search")
    def scripture(q: str, verified_only: bool = False, _: str = Depends(auth)):
        hits = reg.search(q, k=5, verified_only=verified_only)
        return {"query": q, "results": [{"rule_id": r.id, "name": r.name, "score": round(s, 4),
                                         "citations": [c.model_dump(mode="json") for c in r.citations]}
                                        for r, s in hits],
                "note": "Only registry records are returned. Unverified citations carry no locator or text."}

    @app.get("/v1/time")
    def time_convert(local: datetime, tz_name: str | None = None, utc_offset_hours: float | None = None,
                     _: str = Depends(auth)):
        return guarded(lambda: to_time_input(local.replace(tzinfo=None), tz_name, utc_offset_hours
                                             ).model_dump(mode="json"))

    @app.get("/v1/ephemeris/info")
    def ephem_info(_: str = Depends(auth)):
        return eph.ephemeris_info().model_dump()

    # ---- profiles (consent + encryption)
    @app.post("/v1/profiles", status_code=201)
    def create_profile(p: ProfileIn, who: str = Depends(auth)):
        return guarded(lambda: {"id": store.create_profile(
            p.label, p.birth.model_dump(mode="json"), consent=p.consent, actor=who,
            retention_days=p.retention_days)})

    @app.post("/v1/profiles/{pid}/events", status_code=201)
    def add_event(pid: str, e: EventIn, who: str = Depends(auth)):
        return guarded(lambda: {"id": store.add_event(pid, e.category, e.start, e.description, end=e.end,
                                                      certainty=e.date_certainty, actor=who)})

    @app.get("/v1/profiles/{pid}/events")
    def list_events(pid: str, who: str = Depends(auth)):
        return guarded(lambda: store.list_events(pid, who))

    @app.delete("/v1/profiles/{pid}", status_code=204)
    def erase(pid: str, who: str = Depends(auth)):
        guarded(lambda: store.delete_profile(pid, who))

    return app
