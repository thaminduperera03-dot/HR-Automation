from __future__ import annotations

import logging
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.core.config import settings
from app.database.db import init_db

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


# ── Lifespan ──────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Handle startup and shutdown events via modern lifespan API."""
    logger.info("Initialising database …")
    await init_db()
    logger.info("Database ready.  Server is up.")
    yield
    logger.info("Shutting down.")


# ── ZeloraTech Swagger dark theme CSS ─────────────────────────────────────────
ZELORATECH_SWAGGER_CSS = """
  @import url('https://fonts.googleapis.com/css2?family=Syne:wght@400;600;700;800&family=JetBrains+Mono:wght@400;500&family=DM+Sans:wght@300;400;500&display=swap');

  :root {
    --z-navy:   #060b18;
    --z-dark:   #0b1225;
    --z-card:   #0f1a30;
    --z-border: #1a2d50;
    --z-cyan:   #00d4ff;
    --z-blue:   #0066ff;
    --z-green:  #00ff88;
    --z-amber:  #ffaa00;
    --z-red:    #ff4455;
    --z-text:   #e2e8f0;
    --z-muted:  #64748b;
  }

  /* ── Base ── */
  body { background: var(--z-navy) !important; font-family: 'DM Sans', sans-serif !important; }

  body::before {
    content: '';
    position: fixed; inset: 0; z-index: 0; pointer-events: none;
    background-image:
      linear-gradient(rgba(0,212,255,0.025) 1px, transparent 1px),
      linear-gradient(90deg, rgba(0,212,255,0.025) 1px, transparent 1px);
    background-size: 40px 40px;
  }

  /* ── Top bar ── */
  .swagger-ui .topbar {
    background: rgba(6,11,24,0.95) !important;
    border-bottom: 1px solid var(--z-border) !important;
    backdrop-filter: blur(20px) !important;
    padding: 10px 20px !important;
  }

  .swagger-ui .topbar-wrapper { gap: 14px !important; }

  .swagger-ui .topbar-wrapper .link {
    display: flex !important; align-items: center !important; gap: 10px !important;
    text-decoration: none !important;
  }

  .swagger-ui .topbar-wrapper .link::before {
    content: 'ZT';
    display: flex; align-items: center; justify-content: center;
    width: 34px; height: 34px;
    background: linear-gradient(135deg, #0066ff, #00d4ff);
    border-radius: 8px;
    font-family: 'Syne', sans-serif;
    font-weight: 800; font-size: 14px; color: white;
    letter-spacing: -0.5px;
    flex-shrink: 0;
  }

  .swagger-ui .topbar-wrapper .link::after {
    content: 'ZeloraTech · HR Automation Engine';
    font-family: 'Syne', sans-serif;
    font-size: 15px; font-weight: 700;
    background: linear-gradient(90deg, #ffffff, #00d4ff);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
  }

  .swagger-ui .topbar-wrapper img { display: none !important; }
  .swagger-ui .topbar-wrapper a span { display: none !important; }

  /* ── Info section ── */
  .swagger-ui .information-container {
    background: linear-gradient(135deg, rgba(0,102,255,0.08), rgba(0,212,255,0.04)) !important;
    border-bottom: 1px solid var(--z-border) !important;
    padding: 2rem 2.5rem !important;
  }

  .swagger-ui .info { margin: 0 !important; }

  .swagger-ui .info .title {
    font-family: 'Syne', sans-serif !important;
    font-size: 28px !important; font-weight: 800 !important;
    background: linear-gradient(90deg, #ffffff, #00d4ff) !important;
    -webkit-background-clip: text !important;
    -webkit-text-fill-color: transparent !important;
    background-clip: text !important;
    margin-bottom: 8px !important;
  }

  .swagger-ui .info .title small {
    background: rgba(0,212,255,0.12) !important;
    border: 1px solid rgba(0,212,255,0.2) !important;
    border-radius: 6px !important;
    padding: 3px 10px !important;
    font-size: 11px !important; font-weight: 500 !important;
    color: var(--z-cyan) !important;
    -webkit-text-fill-color: var(--z-cyan) !important;
    vertical-align: middle !important; margin-left: 10px !important;
  }

  .swagger-ui .info p, .swagger-ui .info li {
    color: var(--z-muted) !important; font-size: 14px !important;
  }

  /* ── Wrapper / main content ── */
  .swagger-ui .wrapper { background: transparent !important; max-width: 1200px !important; }
  .swagger-ui { color: var(--z-text) !important; background: transparent !important; }

  /* ── Section headers (default / ops) ── */
  .swagger-ui .opblock-tag {
    font-family: 'Syne', sans-serif !important;
    font-size: 13px !important; font-weight: 700 !important;
    text-transform: uppercase !important; letter-spacing: 0.08em !important;
    color: var(--z-cyan) !important;
    border-bottom: 1px solid var(--z-border) !important;
    padding: 12px 0 !important; margin: 1rem 0 0.5rem !important;
  }

  .swagger-ui .opblock-tag:hover { background: transparent !important; }

  /* ── Operation blocks ── */
  .swagger-ui .opblock {
    background: var(--z-card) !important;
    border: 1px solid var(--z-border) !important;
    border-radius: 12px !important;
    margin-bottom: 10px !important;
    box-shadow: none !important;
    overflow: hidden !important;
    transition: border-color 0.2s !important;
  }

  .swagger-ui .opblock:hover { border-color: rgba(0,212,255,0.25) !important; }

  .swagger-ui .opblock .opblock-summary {
    background: transparent !important;
    border: none !important;
    padding: 12px 16px !important;
  }

  .swagger-ui .opblock .opblock-summary-method {
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 11px !important; font-weight: 500 !important;
    border-radius: 6px !important; min-width: 58px !important;
    text-align: center !important; padding: 4px 8px !important;
    border: none !important;
  }

  /* POST */
  .swagger-ui .opblock.opblock-post { border-left: 3px solid var(--z-green) !important; }
  .swagger-ui .opblock.opblock-post .opblock-summary-method { background: rgba(0,255,136,0.15) !important; color: var(--z-green) !important; }
  .swagger-ui .opblock.opblock-post .opblock-summary { border-color: transparent !important; }

  /* GET */
  .swagger-ui .opblock.opblock-get { border-left: 3px solid #60a5fa !important; }
  .swagger-ui .opblock.opblock-get .opblock-summary-method { background: rgba(0,102,255,0.15) !important; color: #60a5fa !important; }
  .swagger-ui .opblock.opblock-get .opblock-summary { border-color: transparent !important; }

  /* DELETE */
  .swagger-ui .opblock.opblock-delete { border-left: 3px solid var(--z-red) !important; }
  .swagger-ui .opblock.opblock-delete .opblock-summary-method { background: rgba(255,68,85,0.15) !important; color: var(--z-red) !important; }
  .swagger-ui .opblock.opblock-delete .opblock-summary { border-color: transparent !important; }

  .swagger-ui .opblock-summary-path {
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 13px !important; color: var(--z-text) !important;
  }

  .swagger-ui .opblock-summary-description {
    font-size: 13px !important; color: var(--z-muted) !important;
  }

  /* ── Expanded opblock body ── */
  .swagger-ui .opblock .opblock-body {
    background: rgba(0,0,0,0.25) !important;
    border-top: 1px solid var(--z-border) !important;
  }

  .swagger-ui .opblock-description-wrapper p,
  .swagger-ui .opblock-external-docs-wrapper p,
  .swagger-ui .opblock-title_normal p { color: var(--z-muted) !important; }

  /* ── Parameters ── */
  .swagger-ui .parameters-col_name { color: var(--z-cyan) !important; font-family: 'JetBrains Mono', monospace !important; }
  .swagger-ui .parameter__name { color: var(--z-text) !important; font-family: 'JetBrains Mono', monospace !important; }
  .swagger-ui .parameter__type { color: var(--z-muted) !important; font-size: 11px !important; }
  .swagger-ui table thead tr th { color: var(--z-muted) !important; border-bottom: 1px solid var(--z-border) !important; font-size: 11px !important; text-transform: uppercase !important; letter-spacing: 0.06em !important; }
  .swagger-ui table tbody tr td { border-bottom: 1px solid rgba(26,45,80,0.5) !important; color: var(--z-text) !important; }

  /* ── Try it out & Execute buttons ── */
  .swagger-ui .try-out__btn {
    background: rgba(0,212,255,0.08) !important;
    border: 1px solid rgba(0,212,255,0.2) !important;
    color: var(--z-cyan) !important;
    border-radius: 7px !important;
    font-family: 'Syne', sans-serif !important;
    font-size: 12px !important; font-weight: 600 !important;
    padding: 5px 14px !important;
    transition: all 0.2s !important;
  }

  .swagger-ui .try-out__btn:hover {
    background: rgba(0,212,255,0.15) !important;
    border-color: var(--z-cyan) !important;
  }

  .swagger-ui .btn.execute {
    background: linear-gradient(135deg, #0066ff, #00d4ff) !important;
    border: none !important; border-radius: 8px !important;
    color: white !important;
    font-family: 'Syne', sans-serif !important;
    font-size: 13px !important; font-weight: 700 !important;
    padding: 8px 22px !important;
    box-shadow: 0 4px 20px rgba(0,102,255,0.3) !important;
    transition: opacity 0.2s !important;
  }

  .swagger-ui .btn.execute:hover { opacity: 0.85 !important; }

  .swagger-ui .btn.btn-clear {
    background: transparent !important;
    border: 1px solid var(--z-border) !important;
    color: var(--z-muted) !important;
    border-radius: 8px !important;
    font-family: 'Syne', sans-serif !important;
  }

  .swagger-ui .btn.cancel {
    background: rgba(255,68,85,0.1) !important;
    border: 1px solid rgba(255,68,85,0.2) !important;
    color: var(--z-red) !important;
    border-radius: 8px !important;
  }

  .swagger-ui .btn { border-radius: 7px !important; }

  /* ── Textareas & inputs ── */
  .swagger-ui textarea, .swagger-ui input[type=text], .swagger-ui input[type=email],
  .swagger-ui input[type=file], .swagger-ui input[type=password], .swagger-ui select {
    background: rgba(0,0,0,0.4) !important;
    border: 1px solid var(--z-border) !important;
    border-radius: 8px !important;
    color: var(--z-text) !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 12px !important;
    padding: 8px 12px !important;
    transition: border-color 0.2s !important;
  }

  .swagger-ui textarea:focus, .swagger-ui input:focus {
    border-color: rgba(0,212,255,0.4) !important;
    outline: none !important;
    box-shadow: 0 0 0 3px rgba(0,212,255,0.06) !important;
  }

  /* ── Response section ── */
  .swagger-ui .responses-inner h4,
  .swagger-ui .responses-inner h5 { color: var(--z-muted) !important; font-size: 11px !important; text-transform: uppercase !important; letter-spacing: 0.06em !important; }

  .swagger-ui .response-col_status { color: var(--z-cyan) !important; font-family: 'JetBrains Mono', monospace !important; font-weight: 600 !important; }

  .swagger-ui .highlight-code,
  .swagger-ui .microlight {
    background: rgba(0,0,0,0.5) !important;
    border: 1px solid var(--z-border) !important;
    border-radius: 8px !important;
    padding: 12px !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 12px !important;
  }

  .swagger-ui .response-col_description__inner p { color: var(--z-muted) !important; }

  /* live response box */
  .swagger-ui .live-responses-table .response-col_status { color: var(--z-green) !important; }

  /* ── Curl / request URL boxes ── */
  .swagger-ui .curl-command,
  .swagger-ui .request-url { background: rgba(0,0,0,0.4) !important; border: 1px solid var(--z-border) !important; border-radius: 8px !important; }
  .swagger-ui .curl-command h4,
  .swagger-ui .request-url h4 { color: var(--z-muted) !important; font-size: 10px !important; text-transform: uppercase !important; letter-spacing: 0.06em !important; }

  /* ── Schemas section ── */
  .swagger-ui section.models {
    background: var(--z-card) !important;
    border: 1px solid var(--z-border) !important;
    border-radius: 12px !important;
    margin-top: 1.5rem !important;
    overflow: hidden !important;
  }

  .swagger-ui section.models h4 {
    font-family: 'Syne', sans-serif !important;
    font-size: 13px !important; font-weight: 700 !important;
    text-transform: uppercase !important; letter-spacing: 0.08em !important;
    color: var(--z-cyan) !important;
    padding: 12px 16px !important;
    border-bottom: 1px solid var(--z-border) !important;
    margin: 0 !important;
  }

  .swagger-ui .model-container { background: transparent !important; }
  .swagger-ui .model-box { background: rgba(0,0,0,0.2) !important; border: 1px solid var(--z-border) !important; border-radius: 8px !important; }
  .swagger-ui .model { color: var(--z-text) !important; }
  .swagger-ui .model-title { color: var(--z-cyan) !important; font-family: 'Syne', sans-serif !important; font-weight: 700 !important; }
  .swagger-ui .prop-type { color: #c084fc !important; font-family: 'JetBrains Mono', monospace !important; font-size: 11px !important; }
  .swagger-ui .prop-format { color: var(--z-amber) !important; font-size: 10px !important; }
  .swagger-ui table.model tr.property-row td { border-color: rgba(26,45,80,0.5) !important; }

  .swagger-ui .models-control { color: var(--z-cyan) !important; }

  /* ── Arrows / expand icons ── */
  .swagger-ui .arrow { fill: var(--z-cyan) !important; }
  .swagger-ui .model-toggle:after { background: var(--z-cyan) !important; }

  /* ── Links ── */
  .swagger-ui a { color: var(--z-cyan) !important; }
  .swagger-ui a:hover { color: white !important; }

  /* ── Labels / badges ── */
  .swagger-ui .parameter__in { color: var(--z-muted) !important; font-size: 10px !important; font-style: normal !important; }
  .swagger-ui .parameter__deprecated { color: var(--z-red) !important; }
  .swagger-ui .required { color: var(--z-red) !important; }

  /* ── Select / dropdown ── */
  .swagger-ui select { background-image: none !important; }

  /* ── Scrollbar ── */
  ::-webkit-scrollbar { width: 5px; height: 5px; }
  ::-webkit-scrollbar-track { background: transparent; }
  ::-webkit-scrollbar-thumb { background: var(--z-border); border-radius: 3px; }

  /* ── Response codes ── */
  .swagger-ui .response-col_status .response-undocumented { color: var(--z-muted) !important; }
  .swagger-ui table.responses-table thead td { color: var(--z-muted) !important; }

  /* ── Loading spinner ── */
  .swagger-ui .loading-container .loading::before { border-color: var(--z-cyan) transparent var(--z-cyan) transparent !important; }

  /* ── Content type selects ── */
  .swagger-ui .content-type { color: var(--z-muted) !important; font-size: 12px !important; }

  /* opblock section headers */
  .swagger-ui .opblock-section-header {
    background: rgba(0,0,0,0.2) !important;
    border-bottom: 1px solid var(--z-border) !important;
  }
  .swagger-ui .opblock-section-header h4 { color: var(--z-muted) !important; font-size: 11px !important; text-transform: uppercase !important; letter-spacing: 0.06em !important; }
  .swagger-ui .opblock-section-header label { color: var(--z-text) !important; }
"""


# ── Application factory ────────────────────────────────────────────────────────
def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_title,
        version=settings.app_version,
        description=(
            "Multi-agent task routing and memory engine for HR automation. "
            "Powered by LangGraph + OpenRouter-compatible LLM support."
        ),
        docs_url=None,       # disabled: dashboard/API explorer lives at /
        redoc_url=None,
        lifespan=lifespan,
    )

    # ── CORS ─────────────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Static Files ──────────────────────────────────────────────────────
    assets_path = Path(__file__).resolve().parent / "assets"
    if assets_path.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_path)), name="assets")

    # ── Global exception handler ──────────────────────────────────────────
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception on %s %s", request.method, request.url)
        return JSONResponse(
            status_code=500,
            content={
                "detail": (
                    "An internal error occurred. "
                    "Please try again or contact HR support."
                )
            },
        )

    # ── Routes ────────────────────────────────────────────────────────────
    app.include_router(router, prefix="/api")

    # ── Custom ZeloraTech Swagger UI ─────────────────────────────────────
    def zeloratech_swagger_ui() -> HTMLResponse:
        """Return the dark themed interactive API console."""
        html = get_swagger_ui_html(
            openapi_url="/openapi.json",
            title="ZeloraTech — HR Automation Engine",
            swagger_favicon_url="https://www.zeloratech.com/favicon.ico",
        )
        # Inject our ZeloraTech dark CSS right before </head>
        dark_style = f"<style>{ZELORATECH_SWAGGER_CSS}</style>"
        patched = html.body.decode().replace("</head>", dark_style + "</head>")
        return HTMLResponse(patched)

    # ── Root dashboard/API explorer ─────────────────────────────────────────
    PROJECT_ROOT = Path(__file__).resolve().parent

    @app.get("/", include_in_schema=False)
    async def home_page() -> HTMLResponse:
        """Serve the ZeloraTech dashboard at the root URL.

        The dashboard contains the live API Explorer, so the user only needs
        http://localhost:8000/.
        """
        dashboard_file = PROJECT_ROOT / "dashboard.html"
        if not dashboard_file.exists():
            return HTMLResponse("<h1>dashboard.html was not found.</h1>", status_code=404)
        return HTMLResponse(dashboard_file.read_text(encoding="utf-8"))

    @app.get("/dashboard", include_in_schema=False)
    async def dashboard_page() -> RedirectResponse:
        """Keep old dashboard links working, but use only the root page."""
        return RedirectResponse(url="/", status_code=307)

    @app.get("/docs", include_in_schema=False)
    async def custom_swagger_ui_docs() -> RedirectResponse:
        """Keep old docs links working, but use the dashboard API Explorer at /."""
        return RedirectResponse(url="/", status_code=307)

    # ── Health alias ─────────────────────────────────────────────────────
    @app.get("/health", include_in_schema=False)
    async def health_alias():
        return {"status": "ok", "version": settings.app_version}

    return app


app = create_app()
