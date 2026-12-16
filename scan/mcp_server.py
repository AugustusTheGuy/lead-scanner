"""MCP stdio server over the lead scanner's local scoring tools.

Tools do not fetch the network and do not apply to jobs.
"""
import json
import sys

from .core import Lead, parse_pay, score
from .slack_digest import build_payload


def _send(msg_id, result):
    body = json.dumps({"jsonrpc": "2.0", "id": msg_id, "result": result}).encode()
    sys.stdout.buffer.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
    sys.stdout.buffer.flush()


TOOLS = {
    "tools": [
        {
            "name": "parse_pay",
            "description": "Parse a pay phrase into an amount and a kind. No network.",
            "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
        },
        {
            "name": "score_text",
            "description": "Score a title and body with the same heuristic as the CLI. No network.",
            "inputSchema": {
                "type": "object",
                "properties": {"title": {"type": "string"}, "body": {"type": "string"}},
                "required": ["title"],
            },
        },
        {
            "name": "slack_digest",
            "description": "Build a Slack digest from lead objects you pass in. Does not post.",
            "inputSchema": {"type": "object", "properties": {"leads": {"type": "array"}}, "required": ["leads"]},
        },
    ]
}


def _score(title, body):
    lead = Lead(source="mcp", id="mcp", url="", title=title or "", posted_utc=0, body=body or "")
    score(lead)
    return {"rank": lead.rank, "fit": lead.fit, "usd_per_hour": lead.usd_per_hour, "flags": list(lead.flags)}


def handle(msg):
    method = msg.get("method")
    msg_id = msg.get("id")
    if method == "initialize":
        _send(msg_id, {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}, "serverInfo": {"name": "lead-scanner", "version": "0.1.0"}})
        return
    if method == "tools/list":
        _send(msg_id, TOOLS)
        return
    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        if name == "parse_pay":
            usd, kind, shown = parse_pay(str(args.get("text") or ""))
            text = json.dumps({"usd": usd, "kind": kind, "shown": shown})
        elif name == "score_text":
            text = json.dumps(_score(str(args.get("title") or ""), str(args.get("body") or "")))
        elif name == "slack_digest":
            text = json.dumps(build_payload(args.get("leads") or []))
        else:
            _send(msg_id, {"content": [{"type": "text", "text": "unknown tool"}], "isError": True})
            return
        _send(msg_id, {"content": [{"type": "text", "text": text}]})
        return
    if msg_id is not None:
        _send(msg_id, {})


def serve():
    buf = b""
    while True:
        chunk = sys.stdin.buffer.read(1)
        if not chunk:
            return
        buf += chunk
        while b"\r\n\r\n" in buf:
            head, rest = buf.split(b"\r\n\r\n", 1)
            length = 0
            for line in head.decode("ascii", "replace").split("\r\n"):
                if line.lower().startswith("content-length:"):
                    length = int(line.split(":", 1)[1].strip())
            if len(rest) < length:
                buf = head + b"\r\n\r\n" + rest
                break
            raw, buf = rest[:length], rest[length:]
            try:
                handle(json.loads(raw.decode()))
            except json.JSONDecodeError:
                continue


if __name__ == "__main__":
    serve()
