"""Local candidate extraction, media storage and revision validation."""
import base64
import hashlib
import re

from planner import NAME

ALIAS = re.compile(r"([\u4e00-\u9fff]{2,4})[（(]([A-Z][a-zA-Z'-]{1,30})[）)]")
SPEAKER = re.compile(r'(?:^|[。！？\s])([\u4e00-\u9fff]{2,3}?)(?=身穿|穿着|长着|留着|戴着|声音|嗓音|身披|说[：:“])')
DETAILS = {
    "face": re.compile(r"长着|留着|头发|短发|长发|眼睛|脸|身高|岁|\bhair\b|\beyes\b", re.I),
    "outfit": re.compile(r"穿着|身穿|戴着|身披|衣|裙|制服|\bwears?\b|\bwearing\b", re.I),
    "voice": re.compile(r"声音|嗓音|声线|沙哑|低沉|语气|\bvoice\b", re.I),
}
MIMES = {"image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff",
         "audio/wav": b"RIFF", "audio/mpeg": b"ID3"}


def candidates(text):
    found = {}
    truncated = False
    line = 1
    for match in re.finditer(r"[^\n]+|\n", text):
        raw = match[0]
        if raw == "\n":
            line += 1
            continue
        for start in range(0, len(raw), 2048):
            block = raw[start:start+2048]
            for part in re.split(r"(?<=[。！？;；])", block):
                aliases = dict(ALIAS.findall(part))
                names = set(NAME.findall(part)) | set(SPEAKER.findall(part)) | set(aliases)
                for name in sorted(names - {"旁白", "场景", "镜头", "时间", "地点", "人物", "Chapter"}):
                    if len(found) >= 200 and name not in found:
                        truncated = True
                        continue
                    item = found.setdefault(name, dict(name=name, aliases=[], evidence=[]))
                    alias = aliases.get(name)
                    if alias and alias not in item["aliases"]:
                        item["aliases"].append(alias)
                    if len(item["evidence"]) < 8 and line not in item["evidence"]:
                        item["evidence"].append(line)
                    if len(names) == 1:
                        for clause in re.split("[，,。；;]", part):
                            for key, pattern in DETAILS.items():
                                if pattern.search(clause):
                                    item.setdefault(key, clause.strip()[:120])
    return dict(items=list(found.values()), truncated=truncated)


def store_media(db, req):
    raw = base64.b64decode(req["bytes"], validate=True)
    mime = req["mime"]
    if mime == "audio/x-wav":
        mime = "audio/wav"
    if not 0 < len(raw) <= 12*1024*1024 or mime not in MIMES:
        raise ValueError("仅接受 12 MB 内的 PNG、JPEG、WAV、MP3")
    valid = raw.startswith(MIMES[mime])
    if mime == "audio/mpeg":
        valid |= len(raw) > 1 and raw[0] == 255 and raw[1] >= 224
    if not valid or (mime == "audio/wav" and raw[8:12] != b"WAVE"):
        raise ValueError("文件格式与内容不匹配")
    key = hashlib.sha256(raw).hexdigest()
    db.execute("INSERT OR IGNORE INTO media VALUES(?,?,?)", (key, mime, raw))
    return {"key": key}


def validate_cast(db, roles, episodes, draft):
    if not isinstance(roles, list) or len(roles) > 500:
        raise ValueError("每季最多 500 名角色")
    limits = {ep["id"]: len(draft["items"][i]["shots"]) if draft else 0
              for i, ep in enumerate(episodes)}
    ids = set()

    def check_id(value):
        if not re.fullmatch("[a-f0-9]{32}", value) or value in ids:
            raise ValueError("角色或造型编号无效或重复")
        ids.add(value)

    def string(value, length):
        if not isinstance(value, str) or len(value) > length:
            raise ValueError("角色信息长度或格式错误")
        value.encode("utf8")

    for role in roles:
        check_id(role["id"])
        string(role["name"], 80)
        if not role["name"].strip():
            raise ValueError("请填写角色名")
        string(role["aliases"], 500)
        if not isinstance(role["looks"], list) or not 1 <= len(role["looks"]) <= 200:
            raise ValueError("造型数量应为 1–200")
        versions = set()
        for look in role["looks"]:
            check_id(look["id"])
            versions.add(look["id"])
            for key in ("label", "face", "outfit", "voice"):
                string(look[key], 500)
            for key, kind in (("image","image"), ("sound","audio")):
                if look[key]:
                    row = db.execute("SELECT mime FROM media WHERE id=?", (look[key],)).fetchone()
                    if not row or not row[0].startswith(kind+"/"):
                        raise ValueError("素材引用失效，请重新选择")
                if look[key+"Scope"] not in ("none", "local", "approved"):
                    raise ValueError("素材权限无效")
        used = set()
        for ref in role["refs"]:
            episode, shot = ref["episode"], ref["shot"]
            if episode not in limits or type(shot) is not int or not 0 <= shot <= limits[episode]:
                raise ValueError("出场记录已过期，请重新绑定")
            if (episode, shot) in used or ref["look"] not in versions or type(ref["dirty"]) is not bool:
                raise ValueError("镜头绑定错误")
            used.add((episode, shot))
