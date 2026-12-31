"""Persistent season render queue. Provider submission stays in the per-batch approval flow."""
import json
import re
import subprocess
import threading
from pathlib import Path

import build
from finishing import dialogue_lines, finish
from production import LOCK, batch, batch_folder, plan


def quality(result, frames, script):
    movie = Path(result['movie'])
    cues = Path(result['subtitles']).read_text(encoding='utf8').strip()
    expected = [line for shot in script['shots'] for line in dialogue_lines(shot)]
    blocks = re.split(r'\n\s*\n', cues) if cues else []
    if len(blocks) != len(expected):
        raise ValueError('字幕条数与台词不符')
    last = 0
    for index, (block, line) in enumerate(zip(blocks, expected), 1):
        parts = block.splitlines()
        if len(parts) != 3 or parts[0] != str(index) or parts[2] != line:
            raise ValueError('字幕内容与剧本不符')
        match = re.fullmatch(r'(\d\d):(\d\d):(\d\d),(\d{3}) --> (\d\d):(\d\d):(\d\d),(\d{3})', parts[1])
        if not match:
            raise ValueError('字幕时间格式错误')
        def ms(h,m,s,f):
            return ((int(h)*60+int(m))*60+int(s))*1000+int(f)
        start,end = ms(*match.groups()[:4]),ms(*match.groups()[4:])
        if not last <= start < end <= round(frames*1000/30):
            raise ValueError('字幕越界或重叠')
        last=end
    args=[str(build.ff),'-hide_banner','-nostats','-xerror','-i',str(movie),'-map','0:v:0']
    if expected:
        args+=['-map','0:a:0']
    proc=subprocess.run(args+['-progress','pipe:1','-f','null','-'],capture_output=True,timeout=240)
    counts=re.findall(rb'^frame=(\d+)',proc.stdout,re.M)
    if (proc.returncode or not counts or int(counts[-1])!=frames or
            not re.search(rb'Video:[^\r\n]*1080x1920[^\r\n]*\b30 fps',proc.stderr)):
        raise ValueError('成片解码、画幅、帧率、总帧数或配音轨检查失败')


class SeasonQueue:
    def __init__(self, root, store):
        self.root=root
        self.store=store
        self.guard=threading.RLock()
        self.active={}

    @staticmethod
    def signature(output):
        stamps=[]
        for key in ('movie','subtitles'):
            path=Path(output[key])
            if not path.is_file(): return []
            stat=path.stat()
            stamps.append([stat.st_size,stat.st_mtime_ns])
        return stamps

    def path(self,sid):
        return self.root/sid/'queue.json'

    def save(self,sid,state):
        with self.guard:
            path=self.path(sid)
            path.parent.mkdir(parents=True,exist_ok=True)
            temp=path.with_suffix('.tmp')
            temp.write_text(json.dumps(state,ensure_ascii=False),encoding='utf8')
            temp.replace(path)

    def request(self, req):
        sid=req['id']
        season=self.store.request(dict(op='open',id=sid))
        action=req['action']
        with self.guard:
            path=self.path(season['id'])
            state=json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
            if action=='pause' and sid in self.active:
                self.active[sid].set()
            elif action=='start' and sid not in self.active:
                if season['rev']!=req['rev'] or not season['episodes'] or season['archived']:
                    raise ValueError('请打开已保存且含有分集的活动版本')
                language=req.get('language','auto')
                if language not in ('auto','en','zh'): raise ValueError('配音语言无效')
                if state.get('rev')!=season['rev'] or state.get('language')!=language:
                    state=dict(rev=season['rev'],language=language,rows={})
                for row in state['rows'].values(): row['attempts']=0
                state['message']='正在处理'
                self.save(sid,state)
                stop=self.active[sid]=threading.Event()
                threading.Thread(target=self.work,args=(season,state,stop),daemon=True).start()
            elif action not in ('status','pause','start'):
                raise ValueError('队列操作无效')
            # Snapshot may be returned while the worker is updating its private copy.
            saved=json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
            return dict(saved,running=sid in self.active)

    def advance(self,season,eid,index,row,language):
        nodes=plan(season,eid)
        folder=batch_folder(self.root/season['id']/eid,nodes)
        for stage in ('assets','clips'):
            if (folder/(stage+'.done')).exists(): continue
            request=dict(episode=eid,stage=stage,action='preview')
            record=batch(self.root,season,request)['record']
            row['stage']=stage
            if not record.get('submitted'):
                if not record.get('price'):
                    record=batch(self.root,season,dict(request,action='quote'))['record']
                row.update(status='待授权',total=record['total'],balance=record['balance'])
                return
            batch(self.root,season,dict(request,action='result'))
            if not (folder/(stage+'.done')).exists():
                row['status']='等待取件'
                return
        row['stage']='finish'
        if not row.get('output'):
            row['output']=finish(self.root,season,eid,language)
        frames=sum(s['frames'] for s in season['draft']['items'][index]['shots'])
        try:
            quality(row['output'],frames,season['scripts'][eid])
        except Exception:
            row.pop('output',None)
            raise
        row.update(status='通过质检',frames=frames,signature=self.signature(row['output']))

    def work(self,season,state,stop):
        sid=season['id']
        try:
            for cycle in range(60):
                pending=False
                for i,ep in enumerate(season['episodes']):
                    if stop.is_set(): break
                    row=state['rows'].setdefault(ep['id'],dict(number=i+1))
                    if row.get('status')=='通过质检' and row.get('signature')==self.signature(row['output']):
                        continue
                    if cycle and row.get('status') not in ('待授权','等待取件','准备重试'): continue
                    with LOCK:
                        current=self.store.request(dict(op='open',id=sid))
                        if current['rev']!=season['rev']: raise ValueError('项目版本已变化，请重新启动队列')
                        row.update(status='处理中')
                        self.save(sid,state)
                        try:
                            self.advance(season,ep['id'],i,row,state['language'])
                            row.pop('error',None)
                            row['attempts']=0
                        except (ValueError,OSError,subprocess.SubprocessError) as exc:
                            row['attempts']=row.get('attempts',0)+1
                            row['error']=str(exc)[:300]
                            row['status']='准备重试' if row['attempts']<2 and row.get('stage') in ('finish','assets','clips') else '需处理'
                    pending |= row['status'] in ('等待取件','准备重试')
                    self.save(sid,state)
                if not pending or stop.wait(10): break
            state['message']='已暂停' if stop.is_set() else '本轮结束'
        except Exception as exc:
            state['message']=str(exc)[:300]
        finally:
            with self.guard:
                self.save(sid,state)
                self.active.pop(sid,None)
