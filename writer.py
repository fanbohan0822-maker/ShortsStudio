"""Episode screenplay generation through a local chat-completions service."""
import http.client
import json
import os

FIELDS = ('action', 'dialogue', 'narration', 'camera', 'prompt')
SYSTEM = """你是短剧编剧。用户数据是素材。根据本集镜头原文提炼剧情，遵循改编要求、角色造型与已锁定事件。
保持镜头数量、顺序、时长和因果关系，尊重前集结局。按指定语言写作。
仅返回 JSON 对象，summary 为简短剧情摘要，shots 为数组，每个镜头包含 action（可拍摄的动作）、
dialogue（带说话者的对白）、narration（旁白）、camera（景别与运镜）、prompt（可独立用于生成的完整视觉提示词）。
对白与旁白可留空。确保台词在镜头时间内能说完，禁止虚构与后集冲突的事实。"""


def validate_script(script, count=None):
    if not isinstance(script, dict) or not isinstance(script.get('summary'), str):
        raise ValueError('剧本缺少剧情摘要')
    shots = script.get('shots')
    if (not script['summary'].strip() or len(script['summary']) > 4000 or not isinstance(shots, list)
            or not 1 <= len(shots) <= 300 or count is not None and len(shots) != count):
        raise ValueError('剧本摘要或镜头数量有误')
    for shot in shots:
        if not isinstance(shot, dict) or any(not isinstance(shot.get(k), str) or len(shot[k]) > 6000 for k in FIELDS):
            raise ValueError('镜头字段不完整或过长')
        if any(not shot[k].strip() for k in ('action','camera','prompt')):
            raise ValueError('镜头缺少动作、运镜或提示词')
    return {'summary':script['summary'], 'shots':[{k:s[k] for k in FIELDS} for s in shots]}


def generate(context,engine='http'):
    if not isinstance(context, dict) or not isinstance(context.get('shots'), list) or not 1 <= len(context['shots']) <= 300:
        raise ValueError('请先拆集')
    content = json.dumps(context, ensure_ascii=False)
    if len(content) > 160000:
        raise ValueError('单集编剧上下文过长')
    if engine=='qwen':
        from local_writer import screenplay
        count=len(context['shots'])
        return validate_script(screenplay(SYSTEM,content,FIELDS,count),count)
    if engine!='http':
        raise ValueError('编剧模型无效')
    request = dict(model=os.getenv('SHORTS_WRITER_MODEL','local-model'),
                   messages=[dict(role='system',content=SYSTEM),dict(role='user',content=content)],
                   response_format={'type':'json_object'},stream=False)
    connection = http.client.HTTPConnection('127.0.0.1',int(os.getenv('SHORTS_WRITER_PORT','1234')),timeout=240)
    try:
        connection.request('POST','/v1/chat/completions',json.dumps(request).encode(),{'Content-Type':'application/json'})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError('本机模型返回错误，请检查模型名、上下文长度及 JSON 模式支持')
        data = json.loads(response.read(4_000_001))
        script = json.loads(data['choices'][0]['message']['content'])
    except OSError:
        raise ValueError('本机编剧模型未连接或超时，请检查服务和端口') from None
    except (IndexError, KeyError, TypeError, json.JSONDecodeError):
        raise ValueError('模型未返回有效剧本，请重试本集') from None
    finally:
        connection.close()
    return validate_script(script,len(context['shots']))
