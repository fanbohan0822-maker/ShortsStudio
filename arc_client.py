"""Local ArcReel 1.2.0 client."""
import json
import os
import uuid
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def connect(name):
    key = os.environ.get("ARCREEL_TOKEN", "")
    if not key:
        raise SystemExit("请先设置本机 ArcReel 的临时 ARCREEL_TOKEN")
    opener = build_opener(ProxyHandler({}), NoRedirect())


    def call(tool, **args):
        if tool != "create_project":
            args["project"] = name
        payload = dict(jsonrpc="2.0", method="tools/call", id=1,
                       params=dict(name=tool, arguments=args))
        req = Request("http://127.0.0.1:1241/mcp", json.dumps(payload).encode(), {
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
            "Authorization": "Bearer " + key,
        })
        with opener.open(req, timeout=60) as response:
            data = response.read().decode()
        events = [line[5:] for line in data.splitlines() if line.startswith("data:")]
        result = json.loads(events[-1] if events else data)["result"]
        body = result.get("structuredContent") or json.loads(result["content"][0]["text"])
        if "problem" in body:
            raise RuntimeError(tool, body["problem"].get("code"))
        return body

    return call, key
