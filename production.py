"""Local episode production batches for Jimeng."""
import hashlib
import json
import math
import shutil
import subprocess
import threading
from pathlib import Path

LOCK = threading.Lock()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def batch_folder(parent, nodes):
    key = digest(nodes)
    original = parent/key
    return original if original.exists() else parent/key[:24]


def video_seconds(frames, model):
    if model == 'Seedance_2.0_mini':
        return max(4, math.floor(frames / 30 + 0.5))
    return math.ceil(frames / 30)


def reuse_station(source, target, nodes, first_clip=None):
    """Bind a confirmed same-scene batch to existing node keys and local assets."""
    binding = source/'.jimeng'/'config.json'
    if not binding.is_file() or not (source/'assets.done').exists():
        raise ValueError('原画布或参考图未就绪')
    if (target/'assets.json').exists() or (target/'clips.json').exists():
        raise ValueError('目标批次已有记录')
    (target/'.jimeng').mkdir(parents=True,exist_ok=True)
    shutil.copyfile(binding,target/'.jimeng'/'config.json')
    images = target/'output'/'assets'
    images.mkdir(parents=True,exist_ok=True)
    for node in nodes['assets']:
        name = node['key'].replace('/','_')+'.png'
        shutil.copyfile(source/'output'/'assets'/name,images/name)
    (target/'assets.done').touch()
    if first_clip:
        videos = target/'output'/'clips'
        videos.mkdir(exist_ok=True)
        shutil.copyfile(first_clip,videos/'episode_S001.mp4')
        (target/'clips.done').touch()
    (target/'reuse.flag').touch()


def plan(season, eid):
    episodes = season['episodes']
    index = next((i for i,e in enumerate(episodes) if e['id']==eid), None)
    script = season.get('scripts',{}).get(eid)
    if index is None or not script or not season.get('draft'):
        raise ValueError('请先生成并保存本集剧本')
    shots = season['draft']['items'][index]['shots']
    if len(shots)!=len(script['shots']):
        raise ValueError('分镜数量已变化，请更新 M7 剧本')
    rates = season.get('pricing',{}).get('rates',{})
    def node(kind,key,prompt,refs=(),duration=None):
        rate = rates.get('video' if kind=='video' else 'look',{})
        if rate.get('provider')!='即梦' or not rate.get('model') or not rate.get('resolution'):
            raise ValueError('请在模型服务中应用即梦图片模型到角色定稿、视频模型到视频 A，并保存')
        return dict(kind=kind,key=key,prompt=prompt,refs=list(refs),duration=duration,
                    model=rate['model'],resolution=rate['resolution'])
    images=[]
    links=[[] for _ in shots]
    for role in season.get('cast',[]):
        for look in role['looks']:
            refs=[r for r in role['refs'] if r['episode']==eid and r['look']==look['id']]
            if not refs: continue
            if any(r['dirty'] for r in refs): raise ValueError('请先确认本集角色绑定')
            key='cast/'+look['id']
            images.append(node('role',key,'，'.join([role['name'],look['label'],look['face'],look['outfit']])))
            for i,row in enumerate(links,1):
                if any(r['shot'] in (0,i) for r in refs): row.append(key)
    videos=[]
    for i,(shot,design) in enumerate(zip(shots,script['shots']),1):
        scene=f'scene/S{i:03}'
        images.append(node('scene',scene,'绘制此镜头的空场景，保留环境、空间关系和光线。'+design['prompt']))
        videos.append(node('video',f'episode/S{i:03}',design['prompt']+'\n运镜：'+design['camera'],
                           [scene,*links[i-1]],video_seconds(shot['frames'],rates.get('video',{}).get('model'))))
    return {'assets':images,'clips':videos}


def command(folder,*args):
    exe=shutil.which('jimeng-novel')
    if not exe: raise ValueError('未找到即梦 CLI')
    try:
        proc=subprocess.run([exe,*args,'-j'],cwd=folder,stdin=subprocess.DEVNULL,capture_output=True,
                            timeout=90,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),check=True)
        result=json.loads(proc.stdout)
        if result.get('error'): raise ValueError
        return result['data']
    except (OSError,subprocess.SubprocessError,ValueError,KeyError):
        raise ValueError('即梦操作未确认，请检查连接、模型参数与画布状态') from None


def batch(root, season, request, run=command):
    nodes=plan(season,request['episode'])
    stage=request['stage']
    if stage not in nodes: raise ValueError('阶段无效')
    rows=nodes[stage]
    folder=batch_folder(root/season['id']/request['episode'],nodes)
    folder.mkdir(parents=True,exist_ok=True)
    if (folder/'reuse.flag').exists():
        if stage=='assets' or (folder/'clips.done').exists():
            if request['action'] in ('submit','quote'):
                raise ValueError('已复用素材，跳过重复生成')
            return dict(keys=[row['key'] for row in rows],record=dict(reused=True,total=0))
        rows=[dict(row,key='e'+request['episode'][:12]+'/'+row['key'].split('/')[-1]) for row in rows]
    state=folder/(stage+'.json')
    record=json.loads(state.read_text(encoding='utf8')) if state.exists() else {}
    def save():
        temp=state.with_suffix('.tmp')
        temp.write_text(json.dumps(record,ensure_ascii=False),encoding='utf8')
        temp.replace(state)
    action=request['action']
    keys=[arg for row in rows for arg in ('--key',row['key'])]
    if action=='preview':
        return dict(keys=[r['key'] for r in rows],record=record)
    if action=='quote':
        if record.get('submitted'): raise ValueError('本批已提交，请查询结果')
        if stage=='clips' and not (folder/'assets.done').exists(): raise ValueError('请先生成并取回本集参考图')
        if not (folder/'.jimeng/config.json').exists():
            run(folder,'init','--title',season['title']+' · '+request['episode'][:8])
        for row in rows:
            path=folder/(row['key'].replace('/','_')+'.md')
            refs=[f'R{i}=node:{key}' for i,key in enumerate(row['refs'],1)]
            prompt=row['prompt']+' '+ ' '.join('{{R'+str(i)+'}}' for i in range(1,len(refs)+1))
            path.write_text(prompt,encoding='utf8')
            args=['node','create','--key',row['key'],'--type',row['kind'],'--model',row['model'],
                  '--prompt-file',str(path),'--param','ratio=9:16','--param','resolution='+row['resolution']]
            if row['duration']: args+=['--param','duration='+str(row['duration']),'--param','generateAudio=false']
            for ref in refs: args+=['--ref',ref]
            run(folder,*args)
    if action in ('quote','submit'):
        data=run(folder,'credit','estimate',*keys)
        items=data.get('items') or []
        if (data.get('unknownCount')!=0 or sorted(i.get('key','') for i in items)!=sorted(r['key'] for r in rows)
                or any(type(i.get('estimatedCredits')) not in (int,float) for i in items)
                or type(data.get('total')) not in (int,float) or type(data.get('balance')) not in (int,float)):
            raise ValueError('报价不完整，请核对画布')
        price=digest([[i.get(k) for k in ('key','nodeId','modelId','estimatedCredits')] for i in items]+[data['total']])
        if action=='quote':
            record=dict(price=price,total=data['total'],balance=data['balance'])
            save()
        else:
            if record.get('submitted') or request.get('price')!=price or record.get('price')!=price:
                raise ValueError('报价已变化或任务已提交，请核对')
            if data['total']>data['balance']: raise ValueError('余额不足')
            limit = season.get('pricing',{}).get('limits',{}).get('即梦 · 积分')
            if limit in (None,''): raise ValueError('请先在成本预估中保存即梦积分预算')
            reserved = 0
            for receipt in (root/season['id']).glob('*/*/*.json'):
                entry=json.loads(receipt.read_text(encoding='utf8'))
                if entry.get('submitted'): reserved += entry['total']
            if reserved+data['total']>float(limit): raise ValueError('加上已提交批次后超出整季积分预算')
            record['submitted']=True
            save()
            run(folder,'node','run',*keys,'--async')
    elif action=='result' and record.get('submitted'):
        out=folder/'output'/stage
        out.mkdir(parents=True,exist_ok=True)
        for row,original in zip(rows,nodes[stage]):
            path=out/(original['key'].replace('/','_')+('.mp4' if stage=='clips' else '.png'))
            if not path.is_file() or not path.stat().st_size:
                run(folder,'node','result','--key',row['key'],'--out',str(path))
        record['files']=[p.name for p in out.iterdir() if p.is_file() and p.stat().st_size]
        if len(record['files'])==len(rows): (folder/(stage+'.done')).touch()
        record['directory']=str(out)
        save()
    elif action not in ('quote','submit'):
        raise ValueError('请先取得报价并确认生成')
    return dict(keys=[r['key'] for r in rows],record=record)

