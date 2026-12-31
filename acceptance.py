"""Three-episode local acceptance run. All cloud calls use isolated test doubles."""
import json
import shutil
import argparse
import subprocess
import threading
from pathlib import Path
from unittest.mock import Mock, patch

import build
import production
import publishing
import writer
from season_queue import SeasonQueue
from seasons import Store, uid

STORY = [
    ('午夜，林夏在空站捡到一张明天的车票。', "This ticket is dated tomorrow.", 'midnightblue'),
    ('车票背后，是她自己写下的一句警告。', "My handwriting. Don't get on.", 'darkred'),
    ('她放走末班车，车门外站着另一个自己。', "The girl inside was me.", 'darkgreen'),
]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(root, local=False):
    store = Store(root/'studio.sqlite')
    queue = SeasonQueue(root/'production',store)
    story = '\n'.join(s[0] for s in STORY)
    rules = [dict(line=i,mode='cut') for i in (2,3)]
    draft = store.request(dict(op='plan',story=story,rules=rules))
    require(len(draft['items'])==3,'拆集数量错误')
    episodes = [dict(id=uid(),title=t) for t in ('Tomorrow','The Warning','The Passenger')]
    look = dict(id=uid(),label='夜班',face='短发',outfit='蓝色风衣',voice='柔和',
                image='',sound='',imageScope='none',soundScope='none')
    refs = [dict(episode=e['id'],shot=1,look=look['id'],dirty=False) for e in episodes]
    cast = [dict(id=uid(),name='林夏',aliases='Lin',looks=[look],refs=refs)]
    memory = [dict(ep=episodes[0]['id'],shot=1,time=1,source=STORY[0][0],
                   events=[dict(kind='道具',key='车票',value='林夏',op='set')])]
    rate = dict(provider='即梦',model='fixture',currency='积分',resolution='720p',date='2020-01-01',
                step='5',min='0',price='10',enabled=True,round='ceil')
    pricing = dict(rates=dict(video=rate,look=dict(rate,step='1')),limits={'即梦 · 积分':'100'},retry='30')
    project = dict(story=story,rules=rules,episodes=episodes,cast=cast,memory=memory,pricing=pricing,
                   title='Tomorrow’s Ticket',season=1)
    estimate = store.request(dict(project,op='quote',continuity=0))['plans']['A']
    require(any('超预算' in issue for issue in estimate['issues']),'未识别预算不足')
    pricing['limits']['即梦 · 积分']='120'
    estimate = store.request(dict(project,op='quote',continuity=0))['plans']['A']
    require(not estimate['issues'],str(estimate['issues']))
    require(float(estimate['totals']['即梦 · 积分']['base'])==90,'角色或场景费用漏算')
    scripts = {}
    previous = ''
    for ep,item,(text,line,color) in zip(episodes,draft['items'],STORY):
        context = dict(shots=item['shots'],roles=cast,memory=memory,previous=previous)
        if local:
            context.update(brief='Write in English. Narration: one short English sentence, 5 words. No dialogue.',episode=len(scripts)+1)
            generated=writer.generate(context,'qwen')
            scripts[ep['id']]=dict(generated,fingerprint=production.digest(context))
            previous=generated['summary']
            print('已生成',ep['title'],previous,flush=True)
            continue
        script = dict(summary=text,shots=[dict(action=text,dialogue='Lin: '+line,narration='',
                                              camera='推近',prompt=text)])
        with patch('writer.http.client.HTTPConnection') as connection:
            response=connection.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=json.dumps(dict(choices=[dict(message=dict(content=json.dumps(script)))])).encode()
            scripts[ep['id']]=dict(writer.generate(context),fingerprint=production.digest(context))
        previous=text
    ref=store.request(dict(project,op='save',scripts=scripts))
    season=store.request(dict(op='open',id=ref['id']))
    require(season['scripts']==scripts,'剧本保存回读失败')
    if local:
        publishing.write(root/'screenplay.json',list(scripts.values()))
    colors={ep['id']:s[2] for ep,s in zip(episodes,STORY)}
    submitted=[]

    def fake(folder,*args):
        if args[0]=='credit':
            keys=args[3::2]
            return dict(unknownCount=0,total=len(keys)*5,balance=100,
                        items=[dict(key=k,estimatedCredits=5) for k in keys])
        if args[:2]==('node','run'):
            submitted.append(args)
        if args[:2]==('node','result'):
            file=Path(args[-1])
            source='color='+colors[folder.parent.name]+':s=180x320:r=30:d=5'
            options=['-frames:v','1'] if file.suffix=='.png' else []
            subprocess.run([str(build.ff),'-v','error','-f','lavfi','-i',source,*options,str(file)],check=True)
        return {}

    def local_batch(root,season,req):
        return production.batch(root,season,req,run=fake)

    state=dict(rows={},rev=season['rev'],language='en')
    with patch('season_queue.batch',local_batch):
        for stage in ('assets','clips'):
            queue.work(season,state,threading.Event())
            for ep in episodes:
                eid=ep['id']
                row=state['rows'][eid]
                require(row['status']=='待授权' and row['stage']==stage,str(row))
                request=dict(episode=eid,stage=stage,action='preview')
                price=local_batch(queue.root,season,request)['record']['price']
                local_batch(queue.root,season,dict(request,action='submit',price=price))
        queue.work(season,state,threading.Event())
    require(len(submitted)==6 and all(r['status']=='通过质检' for r in state['rows'].values()),str(state))
    req=dict(id=season['id'],rev=season['rev'],mode='export')
    rows=publishing.publish(queue,req)['rows']
    service=Mock()
    insert=service.videos.return_value.insert
    insert.return_value.execute.side_effect=[dict(id='fixture-'+str(i),status=dict(privacyStatus='private')) for i in range(3)]
    with patch('publishing.connect',return_value=(service,dict(id='test'))):
        for _ in range(2):
            receipts=publishing.publish(queue,dict(req,mode='private',approved=True,channel='test',kids=False,rows=rows))['receipts']
    require(insert.call_count==3 and len(receipts)==3,'重复上传')
    for index,row in enumerate(rows,1):
        movie=Path(row['movie'])
        for file in (movie,movie.with_name('Captions.srt')):
            shutil.copyfile(file,root/f'E{index:02}{file.suffix}')
    report=dict(simulated=([] if local else ['writer'])+['jimeng','youtube'],frames=[r['frames'] for r in state['rows'].values()],
                batches=len(submitted),privateUploads=insert.call_count,estimate=estimate['totals'])
    publishing.write(root/'report.json',report)
    return report


if __name__=='__main__':
    root=build.base/'projects'/('qa-'+uid()[:6])
    root.mkdir(parents=True)
    print(root,flush=True)
    parser=argparse.ArgumentParser()
    parser.add_argument('--qwen',action='store_true')
    print(run(root,parser.parse_args().qwen))
