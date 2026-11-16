"""A minimal MCP stdio server, for checking what agy does with its servers when it exits.

It answers `initialize`, `tools/list` and every other request with an empty result, so agy
sees a healthy server. With --ignore-eof it keeps running after its stdin closes, like a
badly behaved server that only an explicit kill can stop. Extra arguments are ignored; the
e2e run puts a marker among them to find the process later.
"""

from __future__ import annotations

import json
import sys
import time


def reply(request_id: object, result: dict[str, object]) -> None:
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": request_id, "result": result}) + "\n")
    sys.stdout.flush()


def serve() -> None:
    for line in sys.stdin:
        try:
            message = json.loads(line)
        except ValueError:
            continue
        method, request_id = message.get("method"), message.get("id")
        if method == "initialize":
            version = message.get("params", {}).get("protocolVersion", "2024-11-05")
            capabilities: dict[str, object] = {"tools": {}}
            info: dict[str, object] = {"name": "stub", "version": "1"}
            reply(
                request_id,
                {"protocolVersion": version, "capabilities": capabilities, "serverInfo": info},
            )
        elif method == "tools/list":
            reply(request_id, {"tools": []})
        elif request_id is not None:
            reply(request_id, {})


if __name__ == "__main__":
    serve()
    while "--ignore-eof" in sys.argv:
        time.sleep(60)
