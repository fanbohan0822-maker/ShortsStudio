"""Deterministic local drafts. Offsets are zero-based Python character positions."""
import hashlib
import re
from dataclasses import dataclass

MAX_FRAMES = 2100
CHAPTER = re.compile(r"^(?:#{1,6}\s|第[零〇一二三四五六七八九十百千万两\d]+[章节回卷幕]|chapter\s+\w+)", re.I)
TURN = re.compile(r"然而|突然|没想到|这时|翌日|次日|与此同时|但|却|直到|忽然|\b(?:but|suddenly|later|meanwhile)\b", re.I)
CAUSE = re.compile(r"^(?:于是|因此|所以|因为|为了|结果|because\b|therefore\b|so\b)", re.I)
GOAL = re.compile(r"决定|寻找|必须|打算|想要|试图|为了|要去|希望|\b(?:must|wants?|needs?|tries)\b", re.I)
NAME = re.compile(r"(?:^|[。！？\s])([\u4e00-\u9fff]{1,4}?|[A-Z][a-z]{1,20})(?=[:：]|说道|回答|喊道|问道|低声|\s+(?:said|asked))")
BREAKS = re.compile(r'[。！？；!?;]+[”’」"]*|[.](?=\s|$)|[，,、]\s*|\s+')
WORDS = re.compile(r"[A-Za-z0-9]+(?:['’-][A-Za-z]+)*|[^\s]")


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()


def validate_frames(count):
    if count > MAX_FRAMES:
        raise ValueError(f"预计 {count} 帧，超过 70 秒上限，请拆分")
    if count <= 0:
        raise ValueError("镜头时长必须大于零")


def estimate(text):
    # Approx. 4 Han characters or 2.5 English words per second.
    units = 0
    for token in WORDS.findall(text):
        if token in "，。！？,.;!?、：；":
            units += 6
        elif token[0].isascii() and token[0].isalnum():
            units += 24
        else:
            units += 15
    return max(60, (units+1)//2)


@dataclass
class Analysis:
    event: str
    people: list
    goal: str = ""
    conflict: str = ""


def local_analysis(text):
    event = text.strip()[:90]
    return Analysis(event, NAME.findall(text), event if GOAL.search(text) else "",
                    event if TURN.search(text) else "")


def pieces(text):
    """Bound scan size even for punctuation-free manuscripts."""
    start = 0
    while start < len(text):
        window = text[start:start+160]
        if estimate(window) <= 360:
            end = len(window)
        else:
            ends = []
            for m in BREAKS.finditer(window):
                if estimate(window[:m.end()]) > 360:
                    break
                ends.append(m.end())
            end = ends[-1] if ends else 40
        yield start, start+end
        start += end


def controls(story, rules):
    if not isinstance(rules, list) or len(rules) > 5000:
        raise ValueError("段落设置最多 5000 条")
    by_line = {}
    for r in rules:
        if not isinstance(r, dict) or type(r.get("line")) is not int or r["line"] in by_line:
            raise ValueError("段落设置无效或重复")
        if r.get("mode") not in ("auto", "episode", "shot", "cut", "join"):
            raise ValueError("分集模式无效")
        by_line[r["line"]] = r
    clean = {}
    if by_line:
        for n, m in enumerate(re.finditer(r"[^\n]*(?:\n|$)", story), 1):
            if n not in by_line:
                continue
            text = m[0].rstrip("\n")
            r = by_line[n]
            if not text.strip():
                raise ValueError(f"第 {n} 行为空，请调整标记")
            lock = r.get("lock") is True
            if lock and r.get("original", text) != text:
                raise ValueError(f"第 {n} 行对白已锁定，请恢复原文或解除标记")
            clean[n] = dict(line=n, mode=r["mode"], lock=lock)
            if lock:
                clean[n]["original"] = text
        if len(clean) != len(rules):
            raise ValueError("标记超出原文，请移除失效标记")
    return clean


def plan(story, rules, limit=100, analyze=local_analysis):
    if not story.strip():
        raise ValueError("请先粘贴或导入故事")
    by_line = controls(story, rules)
    episodes, shots = [], []
    frames = 0
    chapter = "正文"
    paragraph = 0
    offset = 0
    remainder = None

    def finish():
        nonlocal frames, shots
        if not shots:
            return
        validate_frames(frames)
        facts = [analyze(s["text"]) for s in shots]
        events = [f.event for f in facts]
        goal = next((f.goal for f in facts if f.goal), "")
        conflict = next((f.conflict for f in facts if f.conflict), "")
        start, end = shots[0]["start"], shots[-1]["end"]
        episodes.append(dict(start=start, end=end, frames=frames, shots=shots,
                             key=fingerprint(story[start:end]), opening=events[0],
                             goal=goal or "原文未明确", conflict=conflict or "未识别明显冲突",
                             people=list(dict.fromkeys(p for f in facts for p in f.people)),
                             ending=events[-1]))
        frames, shots = 0, []

    for line, match in enumerate(re.finditer(r"[^\n]*(?:\n|$)", story), 1):
        raw = match[0].rstrip("\n")
        offset = match.start()
        if not raw.strip():
            continue
        paragraph += 1
        r = by_line.get(line, {})
        mode = r.get("mode", "auto")
        heading = CHAPTER.match(raw.strip())
        forced = mode in ("episode", "cut")
        join = mode == "join"
        if join and not shots:
            raise ValueError(f"第 {line} 行没有可合并的上一段，请取消合并或前一段的独立成集")
        if forced or (not join and (heading or (frames >= 1050 and TURN.match(raw.strip())))):
            finish()
        if heading:
            chapter = raw.strip()[:60]
        if len(episodes) >= limit:
            remainder = dict(start=offset, line=line, paragraph=paragraph)
            break
        whole = mode == "shot" or r.get("lock")
        spans = [(0, len(raw))] if whole else pieces(raw)
        for a, b in spans:
            text = raw[a:b]
            cost = estimate(text)
            if whole and cost <= MAX_FRAMES and not join and frames+cost > MAX_FRAMES:
                finish()
            if cost > MAX_FRAMES or (mode=="episode" or join) and frames+cost > MAX_FRAMES:
                pos = a if a else min(len(raw)//2, 160)
                raise ValueError(f"第 {line} 行锁定后超过 70 秒，请在该行约第 {max(1,pos)} 字处换行并调整标记")
            if frames+cost > MAX_FRAMES or (
                    mode == "auto" and frames >= 1650 and
                    not CAUSE.match(text.strip()) and a == 0):
                finish()
            if len(episodes) >= limit:
                remainder = dict(start=offset+a, line=line, paragraph=paragraph)
                break
            shots.append(dict(text=text, line=line, paragraph=paragraph, chapter=chapter,
                              start=offset+a, end=offset+b, frames=cost, locked=bool(r.get("lock")),
                              view="对白近景" if re.search('[“「":：]', text) else
                              "环境全景" if not shots or heading else
                              "反应特写" if TURN.search(text) else "动作中景"))
            frames += cost
        if remainder:
            break
        if mode == "episode":
            finish()
    finish()
    return dict(method="本地规则草案", rules=list(by_line.values()), items=episodes,
                remainder=remainder, total=sum(e["frames"] for e in episodes))
