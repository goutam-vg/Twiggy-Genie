"""Helpers for launching a real Uvicorn Streamable HTTP server in MCP tests."""

from contextlib import asynccontextmanager, contextmanager
import socket
import threading
import time

import httpx
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
import uvicorn

from app.core.config import Settings
from app.main import create_app


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def local_client(base_url: str) -> httpx.Client:
    """Create a synchronous httpx.Client for loopback test servers bypassing proxy env vars."""
    return httpx.Client(base_url=base_url, trust_env=False, timeout=15.0)


@contextmanager
def run_test_uvicorn(db, settings: Settings):
    """Run FastAPI + `/mcp` on a real local TCP port via Uvicorn for Streamable HTTP tests."""
    port = _find_free_port()
    scoped_settings = settings.model_copy(
        update={
            "mcp_issuer_url": f"http://127.0.0.1:{port}",
            "mcp_resource_server_url": f"http://127.0.0.1:{port}/mcp",
        }
    )
    app = create_app(db=db, settings=scoped_settings)
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 10.0
    ready = False
    with local_client(base_url) as client:
        while time.monotonic() < deadline:
            try:
                resp = client.get("/health", timeout=0.5)
                if resp.status_code == 200:
                    ready = True
                    break
            except httpx.HTTPError:
                time.sleep(0.05)

    if not ready:
        server.should_exit = True
        thread.join(timeout=2)
        raise RuntimeError("Timed out waiting for test Uvicorn server to start.")

    try:
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=5)


@asynccontextmanager
async def open_mcp_session(base_url: str, token: str):
    """Open an authenticated Streamable HTTP MCP ClientSession and initialize it."""
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(headers=headers, timeout=30.0, trust_env=False) as http_client:
        async with streamable_http_client(
            f"{base_url}/mcp",
            http_client=http_client,
        ) as (read_stream, write_stream, get_session_id):
            async with ClientSession(read_stream, write_stream) as session:
                init_result = await session.initialize()
                yield session, init_result, get_session_id
