"""Private reads must start without loading the data service in each child."""

import asyncio
import sys
from pathlib import Path

import pytest
from qopenbb_data.modeling.monitor import transport


def test_isolated_worker(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PYTHONPATH", raising=False)
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:1")
    monkeypatch.setenv("no_proxy", "")
    spawn = asyncio.create_subprocess_exec
    commands = []
    requests = []

    async def record(*args, **kwargs):
        commands.append(args)
        return await spawn(*args, **kwargs)

    async def respond(reader, writer):
        request = await reader.readuntil(b"\r\n\r\n")
        requests.append(request.splitlines()[0])
        if request.startswith(b"GET /redirect"):
            status = b"302 Found\r\nLocation: /private"
        elif request.startswith(b"GET /retry"):
            status = b"429 Too Many Requests\r\nRetry-After: 60"
        else:
            status = b"200 OK"
        writer.write(b"HTTP/1.1 " + status + b"\r\nContent-Length: 2\r\n\r\n{}")
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    async def run():
        async with await asyncio.start_server(respond, "127.0.0.1", 0) as server:
            origin = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
            assert await transport._fetch(origin + "/read", {"query": "A B"}) == b"{}"
            with pytest.raises(transport.ReadError, match="upstream"):
                await transport._fetch(origin + "/redirect", {})
            with pytest.raises(transport.ReadError, match="throttling") as error:
                await transport._fetch(origin + "/retry", {})
            assert error.value.retry_at is not None

    monkeypatch.setattr(asyncio, "create_subprocess_exec", record)
    asyncio.run(run())
    worker = Path(transport.__file__).with_name("http_worker.py")
    assert commands == [(sys.executable, "-I", "-S", str(worker))] * 3
    assert requests == [
        b"GET /read?query=A+B HTTP/1.1",
        b"GET /redirect? HTTP/1.1",
        b"GET /retry? HTTP/1.1",
    ]
