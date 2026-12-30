"""Exercise ArcReel v1.2.0 with synthetic text only. Creates one local demo."""
import json
import os
import uuid
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def main():
    key = os.environ.get("ARCREEL_TOKEN", "")
    if not key:
        raise SystemExit("请先设置本机 ArcReel 的临时 ARCREEL_TOKEN")
    opener = build_opener(ProxyHandler({}), NoRedirect())
    name = "studio-" + uuid.uuid4().hex[:10]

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

    parts = ["雨夜，手机响了。\n来电显示是莉莉。\n", "她说：“别上车。”"]
    story = "".join(parts)
    print("创建本机测试项目", name)
    call("create_project", name=name, content_mode="drama")
    call("upload_source", filename="story.txt", content=story)
    window = call("read_source_window")["source_window"]
    if window["text"] != story:
        raise ValueError("原文不一致")
    cuts = [{"end": len(parts[0])}, {"end": len(story)}]
    batch = call("cut_episodes", revision=window["revision"], cuts=cuts)["source_cut"]
    saved = [call("get_episode_source", episode_id=i)["source"]["text"]
             for i in batch["episode_ids"]]
    if saved != parts or not batch["source_exhausted"]:
        raise ValueError("分集结果与输入不一致")
    print("两集逐字核对通过")


if __name__ == "__main__":
    main()
