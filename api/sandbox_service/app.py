"""HTTP interface of the sandbox process: `POST /run`, `POST /run-step`, and `GET /health`."""

import hmac
import os
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from pydantic_monty import Monty

from sandbox_service.key import service_key
from sandbox_service.runner import Finished, Limits, Snippets, run, run_step

MAX_TIMEOUT_SECONDS = 120
MAX_MEMORY_MB = 2048
WAIT_FOR_WORKER_SECONDS = 5.0


class Bounds(BaseModel):
    """Bounds of last resort; Dawkeep applies the admin's limits."""

    timeout_seconds: float = Field(gt=0, le=MAX_TIMEOUT_SECONDS)
    memory_mb: int = Field(gt=0, le=MAX_MEMORY_MB)
    output_chars: int = Field(gt=0, le=1_000_000)


class RunRequest(Bounds):
    code: str = Field(max_length=200_000)


class StepRequest(Bounds):
    """A workflow's Code step. Dawkeep limits the size of the data, and the memory limit what it costs a run."""

    definition: str = Field(max_length=1_000_000)
    call: str = Field(max_length=10_000)
    values: dict[str, str]
    """Names the call reads, set beside the code instead of written into it."""
    result_name: str
    max_result_bytes: int = Field(gt=0)


def _limits(body: Bounds) -> Limits:
    return Limits(body.timeout_seconds, body.memory_mb, body.output_chars)


@contextmanager
def free_interpreter() -> Generator[None]:
    try:
        yield
    except TimeoutError as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "every interpreter is busy") from error


def create_app() -> FastAPI:
    key = service_key()
    processes = int(os.environ.get("SANDBOX_PROCESSES") or 2)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        with Monty(
            min_processes=1,
            max_processes=processes,
            checkout_timeout=WAIT_FOR_WORKER_SECONDS,
            request_timeout=MAX_TIMEOUT_SECONDS + 10,
            max_checkouts_per_worker=1,
        ) as pool:
            app.state.pool = pool
            yield

    def admit(authorization: Annotated[str, Header()] = "") -> None:
        if not hmac.compare_digest(authorization.encode(), f"Bearer {key}".encode()):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED)

    app = FastAPI(title="Dawkeep sandbox", lifespan=lifespan, openapi_url=None)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/run", dependencies=[Depends(admit)])
    def run_code(body: RunRequest, request: Request) -> Finished:
        with free_interpreter():
            return run(request.app.state.pool, body.code, _limits(body))

    @app.post("/run-step", dependencies=[Depends(admit)])
    def run_step_code(body: StepRequest, request: Request) -> Finished:
        snippets = Snippets(body.definition, body.call, body.values, body.result_name)
        with free_interpreter():
            return run_step(request.app.state.pool, snippets, _limits(body), body.max_result_bytes)

    return app
