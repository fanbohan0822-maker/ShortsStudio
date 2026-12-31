"""Offline price estimates. No provider calls or payment credentials."""
import hashlib
from production import video_seconds
import json
import re
from datetime import date
from decimal import Decimal, ROUND_CEILING, localcontext

LABELS = {"video":"视频 A", "alternative":"视频 B", "text":"文字分析",
          "look":"角色定稿", "voice":"配音", "other":"其他"}
UNITS = {"video":"秒", "alternative":"秒", "text":"字", "look":"张", "voice":"秒", "other":"次"}
ZERO = Decimal(0)


def number(value, fallback=None):
    if value == "" or value is None:
        return fallback
    if not re.fullmatch(r"\d{1,9}(?:\.\d{1,6})?", str(value)):
        raise ValueError("金额和用量请填非负数字，最多 9 位整数和 6 位小数")
    return Decimal(str(value))


def fmt(value):
    return format(value, "f") if value is not None else None


def validate(config):
    if not isinstance(config, dict):
        raise ValueError("报价格式无效")
    if number(config.get("retry"), ZERO) > 1000:
        raise ValueError("重试预留最多 1000%")
    if not isinstance(config.get("limits",{}),dict):
        raise ValueError("预算格式无效")
    for value in config.get("limits",{}).values():
        number(value)
    rates = config.get("rates",{})
    if not isinstance(rates,dict):
        raise ValueError("费率格式无效")
    for kind, rate in rates.items():
        if kind not in LABELS or not isinstance(rate,dict):
            raise ValueError("计价项目无效")
        for key in ("provider","model","resolution","date"):
            if not isinstance(rate.get(key,""),str) or len(rate.get(key,"")) > 100:
                raise ValueError("报价说明最多 100 字")
        if rate.get("currency") not in ("积分","CNY","USD") or rate.get("round") not in ("ceil","exact"):
            raise ValueError("计费规则无效")
        if type(rate.get("enabled")) is not bool:
            raise ValueError("请选定要计费的项目")
        number(rate.get("price"))
        number(rate.get("min"))
        if number(rate.get("step"),Decimal(1)) <= 0:
            raise ValueError("计费单位必须大于零")
        if rate.get("date"):
            date.fromisoformat(rate["date"])


def wallet(rate):
    if rate["currency"]=="积分":
        return (rate["provider"].strip() or "未指定供应商")+" · 积分"
    return rate["currency"]


def cost(rate, amount):
    """Apply a minimum and a step per call, retaining sub-cent precision."""
    with localcontext() as ctx:
        ctx.prec=48
        units = max(number(rate.get("min"),ZERO),amount)/number(rate["step"])
        if rate["round"]=="ceil":
            units = units.to_integral_value(rounding=ROUND_CEILING)
        return (units*number(rate["price"])).quantize(Decimal("0.000001"),rounding=ROUND_CEILING)


def jobs(draft, cast, char_count, episodes, jimeng=False, model=None):
    yield "text",0,0,"原文分析",Decimal(char_count),0
    yield "other",0,0,"整季固定费用",Decimal(1),0
    indices = {ep["id"]:i for i,ep in enumerate(episodes,1)}
    for role in cast:
        for look in role["looks"]:
            refs=[indices[r["episode"]] for r in role["refs"] if r["look"]==look["id"]]
            if not refs:
                continue
            if jimeng:
                for ep in sorted(set(refs)):
                    yield "look",ep,0,role["name"]+" · "+look["label"],Decimal(1),refs.count(ep)-1
                continue
            existing=bool(look["image"] and look["imageScope"]=="approved")
            reuse=len(refs)-1+int(existing)
            yield "look",min(refs),0,role["name"]+" · "+look["label"],Decimal(not existing),reuse
    for ep,item in enumerate(draft.get("items",[]),1):
        for shot,part in enumerate(item["shots"],1):
            seconds=Decimal(part["frames"])/30
            if jimeng:
                yield "look",ep,shot,"场景参考图",Decimal(1),0
                seconds=Decimal(video_seconds(part['frames'],model))
            yield "video",ep,shot,"镜头生成",seconds,0
        yield "voice",ep,0,"整集配音",Decimal(item["frames"])/30,0


def estimate(config, draft, cast, chars, episodes, alternative=False, today=None, text_only=False):
    validate(config)
    today=today or date.today()
    rates=config.get("rates",{}).copy()
    if alternative:
        rates["video"]=rates["alternative"]
    retry=number(config.get("retry"),ZERO)/100
    issues=[]
    if text_only:
        rates={"text":rates.get("text", {"enabled":False})}
        if not chars or not rates["text"]["enabled"]:
            raise ValueError("请先输入原文并勾选文字分析")
    elif not draft.get("items"):
        issues.append("尚无分镜，仅估算已有项目")
    if draft.get("remainder"):
        issues.append("原文未全部排入本季，请核对范围")
    if not text_only and not rates.get("video",{}).get("enabled"):
        issues.append("未设置视频报价")
    if any(x.get("dirty") for r in cast for x in r["refs"]):
        issues.append("角色出场仍有待复核项")
    bad=set()
    for k,r in rates.items():
        if k=="alternative" or not r["enabled"]:
            continue
        missing=[label for key,label in (("provider","供应商"),("model","模型或项目名"),
                 ("step","计费单位"),("date","生效日"),("price","单价"))
                 if not str(r.get(key,"")).strip() or r.get(key) is None]
        if k=="video" and not r.get("resolution","").strip():
            missing.append("分辨率")
        if r.get("date") and date.fromisoformat(r["date"])>today:
            missing.append("尚未生效")
        if missing:
            bad.add(k)
            issues.append(("视频 B" if alternative and k=="video" else LABELS[k])+" 费用未知 · "+"、".join(missing))
    totals,by_ep,details={}, {}, []
    jimeng=rates.get("video",{}).get("provider")=="即梦"
    if jimeng and not rates.get("look",{}).get("enabled"):
        issues.append("即梦角色和场景参考图费用未知，请勾选角色定稿")
    for kind,ep,shot,label,quantity,reuse in jobs(draft,cast,chars,episodes,jimeng,rates.get('video',{}).get('model')):
        rate=rates.get(kind,{})
        if not rate.get("enabled"):
            continue
        bucket=wallet(rate)
        price=None if kind in bad else cost(rate,quantity) if quantity else ZERO
        saving=None if kind in bad else cost(rate,Decimal(1))*reuse
        summary=totals.setdefault(bucket,dict(base=ZERO,saved=ZERO,unknown=False))
        part=by_ep.setdefault(ep,{}).setdefault(bucket,dict(base=ZERO,unknown=False))
        if price is None:
            summary["unknown"]=part["unknown"]=True
        else:
            summary["base"]+=price
            summary["saved"]+=saving
            part["base"]+=price
        details.append(dict(ep=ep,shot=shot,label=label,kind=kind,wallet=bucket,
                            units=fmt(quantity.quantize(Decimal("0.001")))+UNITS[kind],
                            fee=fmt(price),saved=fmt(saving),reuse=reuse))
    result={}
    for bucket,s in totals.items():
        cap=number(config.get("limits",{}).get(bucket))
        reserve=(s["base"]*retry).quantize(Decimal("0.000001"),rounding=ROUND_CEILING)
        total=None if s["unknown"] else s["base"]+reserve
        gap=None if total is None or cap is None else cap-total
        if cap is None:
            issues.append(bucket+" 未填预算")
        elif gap is not None and gap<0:
            issues.append(bucket+" 超预算 "+fmt(-gap))
        result[bucket]=dict(base=fmt(s["base"]),saved=fmt(s["saved"]),reserve=fmt(reserve),
                            total=fmt(total),limit=fmt(cap),gap=fmt(gap))
    subtotals={ep:{k:None if v["unknown"] else fmt(v["base"]) for k,v in parts.items()}
               for ep,parts in by_ep.items()}
    return dict(totals=result,episodes=subtotals,details=details,issues=issues,
                status="暂停" if issues else "预算内",date=today.isoformat())


def quote(data, today=None):
    config=data["pricing"]
    if data.get("textOnly"):
        reports={"文字":estimate(config,{},[],len(data["story"]),[],today=today,text_only=True)}
    else:
        reports=season_reports(data,today)
    encoded=json.dumps([data,reports],sort_keys=True,ensure_ascii=False).encode()
    return dict(plans=reports,revision=hashlib.sha256(encoded).hexdigest())


def season_reports(data,today):
    config=data["pricing"]
    args=(config,data.get("draft") or {},data.get("cast",[]),len(data.get("story","")),data["episodes"])
    reports={"A":estimate(*args,today=today)}
    if config.get("rates",{}).get("alternative",{}).get("enabled"):
        reports["B"]=estimate(*args,alternative=True,today=today)
    for report in reports.values():
        if data.get("continuity"):
            report["issues"].append("跨集记忆仍有待核对记录")
            report["status"]="暂停"
    return reports


def preflight(current, revision, selected, authorized, task_state):
    """Fail closed. A successful dry run still has no submission side effects."""
    if current["revision"]!=revision or selected not in current["plans"]:
        raise ValueError("方案已变更，请重新估算")
    report=current["plans"][selected]
    if report["issues"]:
        raise ValueError("；".join(report["issues"]))
    if task_state!="new":
        raise ValueError("重复任务或费用状态未知")
    if authorized is not True:
        raise ValueError("尚未授权")
    return True
