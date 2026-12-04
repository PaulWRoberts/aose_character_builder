import inspect
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from starlette.types import Scope

from aose.data.loader import GameData
from aose.characters.database import Database
from aose.characters.storage import new_character_id
from aose.paths import PROJECT_ROOT, state_dir

from .auth.config import AuthConfig
from .auth.middleware import WorkspaceAuthMiddleware
from .auth.routes import router as auth_router
from .auth.verify import build_verifier
from .auth.whitelist import Whitelist
from .ops_routes import router as ops_router
from .routes import router
from .security_headers import SecurityHeadersMiddleware
from .settings_routes import router as settings_router
from .spa import SpaRedirectMiddleware
from .share_routes import router as share_router
from .wizard import router as wizard_router


class NoCacheStaticFiles(StaticFiles):
    """Serve static files with ``Cache-Control: no-cache``.

    This is a local-only single-user dev app run with ``uvicorn --reload``;
    CSS/JS change often. ``no-cache`` forces the browser to revalidate on each
    load, so an edited stylesheet is picked up on a normal refresh instead of
    being served stale from the disk cache (which previously required a manual
    hard-refresh to see overlay/CSS fixes).
    """

    async def get_response(self, path: str, scope: Scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response

# FastAPI 0.137+ ships native OpenTelemetry instrumentation that runs on every
# request. The app doesn't use OpenTelemetry, and some fastapi/opentelemetry-api
# pairings crash inside it (fastapi 0.165 passes get_logger() positional args
# that opentelemetry-api 1.46 made keyword-only), so switch it off. Older
# FastAPI has no ``telemetry`` parameter, so only pass it where it exists.
_TELEMETRY_OFF = {"tracing": False, "metrics": False, "logs": False}


def _fastapi_kwargs() -> dict:
    if "telemetry" in inspect.signature(FastAPI.__init__).parameters:
        return {"telemetry": _TELEMETRY_OFF}
    return {}


# data/ and examples/ are read-only content that ships with the code, so they
# stay anchored to the source tree. Everything mutable moves with AOSE_STATE_DIR.
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_EXAMPLES_DIR = PROJECT_ROOT / "examples"


def _bootstrap_characters(characters_dir: Path, examples_dir: Path) -> None:
    """If characters/ is empty, seed it from examples/ so the app has demo content."""
    characters_dir.mkdir(parents=True, exist_ok=True)
    if any(characters_dir.glob("*.json")):
        return
    if not examples_dir.exists():
        return
    for example in sorted(examples_dir.glob("*.json")):
        (characters_dir / f"{new_character_id()}.json").write_bytes(example.read_bytes())


def create_app(
    data_dir: Path | None = None,
    characters_dir: Path | None = None,
    drafts_dir: Path | None = None,
    examples_dir: Path | None = None,
    settings_path: Path | None = None,
    seed_from_examples: bool = True,
    auth_config: "AuthConfig | None" = None,
    auth_verifier=None,
    database_path: Path | None = None,
) -> FastAPI:
    # None means "derive from the environment"; explicit arguments always win,
    # which is what lets tests inject tmp_path.
    state_root = state_dir()
    data_dir = data_dir if data_dir is not None else DEFAULT_DATA_DIR
    examples_dir = examples_dir if examples_dir is not None else DEFAULT_EXAMPLES_DIR
    characters_dir = characters_dir if characters_dir is not None else state_root / "characters"
    drafts_dir = drafts_dir if drafts_dir is not None else state_root / "drafts"
    settings_path = settings_path if settings_path is not None else state_root / "settings.json"

    app = FastAPI(title="AOSE Character Builder", **_fastapi_kwargs())
    app.state.data_dir = data_dir
    app.state.characters_dir = characters_dir
    app.state.drafts_dir = drafts_dir
    app.state.examples_dir = examples_dir
    app.state.settings_path = settings_path
    app.state.game_data = GameData.load(data_dir)
    injected_auth_config = auth_config is not None
    if auth_config is None:
        auth_config = AuthConfig.from_env(state_root)
    app.state.auth_config = auth_config
    app.state.database = None

    if auth_config is not None:
        # Injected configs keep test/custom repositories beside their workspace;
        # environment-configured deployments always keep the DB at the state
        # root so the standard backup includes it even with AOSE_USERS_DIR set.
        database_root = auth_config.users_root.parent if injected_auth_config else state_root
        app.state.database = Database(database_path or database_root / "aose.sqlite3")
        app.state.auth_whitelist = Whitelist(auth_config.whitelist_path)
        app.state.auth_verifier = auth_verifier or build_verifier(auth_config)

    if seed_from_examples and auth_config is None:
        _bootstrap_characters(characters_dir, examples_dir)

    static_dir = Path(__file__).parent / "static"
    app.mount("/static", NoCacheStaticFiles(directory=str(static_dir)), name="static")
    app.add_middleware(WorkspaceAuthMiddleware)

    if auth_config is not None:
        app.add_middleware(
            SessionMiddleware,
            secret_key=auth_config.session_secret,
            https_only=auth_config.cookie_secure,
            same_site="lax",
        )
        app.include_router(auth_router)
        # Sharing needs a stable uid to own a link, so it exists only with auth on.
        app.include_router(share_router)
        from .campaign_routes import router as campaign_router
        app.include_router(campaign_router)
        if auth_config.dev_login:
            from .auth.dev_login import router as dev_login_router
            app.include_router(dev_login_router)

    # Outside session + auth so the Svelte app sees every redirect (including the
    # auth gate's /login) as JSON, with any session cookie preserved.
    app.add_middleware(SpaRedirectMiddleware)
    # Registered last => outermost, so it also stamps auth redirects and /static.
    app.add_middleware(SecurityHeadersMiddleware)

    # Browsers ask for /favicon.ico on their own, with or without the shell's
    # <link rel="icon">: answer with the sheaf's wax-seal SVG, never a 404.
    favicon = static_dir / "favicon.svg"

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon_ico() -> FileResponse:
        return FileResponse(favicon, media_type="image/svg+xml",
                            headers={"Cache-Control": "public, max-age=86400"})

    app.include_router(ops_router)
    app.include_router(router)
    app.include_router(wizard_router)
    app.include_router(settings_router)
    return app


app = create_app()
