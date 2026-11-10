from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from . import models  # noqa: F401 - rejestracja modeli
from .config import settings
from .routers.admin import router as admin_router
from .routers.auth import router as auth_router
from .routers.core import router
from .routers.garmin_library import router as garmin_library_router
from .routers.internal import router as internal_router
from .routers.planner import router as planner_router
from .routers.social import router as social_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    from .migrate import run as migrate
    migrate()
    yield


# dokumentacja API tylko lokalnie - w chmurze nie zdradzamy mapy endpointow
app = FastAPI(title="Arete API", version="0.2.0", lifespan=lifespan,
              docs_url=None if settings.cookie_secure else "/docs",
              redoc_url=None, openapi_url=None if settings.cookie_secure else "/openapi.json")

# Bez CORS: przegladarka rozmawia z API pod tym samym adresem co strona
# (w chmurze load balancer kieruje /api/* do API, lokalnie Next.js przekazuje
# /api/* dalej). Inne strony nie dostana odpowiedzi z danymi.


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    h = response.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("Referrer-Policy", "no-referrer")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    h.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    # dane zdrowotne nie laduja w cache przegladarki ani posrednikow
    h.setdefault("Cache-Control", "no-store")
    if settings.cookie_secure:
        h.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    return response


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "arete-api"}


app.include_router(auth_router, prefix="/api")
app.include_router(admin_router, prefix="/api")
app.include_router(social_router, prefix="/api")
app.include_router(internal_router, prefix="/api")
app.include_router(planner_router, prefix="/api")
app.include_router(garmin_library_router, prefix="/api")
app.include_router(router, prefix="/api")

# GET /metrics - ruch HTTP i stan synchronizacji dla Prometheusa
from .observability import setup as setup_metrics  # noqa: E402

setup_metrics(app)
