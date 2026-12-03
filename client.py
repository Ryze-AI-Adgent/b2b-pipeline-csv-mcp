"""Run a local MCP discovery and pipeline summary over stdio."""

import argparse
import asyncio
import json
from pathlib import Path
import sys

LEGACY = "2025-11-25"
MODERN = "2026-07-28"
PREFIX = "io.modelcontextprotocol/"
INFO = {"name": "b2b-pipeline-demo", "version": "0.1.0"}
SERVER = Path(__file__).with_name("server.py").resolve()


class Client:
    def __init__(self, process, protocol):
        self.process = process
        self.protocol = protocol
        self.identifier = 0

    async def write(self, message):
        line = json.dumps({"jsonrpc": "2.0", **message}) + "\n"
        self.process.stdin.write(line.encode("utf-8"))
        await self.process.stdin.drain()

    async def request(self, method, params=None):
        params = dict(params or {})
        if self.protocol == MODERN:
            params["_meta"] = {PREFIX + "protocolVersion": MODERN,
                               PREFIX + "clientInfo": INFO,
                               PREFIX + "clientCapabilities": {}}
        self.identifier += 1
        await self.write({"id": self.identifier, "method": method, "params": params})
        line = await asyncio.wait_for(self.process.stdout.readline(), 5)
        if not line:
            raise RuntimeError("The MCP server closed its output before responding.")
        message = json.loads(line.decode("utf-8"))
        if message.get("jsonrpc") != "2.0" or message.get("id") != self.identifier:
            raise RuntimeError("Received a mismatched JSON-RPC response.")
        if "error" in message:
            raise RuntimeError(message["error"]["message"])
        result = message["result"]
        if result.get("isError"):
            raise RuntimeError(result["content"][0]["text"])
        return result

    async def connect(self):
        if self.protocol == MODERN:
            result = await self.request("server/discover")
            if MODERN not in result["supportedVersions"]:
                raise RuntimeError("Server did not advertise the requested modern revision.")
            return "server/discover"
        result = await self.request("initialize", {
            "protocolVersion": LEGACY, "clientInfo": INFO, "capabilities": {},
        })
        if result["protocolVersion"] != LEGACY:
            raise RuntimeError("Unexpected protocol revision.")
        await self.write({"method": "notifications/initialized"})
        return "initialize"


async def run(csv, protocol, window):
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-B", str(SERVER), "--csv", str(csv.resolve()),
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
    )
    try:
        client = Client(process, protocol)
        first = await client.connect()
        listing = await client.request("tools/list")
        tools = [item["name"] for item in listing["tools"]]
        output = {"protocol": protocol, "discovery": first, "tools": tools}
        for name in ("pipeline_summary", "campaign_breakdown"):
            result = await client.request("tools/call", {
                "name": name, "arguments": {"lookback_days": window},
            })
            output[name] = result["structuredContent"]
        return output
    finally:
        if not process.stdin.is_closing():
            process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), 3)
        except TimeoutError:
            process.kill()
            await process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--protocol", choices=(MODERN, LEGACY), default=MODERN)
    parser.add_argument("--lookback-days", type=int, default=30)
    args = parser.parse_args()
    try:
        output = asyncio.run(run(args.csv, args.protocol, args.lookback_days))
    except (OSError, RuntimeError, ValueError, TimeoutError) as error:
        print(f"MCP client error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
