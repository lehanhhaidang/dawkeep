"""The real sandbox process, reached in memory instead of over the network."""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from providers.sandbox.monty import MontySandbox
from sandbox_service.app import create_app

KEY = "sandbox-key-for-tests"


@contextmanager
def running_sandbox(monkeypatch) -> Generator[MontySandbox]:
    monkeypatch.setenv("SANDBOX_API_KEY", KEY)
    with TestClient(create_app()) as process:

        def forward(request: httpx.Request) -> httpx.Response:
            answer = process.post(request.url.path, content=request.content, headers=dict(request.headers))
            return httpx.Response(answer.status_code, content=answer.content)

        yield MontySandbox("http://sandbox:8090", KEY, Path("unused"), httpx.MockTransport(forward))
