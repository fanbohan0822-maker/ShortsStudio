"""Read-only model discovery. No prompts, task submission or credential storage."""
import json
import re
import shutil
import subprocess
from typing import Protocol


class Provider(Protocol):
    def catalog(self) -> dict: ...
    def describe(self, key: str) -> dict: ...


def cli(*args):
    path = shutil.which("jimeng-novel")
    if not path:
        raise ValueError("未找到 jimeng-novel，请安装后重新启动工作台")
    try:
        result = subprocess.run([path, *args, "-j"], stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=15, check=True,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        response = json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        raise ValueError("即梦查询超时，请稍后重试") from None
    except (OSError, subprocess.CalledProcessError, ValueError):
        raise ValueError("即梦查询失败，请检查登录、网络和 CLI 版本") from None
    if not isinstance(response, dict) or response.get("error"):
        raise ValueError("即梦返回异常")
    if args == ("status",):
        return response
    if not isinstance(response.get("data"), dict):
        raise ValueError("即梦数据格式异常")
    return response["data"]


def valid_key(key):
    return isinstance(key, str) and re.fullmatch(r"[\w][\w.:/-]{0,99}", key)


def strings(value):
    return [s for s in value if isinstance(s, str) and len(s) <= 100] if isinstance(value, list) else []


class Jimeng:
    def __init__(self, run=cli):
        self.run = run

    def catalog(self):
        login = self.run("status").get("logged_in")
        if type(login) is not bool:
            raise ValueError("无法确认即梦登录状态")
        out = dict(connected=login, models=[], balance=None, warnings=[])
        if not login:
            return out
        for kind, label in (("video", "视频"), ("image", "图片")):
            try:
                rows = self.run("model", "list", "--type", kind).get("models")
                if not isinstance(rows, list):
                    raise ValueError
                for row in rows:
                    if isinstance(row, dict) and valid_key(row.get("key")):
                        name = row.get("name")
                        out["models"].append(dict(kind=kind, key=row["key"],
                                                  name=name[:100] if isinstance(name, str) else row["key"]))
                    else:
                        out["warnings"].append(label+"模型数据不完整")
            except ValueError:
                out["warnings"].append(label+"目录查询失败")
        try:
            balance = self.run("credit", "get").get("balance")
            if type(balance) is int:
                out["balance"] = balance
        except ValueError:
            out["warnings"].append("余额查询失败")
        return out

    def describe(self, key):
        if not valid_key(key):
            raise ValueError("模型标识无效")
        data = self.run("model", "describe", "--model-id", key)
        if data.get("type") not in ("video", "image"):
            raise ValueError("暂不支持该模型类型")
        limits = data.get("durations")
        hint = data.get("priceHint")
        result = dict(key=key, kind=data["type"], ratios=strings(data.get("ratios")),
                      resolutions=strings(data.get("resolutions")), duration={}, hint=None)
        if isinstance(limits, dict):
            result["duration"] = {k:limits[k] for k in ("min","max","step")
                                  if type(limits.get(k)) is int and limits[k] > 0}
        if (isinstance(hint, dict) and type(hint.get("credits")) is int and hint["credits"] >= 0
                and type(hint.get("billedAmount")) is int and hint["billedAmount"] > 0
                and hint.get("billedUnit") in ("second","image")
                and isinstance(hint.get("resolution",""), str)):
            result["hint"] = {k:hint.get(k,"") for k in ("credits","billedAmount","billedUnit","resolution")}
        return result


PROVIDERS: dict[str, Provider] = {"jimeng": Jimeng()}


def discover(request):
    provider = PROVIDERS.get(request.get("provider"))
    if not provider:
        raise ValueError("未配置该供应商")
    if request.get("op") == "catalog":
        return provider.catalog()
    if request.get("op") == "describe":
        return provider.describe(request.get("key"))
    raise ValueError("仅支持查询目录与模型参数")
