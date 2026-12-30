import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .database import cache, database
from fastapi.exceptions import RequestValidationError
from .api import auth, agents, consents, privacy, web, runtime, protected
from .gateway.expiration import cleanup
from .api import oidc, security, audit, console


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings()
    app.state.settings = settings
    app.state.key = settings.jwt_secret.get_secret_value()
    app.state.engine = database(settings)
    app.state.redis = cache(settings)
    job = asyncio.create_task(cleanup(app.state.engine))
    try:
        yield
    finally:
        job.cancel()
        with suppress(asyncio.CancelledError):
            await job
        app.state.redis.close()
        app.state.engine.dispose()


app = FastAPI(title="ConsentGuard-X", version="0.11.0", lifespan=lifespan,
              swagger_ui_parameters={"validatorUrl": None})
app.include_router(auth.router)
app.include_router(agents.router)
app.include_router(consents.router)
app.include_router(privacy.router)
app.include_router(web.router)
app.include_router(runtime.router)
app.include_router(protected.router)
app.include_router(oidc.router)
app.include_router(security.router)
app.include_router(audit.router)
app.include_router(console.router)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail": "Invalid request fields"}, status_code=422)


@app.exception_handler(SQLAlchemyError)
@app.exception_handler(RedisError)
async def unavailable(request, exc):
    return JSONResponse({"detail": "Storage unavailable"}, status_code=503)


@app.middleware("http")
async def no_cache(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/health/live")
def live():
    return {"status": "alive"}


@app.get("/api/health/ready", responses={503: {"description": "Storage unavailable"}})
def ready(request: Request):
    try:
        with request.app.state.engine.connect() as conn:
            current = conn.scalar(text("SELECT version_num FROM alembic_version"))
        if current == "0004" and request.app.state.redis.ping():
            return {"status": "ready"}
    except (SQLAlchemyError, RedisError, OSError):
        pass
    return JSONResponse({"status": "unavailable"}, status_code=503)

