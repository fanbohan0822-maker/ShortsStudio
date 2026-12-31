"""Prepare an isolated one-shot pilot and retrieve its formal image quote."""
import argparse
import json
from pathlib import Path

from production import batch
from seasons import Store, uid

ROOT=Path(__file__).resolve().parent/'projects'


def prepare():
    store=Store(ROOT/'studio.sqlite')
    episode=uid()
    look=dict(id=uid(),label='夜班',face='短黑发',outfit='蓝色风衣',voice='',
              image='',sound='',imageScope='none',soundScope='none')
    role=dict(id=uid(),name='林夏',aliases='',looks=[look],
              refs=[dict(episode=episode,shot=1,look=look['id'],dirty=False)])
    def rate(model,resolution):
        return dict(provider='即梦',model=model,resolution=resolution,currency='积分',
                    enabled=True,round='exact')
    story='午夜，林夏在空站捡到一张明天的车票。'
    script=dict(summary=story,fingerprint='0'*64,shots=[dict(action=story,dialogue='',
                narration='',camera='从车票缓慢推向手部',prompt='午夜的空站，穿蓝色风衣的短黑发女子拾起车票，冷蓝站台灯。')])
    result=store.request(dict(op='save',title='明日车票 · M14 样片',season=1,story=story,rules=[],
        episodes=[dict(id=episode,title='明日车票')],cast=[role],scripts={episode:script},
        pricing=dict(rates=dict(look=rate('seedream_5.0_flash','2K'),
                                 video=rate('Seedance_2.5_flash','720p')),limits={'即梦 · 积分':'40'})))
    return result['id']


def quote(sid):
    store=Store(ROOT/'studio.sqlite')
    season=store.request(dict(op='open',id=sid))
    if season['title']!='明日车票 · M14 样片' or len(season['episodes'])!=1:
        raise ValueError('请指定 M14 样片项目')
    episode=season['episodes'][0]['id']
    return batch(ROOT/'production',season,dict(episode=episode,stage='assets',action='quote'))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--project')
    args=parser.parse_args()
    sid=args.project or prepare()
    print(sid,flush=True)
    print(json.dumps(quote(sid),ensure_ascii=False))
