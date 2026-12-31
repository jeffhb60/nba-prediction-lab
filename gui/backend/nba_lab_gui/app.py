"""Same-origin, local GUI service. No automatic live connections."""
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from typing import Literal
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .auth import Account, Sessions
from .contracts import DataProvider, HistoryReport, Matchup, PerformanceReport, RegistryReport, Snapshot
from .analytics import history, performance
from .registry import RegistryAction, RegistryConflict, RegistryPreview
from .state import StateStore

COOKIE = "nba_lab_demo_session"


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


def create_app(provider: DataProvider, accounts: list[Account], *, port: int = 8502,
               dist: Path | None = None, ttl: int = 3600,
               state: StateStore | None = None, secure: bool = False) -> FastAPI:
    app = FastAPI(title="NBA Lab GUI", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    sessions = Sessions(accounts, ttl, store=state)
    registry = RegistryPreview(provider)
    from .research import ResearchArchive
    archive = ResearchArchive(getattr(provider, "path", Path.home()/".nba-prediction-lab"/"gui-live"/"snapshot.json").parent)
    scheme = "https" if secure else "http"
    origins = {f"{scheme}://127.0.0.1:{port}", f"{scheme}://localhost:{port}"}
    storage = "sqlite" if state else "in-memory"

    def audit(action, actor, detail=""):
        if state:
            state.audit(action, actor, detail)

    def session_info(account):
        return {"username":account.username,"role":account.role,
                "account_storage":storage,"session_storage":"in-memory","secure_transport":secure}

    @app.middleware("http")
    async def local_boundary(request: Request, call_next):
        host = request.headers.get("host", "")
        if request.scope["scheme"] != scheme or host not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            return Response(status_code=400)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            if request.headers.get("origin") not in origins or request.headers.get("origin") != f"{scheme}://{host}":
                return Response(status_code=403)
            length = request.headers.get("content-length")
            if length is None or not length.isdecimal() or int(length)>4096:
                return Response(status_code=413)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        return response

    def current(request: Request) -> Account:
        account = sessions.get(request.cookies.get(COOKIE))
        if account is None:
            raise HTTPException(status_code=401, detail="Sign in required")
        return account

    @app.post("/api/v1/auth/login")
    def login(body: Login, request: Request, response: Response):
        token, status = sessions.login(body.username, body.password)
        if token is None:
            audit("auth.denied","unknown","throttled" if status==429 else "invalid credentials")
            raise HTTPException(status_code=status, detail="Try again later" if status==429 else "Invalid credentials")
        sessions.logout(request.cookies.get(COOKIE))
        account = sessions.get(token)
        if account is None:
            raise HTTPException(status_code=401, detail="Sign in required")
        audit("auth.login",account.username)
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=secure,
                            max_age=ttl, path="/api/v1")
        return session_info(account)

    @app.get("/api/v1/auth/session")
    def session(account: Account = Depends(current)):
        return session_info(account)

    @app.post("/api/v1/auth/logout", status_code=204)
    def logout(request: Request, response: Response):
        account = sessions.get(request.cookies.get(COOKIE))
        sessions.logout(request.cookies.get(COOKIE))
        if account:
            audit("auth.logout",account.username)
        response.delete_cookie(COOKIE, path="/api/v1", httponly=True, samesite="strict", secure=secure)

    @app.get("/api/v1/snapshot", response_model=Snapshot)
    def snapshot(_: Account = Depends(current)):
        return provider.snapshot()

    @app.get("/api/v1/matchups/{game_id}", response_model=Matchup)
    def matchup(game_id: str, _: Account = Depends(current)):
        result = provider.matchup(game_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Matchup unavailable")
        return result

    def captured_provider():
        return provider.capture() if hasattr(provider, "capture") else provider

    @app.get("/api/v1/history", response_model=HistoryReport)
    def history_report(days: int = Query(28, ge=7, le=366), _: Account = Depends(current)):
        return history(captured_provider(), days)

    @app.get("/api/v1/performance", response_model=PerformanceReport)
    def performance_report(days: int = Query(28, ge=7, le=56),
                           timing: Literal["actual_verified", "schedule_only"] = "actual_verified",
                           _: Account = Depends(current)):
        return performance(captured_provider(), days, timing)

    @app.get("/api/v1/registry", response_model=RegistryReport)
    def registry_report(_: Account = Depends(current)):
        return RegistryPreview(captured_provider()).report() if provider.snapshot().source=="live" else registry.report()

    @app.post("/api/v1/registry/actions", response_model=RegistryReport)
    def registry_action(body: RegistryAction, account: Account = Depends(current)):
        if account.role != "admin":
            raise HTTPException(status_code=403, detail="Administrator required")
        try:
            report = registry.act(body, account.username)
            audit("rehearsal."+body.action,account.username,body.target)
            return report
        except RegistryConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/v1/admin/lifecycle")
    def lifecycle_report(account: Account = Depends(current)):
        if account.role != "admin":
            raise HTTPException(status_code=403, detail="Administrator required")
        if provider.snapshot().source != "live":
            return {"available": False, "stale": True}
        from .lifecycle_review import report
        return report(archive.directory / "lifecycle.json")

    @app.get("/api/v1/research")
    def research_report(_: Account = Depends(current)):
        if provider.snapshot().source != "live":
            return {"available": False, "rows": [], "candidates": []}
        return {"available": bool(value := archive.evaluation()),
                **(value or {"rows": [], "candidates": []})}

    @app.get("/api/v1/historical")
    def historical(q: str = Query("", max_length=80), start: str = Query("", max_length=10),
                   end: str = Query("", max_length=10), minimum: int = Query(0, ge=0, le=500),
                   total: int = Query(0, ge=0, le=1000), season: str = "", team: str = Query("", max_length=3),
                   offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100),
                   _: Account = Depends(current)):
        if provider.snapshot().source != "live":
            return {"available": False, "seasons": [], "games": [], "total": 0}
        seasons = archive.seasons()
        value = archive.games(season or (seasons[0] if seasons else ""), team.upper(), offset, limit, q, start, end, minimum, total)
        return {"available": value is not None, "seasons": seasons,
                **(value or {"games": [], "total": 0})}

    @app.get("/api/v1/historical/daily")
    def historical_daily(season: str = "", team: str = Query("", max_length=3),
                         role: Literal["champion", "challenger"] = "champion",
                         _: Account = Depends(current)):
        if provider.snapshot().source != "live":
            return {"available": False, "seasons": [], "records": []}
        seasons = archive.seasons()
        value = archive.daily_predictions(season or (seasons[0] if seasons else ""), team.upper(), role)
        return {"available": value is not None, "seasons": seasons,
                **(value or {"records": []})}

    @app.get("/api/v1/admin/status")
    def admin_status(account: Account = Depends(current)):
        if account.role != "admin":
            raise HTTPException(status_code=403, detail="Administrator required")
        return {"mode":provider.snapshot().source, "database_used":False,
                "training_enabled":False, "live_forecasts_enabled":False,
                "account_storage":storage, "session_storage":"in-memory", "secure_transport":secure,
                "gui_state_persistent":state is not None}

    @app.get("/api/v1/admin/accounts")
    def account_list(account: Account = Depends(current)):
        if account.role != "admin":
            raise HTTPException(status_code=403, detail="Administrator required")
        return state.accounts() if state else [{"username":a.username,"role":a.role,"enabled":1} for a in accounts]

    @app.get("/api/v1/admin/audit")
    def audit_list(limit: int = Query(50, ge=1, le=100), account: Account = Depends(current)):
        if account.role != "admin":
            raise HTTPException(status_code=403, detail="Administrator required")
        return state.events(limit) if state else []

    @app.get("/healthz")
    def health():
        # Minimal process health only; no data, auth state or provider details.
        return {"status":"ok"}

    if dist is not None and (dist/"index.html").is_file():
        app.mount("/assets", StaticFiles(directory=dist/"assets"), name="assets")

        @app.get("/")
        def index():
            return FileResponse(dist/"index.html")

    else:
        @app.get("/")
        def missing_build():
            return JSONResponse({"detail":"Build the GUI frontend first."}, status_code=503)

    return app
