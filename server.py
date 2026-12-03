"""Serve two read-only MCP tools from one explicitly selected local CSV."""

import argparse
import csv
import json
from pathlib import Path
import sys
import time

from pipeline import Pipeline

NAME = "ryze-b2b-pipeline-csv-mcp"
VERSION = "0.1.0"
LEGACY = "2025-11-25"
MODERN = "2026-07-28"
PREFIX = "io.modelcontextprotocol/"
INFO = {"name": NAME, "version": VERSION}
CAPABILITIES = {"tools": {}}
MAX_MESSAGE = 65_536
INPUT_SCHEMA = {
    "type": "object",
    "properties": {"lookback_days": {"type": "integer", "minimum": 1, "maximum": 365}},
    "required": ["lookback_days"],
    "additionalProperties": False,
}
DESCRIPTIONS = {
    "campaign_breakdown": "Summarize by campaign. Campaign rows overlap and must not be added.",
    "pipeline_summary": "Summarize unique open and won opportunities with qualifying ad touches.",
}
TOOL_DEFINITIONS = [
    {"name": key, "description": description, "inputSchema": INPUT_SCHEMA,
     "annotations": {"readOnlyHint": True, "openWorldHint": False}}
    for key, description in DESCRIPTIONS.items()
]


class RpcError(Exception):
    def __init__(self, code, message, data=None):
        self.payload = {"code": code, "message": message}
        if data is not None:
            self.payload["data"] = data


def tool_error(message):
    return {"content": [{"type": "text", "text": message}], "isError": True}


class Server:
    def __init__(self, pipeline):
        self.pipeline = pipeline
        self.legacy_phase = "new"
        self.last_refill = time.monotonic()
        self.tokens = 30

    def tool_call(self, params):
        name = params.get("name")
        arguments = params.get("arguments", {})
        if not isinstance(name, str) or name not in DESCRIPTIONS or not isinstance(arguments, dict):
            raise RpcError(-32602, "Unknown tool or invalid call parameters")
        if set(arguments) != {"lookback_days"}:
            return tool_error("Provide exactly one argument, lookback_days.")
        lookback = arguments["lookback_days"]
        if type(lookback) is not int or not 1 <= lookback <= 365:
            return tool_error("lookback_days must be an integer from 1 to 365.")
        now = time.monotonic()
        self.tokens = min(30, self.tokens + (now - self.last_refill) * 2)
        self.last_refill = now
        if self.tokens < 1:
            return tool_error("Tool call limit reached. Retry after a short pause.")
        self.tokens -= 1
        portfolio, campaigns = self.pipeline.summarize(lookback)
        if name == "pipeline_summary":
            output = {"lookback_days": lookback, **portfolio}
        else:
            output = {"lookback_days": lookback, "additive_across_campaigns": False,
                      "campaigns": campaigns}
        return {
            "content": [{"type": "text", "text": json.dumps(output, allow_nan=False)}],
            "structuredContent": output,
        }

    def dispatch(self, method, params):
        meta = params.get("_meta", {})
        if not isinstance(meta, dict):
            raise RpcError(-32602, "_meta must be an object")
        version_key = PREFIX + "protocolVersion"
        modern = method == "server/discover" or version_key in meta
        if modern:
            version = meta.get(version_key)
            if not isinstance(version, str) or not isinstance(meta.get(PREFIX + "clientCapabilities"), dict):
                raise RpcError(-32602, "Missing or malformed MCP protocol version or capabilities")
            if version != MODERN:
                raise RpcError(-32022, "Unsupported protocol version",
                               {"supported": [MODERN, LEGACY], "requested": version})
            if method == "server/discover":
                return self.modern_result({"supportedVersions": [MODERN, LEGACY],
                                           "capabilities": CAPABILITIES})
        elif method == "initialize":
            if self.legacy_phase != "new":
                raise RpcError(-32600, "Session has already initialized")
            info = params.get("clientInfo")
            if (not isinstance(params.get("protocolVersion"), str)
                    or not isinstance(params.get("capabilities"), dict)
                    or not isinstance(info, dict)
                    or not all(isinstance(info.get(key), str) for key in ("name", "version"))):
                raise RpcError(-32602, "Invalid initialize parameters")
            self.legacy_phase = "initializing"
            return {"protocolVersion": LEGACY, "capabilities": CAPABILITIES, "serverInfo": INFO}
        elif self.legacy_phase != "ready" and method != "ping":
            raise RpcError(-32600, "Initialize this session or supply modern request metadata")

        if method == "tools/list":
            if "cursor" in params:
                raise RpcError(-32602, "This server does not issue pagination cursors")
            result = {"tools": TOOL_DEFINITIONS}
        elif method == "tools/call":
            result = self.tool_call(params)
        elif method == "ping":
            result = {}
        else:
            raise RpcError(-32601, "Method not found")
        return self.modern_result(result) if modern else result

    @staticmethod
    def modern_result(result):
        return {"resultType": "complete", **result, "_meta": {PREFIX + "serverInfo": INFO}}

    def handle(self, request):
        if (not isinstance(request, dict) or request.get("jsonrpc") != "2.0"
                or not isinstance(request.get("method"), str)):
            return response(None, error={"code": -32600, "message": "Invalid Request"})
        method = request["method"]
        if "id" not in request:
            if method == "notifications/initialized" and self.legacy_phase == "initializing":
                self.legacy_phase = "ready"
            return None
        identifier = request["id"]
        if type(identifier) not in (str, int):
            return response(None, error={"code": -32600, "message": "Invalid request ID"})
        params = request.get("params", {})
        try:
            if not isinstance(params, dict):
                raise RpcError(-32602, "params must be an object")
            return response(identifier, result=self.dispatch(method, params))
        except RpcError as error:
            return response(identifier, error=error.payload)


def response(identifier, **body):
    return {"jsonrpc": "2.0", "id": identifier, **body}


def send(message):
    if message is not None:
        print(json.dumps(message, ensure_ascii=True, allow_nan=False), flush=True)


def invalid_json_value(_):
    raise ValueError("Nonstandard JSON value")


def serve(server):
    while line := sys.stdin.buffer.readline(MAX_MESSAGE + 1):
        if len(line) > MAX_MESSAGE:
            print("JSON-RPC frame exceeds 64 KiB", file=sys.stderr)
            return 1
        try:
            request = json.loads(line.decode("utf-8"), parse_constant=invalid_json_value)
        except (UnicodeError, ValueError, RecursionError):
            send(response(None, error={"code": -32700, "message": "Parse error"}))
            continue
        send(server.handle(request))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, type=Path)
    args = parser.parse_args()
    try:
        pipeline = Pipeline(args.csv)
    except (OSError, UnicodeError, csv.Error, ValueError) as error:
        print(f"CSV input error: {error}", file=sys.stderr)
        return 2
    return serve(Server(pipeline))


if __name__ == "__main__":
    sys.exit(main())
