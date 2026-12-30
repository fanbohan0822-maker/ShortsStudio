"""Local season snapshots and restartable source indexing."""
import json
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path
from planner import plan
from cast import candidates, store_media, validate_cast

PAGE = 16384


def uid():
    return uuid.uuid4().hex


def field(obj, key, limit, required=False):
    val = obj.get(key, "")
    if not isinstance(val, str) or len(val) > limit or (required and not val.strip()):
        raise ValueError(f"请检查 {key}，最多 {limit} 字")
    val.encode("utf8")
    return val


class Store:
    def __init__(self, path, limit=100):
        self.path = Path(path)
        self.limit = limit
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS media(id TEXT PRIMARY KEY, mime TEXT, body BLOB);
                CREATE TABLE IF NOT EXISTS sources(
                    id TEXT PRIMARY KEY, total INTEGER, done INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS pages(
                    source TEXT, n INTEGER, body TEXT, offsets TEXT, PRIMARY KEY(source,n));
                CREATE TABLE IF NOT EXISTS revisions(
                    id TEXT, rev INTEGER, source TEXT, data TEXT,
                    stamp TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(id,rev));
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def load(db, sid, rev=None):
        row = db.execute("""SELECT * FROM revisions WHERE id=? AND (? IS NULL OR rev=?)
                            ORDER BY rev DESC LIMIT 1""", (sid, rev, rev)).fetchone()
        if not row:
            raise ValueError("找不到该季或版本")
        return dict(json.loads(row["data"]), id=sid, rev=row["rev"], source=row["source"])

    def request(self, req):
        if not isinstance(req, dict):
            raise ValueError("请求格式错误")
        if req.get("op") == "plan":
            return plan(field(req, "story", 5000000), req.get("rules", []), self.limit)
        if req.get("op") == "candidates":
            return candidates(field(req, "story", 5000000))
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            op = req.get("op")
            if op == "media":
                return store_media(db, req)
            if op == "list":
                rows = db.execute("""SELECT r.* FROM revisions r JOIN
                    (SELECT id, MAX(rev) rev FROM revisions GROUP BY id) USING(id,rev)
                    ORDER BY r.rowid DESC""")
                items = []
                for row in rows:
                    d = json.loads(row["data"])
                    items.append(dict(id=row["id"], project=d["project"], title=d["title"], season=d["season"],
                                      count=len(d["episodes"]), archived=d["archived"]))
                return items
            if op == "save":
                return self.save(db, req)
            sid = field(req, "id", 32, True)
            data = self.load(db, sid)
            if op == "export":
                return dict(schema=1, id=sid, project=data["project"], season=data["season"],
                            title=data["title"], rev=data["rev"], episodes=data["episodes"])
            if op == "step":
                src = data["source"]
                if req.get("source") != src:
                    raise ValueError("原文已更改，请重新打开")
                done, total = db.execute("SELECT done,total FROM sources WHERE id=?", (src,)).fetchone()
                for n, body in db.execute("SELECT n,body FROM pages WHERE source=? AND n>=? ORDER BY n LIMIT 8",
                                          (src, done)).fetchall():
                    starts = [n*PAGE+i+1 for i, ch in enumerate(body) if ch == "\n"]
                    db.execute("UPDATE pages SET offsets=? WHERE source=? AND n=?",
                               (json.dumps(starts), src, n))
                    done += 1
                db.execute("UPDATE sources SET done=? WHERE id=?", (done, src))
                return dict(done=done, total=total)
            if op == "open":
                version = req.get("version")
                if version is not None:
                    data = self.load(db, sid, version)
                src = data["source"]
                data["story"] = "".join(r[0] for r in db.execute(
                    "SELECT body FROM pages WHERE source=? ORDER BY n", (src,)))
                if "rules" in data:
                    data["draft"] = plan(data["story"], data["rules"], self.limit)
                data["progress"] = dict(db.execute("SELECT done,total FROM sources WHERE id=?", (src,)).fetchone())
                data["history"] = [dict(r) for r in db.execute(
                    "SELECT rev,stamp FROM revisions WHERE id=? ORDER BY rev DESC", (sid,))]
                return data
            raise ValueError("未知操作")

    def save(self, db, req):
        sid = field(req, "id", 32)
        old = self.load(db, sid) if sid else None
        rev = old["rev"] if old else 0
        if rev != req.get("rev", 0):
            raise ValueError("另一窗口已保存更新，请保留当前修改并重新打开")
        parent = self.load(db, req["parent"]) if not old and req.get("parent") else None
        project = (old or parent or {}).get("project") or uid()
        sid = sid or uid()
        season = req.get("season")
        if type(season) is not int or not 1 <= season <= 999:
            raise ValueError("季号应为 1–999")
        for other, raw in db.execute("""SELECT id,data FROM revisions WHERE id<>? AND rowid IN
                (SELECT MAX(rowid) FROM revisions GROUP BY id)""", (sid,)):
            item = json.loads(raw)
            if item["project"] == project and item["season"] == season:
                raise ValueError("该项目已经有这一季")
        episodes = req.get("episodes", [])
        if not isinstance(episodes, list) or len(episodes) > self.limit:
            raise ValueError(f"每季最多 {self.limit} 集")
        clean = []
        ids = set()
        for ep in episodes:
            if not isinstance(ep, dict):
                raise ValueError("集信息有误")
            eid = field(ep, "id", 32) or uid()
            if uuid.UUID(hex=eid).hex != eid or eid in ids:
                raise ValueError("集标识错误或重复")
            ids.add(eid)
            clean.append(dict(id=eid, title=field(ep, "title", 120)))
        data = dict(project=project, title=field(req, "title", 120, True).strip(),
                    season=season, episodes=clean, archived=req.get("archived") is True,
                    brief=field(req, "brief", 20000), scope="local")
        src = old["source"] if old else None
        if "story" in req or not src:
            story = field(req, "story", 5000000)
            src = uid()
            db.execute("INSERT INTO sources(id,total) VALUES(?,?)", (src, (len(story)+PAGE-1)//PAGE))
            db.executemany("INSERT INTO pages(source,n,body) VALUES(?,?,?)",
                           ((src, i//PAGE, story[i:i+PAGE]) for i in range(0, len(story), PAGE)))
        if req.get("rules") is not None:
            if "story" not in req and old:
                story = "".join(row[0] for row in db.execute(
                    "SELECT body FROM pages WHERE source=? ORDER BY n", (src,)))
            draft = plan(story, req["rules"], self.limit)
            if len(clean) != len(draft["items"]):
                raise ValueError("目录与草案不一致，请重新拆集")
            data["rules"] = draft["rules"]
        if "cast" not in req and old and old.get("cast"):
            raise ValueError("请刷新工作台后再保存角色库")
        data["cast"] = req.get("cast", [])
        validate_cast(db, data["cast"], clean, draft if "rules" in data else None)
        db.execute("INSERT INTO revisions(id,rev,source,data) VALUES(?,?,?,?)",
                   (sid, rev+1, src, json.dumps(data, ensure_ascii=False)))
        return dict(id=sid, rev=rev+1)
