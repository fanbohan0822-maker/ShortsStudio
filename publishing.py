"""Season delivery using private uploads followed by a separate scheduling pass."""
import hashlib
import json
import sys
import threading
from pathlib import Path
from datetime import datetime, timezone

from season_queue import SeasonQueue

LOCK = threading.Lock()
BASE = Path(__file__).resolve().parent/'projects'
sys.path.append(str(BASE/'youtube_lib'))


def write(path, data):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    temp.replace(path)


def connect():
    try:
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError:
        raise ValueError('请安装 Google API 客户端依赖') from None
    token = BASE/'youtube-token.json'
    client = BASE/'youtube-client.json'
    if token.exists():
        credentials = Credentials.from_authorized_user_file(str(token))
    else:
        if not client.exists():
            raise ValueError('请将 Google 桌面应用 OAuth 文件放到 projects/youtube-client.json')
        flow = InstalledAppFlow.from_client_secrets_file(str(client),
            scopes=['https://www.googleapis.com/auth/youtube.force-ssl'])
        credentials = flow.run_local_server(port=0,timeout_seconds=180,authorization_prompt_message=None)
        write(token,json.loads(credentials.to_json()))
    service = build('youtube','v3',credentials=credentials,cache_discovery=False)
    channels = service.channels().list(part='snippet',mine=True).execute()['items']
    if len(channels)!=1:
        raise ValueError('请授权一个明确的 YouTube 频道')
    return service,dict(id=channels[0]['id'],name=channels[0]['snippet']['title'])


def future(value):
    dt = datetime.fromisoformat(value.replace('Z','+00:00'))
    if dt.tzinfo is None or dt<=datetime.now(timezone.utc):
        raise ValueError('请选择带时区的未来时间')
    return dt.astimezone(timezone.utc).isoformat().replace('+00:00','Z')


def manifest(season, state):
    if state.get('running') or state.get('rev')!=season['rev'] or not season['episodes']:
        raise ValueError('请先完成当前版本整季质检')
    rows=[]
    for n,ep in enumerate(season['episodes'],1):
        row=state['rows'].get(ep['id'],{})
        output=row.get('output')
        if (row.get('status')!='通过质检' or not output or not row.get('signature')
                or SeasonQueue.signature(output)!=row['signature']):
            raise ValueError(f'第 {n} 集需重新质检')
        prefix=f"S{season['season']:02}E{n:03} "
        title=(prefix+season['title']+' '+ep['title']).strip()[:100]
        if '<' in title or '>' in title:
            raise ValueError('标题不能包含尖括号')
        with open(output['movie'],'rb') as video:
            fingerprint=hashlib.file_digest(video,'sha256').hexdigest()
        rows.append(dict(title=title,movie=output['movie'],sha256=fingerprint))
    if len({r['sha256'] for r in rows})!=len(rows):
        raise ValueError('有多集成片完全相同，请核对')
    return rows


def deliver(folder, rows, req, service, media):
    channel=req['channel']
    target=future(req['time']) if req['mode']=='schedule' else None
    folder.mkdir(parents=True,exist_ok=True)
    receipts=[]
    for row in rows:
        path=folder/(row['sha256']+'.json')
        receipt=json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
        if receipt and not receipt.get('video'):
            raise ValueError(row['title']+' 上传结果待核对，请在 YouTube Studio 检查后再处理')
        if receipt and receipt['title']!=row['title']:
            raise ValueError('已上传的成片标题与本次不同，请核对')
        if receipt.get('time') and receipt['time']!=target:
            raise ValueError('该成片已安排定时发布，请到 YouTube Studio 核对')
        receipts.append((path,receipt,row))
    for path,receipt,row in receipts:
        if receipt: continue
        body=dict(snippet=dict(title=row['title'],description=req.get('description',''),categoryId='1'),
                  status=dict(privacyStatus='private',selfDeclaredMadeForKids=req['kids'],containsSyntheticMedia=True))
        upload=service.videos().insert(part='snippet,status',body=body,media_body=media(row['movie']),
                                       notifySubscribers=False)
        receipt.update(title=row['title'],channel=channel,state='上传待核对')
        write(path,receipt)
        result=upload.execute()
        if not result.get('id') or result.get('status',{}).get('privacyStatus')!='private':
            raise ValueError('私享上传回执异常，请核对频道')
        receipt.update(video=result['id'],state='已私享上传')
        write(path,receipt)
    if target:
        for path,receipt,row in receipts:
            if receipt.get('time')==target: continue
            if receipt['state']=='排期待核对':
                raise ValueError('请先在 YouTube Studio 核对排期')
            future(target)
            status=dict(privacyStatus='private',publishAt=target,containsSyntheticMedia=True,
                        selfDeclaredMadeForKids=req['kids'])
            receipt.update(state='排期待核对')
            write(path,receipt)
            response=service.videos().update(part='status',body=dict(id=receipt['video'],status=status)).execute()
            if future(response['status']['publishAt'])!=target:
                raise ValueError('平台排期时间不匹配')
            receipt.update(state='已定时',time=target)
            write(path,receipt)
    return [r for _,r,_ in receipts]


def publish(queue, req):
    with LOCK:
        try:
            mode=req['mode']
            if mode=='connect':
                return connect()[1]
            state=queue.request(dict(id=req['id'],action='status'))
            season=queue.store.request(dict(op='open',id=req['id']))
            if season['rev']!=req['rev'] or season['archived']:
                raise ValueError('请打开最新活动版本')
            rows=manifest(season,state)
            if mode=='export':
                return dict(rows=rows)
            if mode not in ('private','schedule') or req.get('approved') is not True or type(req.get('kids')) is not bool:
                raise ValueError('请确认频道、观众和交付方式')
            if rows!=req.get('rows'): raise ValueError('交付清单变化，请重新预览')
            service,channel=connect()
            if channel['id']!=req['channel']: raise ValueError('授权频道已变化')
            from googleapiclient.http import MediaFileUpload
            def media(path):
                return MediaFileUpload(path,mimetype='video/mp4',resumable=True,chunksize=8388608)
            return dict(receipts=deliver(queue.root/'youtube'/channel['id'],rows,req,service,media))
        except ValueError:
            raise
        except Exception:
            raise ValueError('YouTube 操作中断，已记录进度。请核对频道授权、配额与上传记录') from None
