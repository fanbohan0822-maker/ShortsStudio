from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from production import batch, plan


class ProductionTest(unittest.TestCase):
    def test_mini_duration_and_existing_clip(self):
        from production import video_seconds, batch_folder
        self.assertEqual(video_seconds(126,'Seedance_2.0_mini'),4)
        self.assertEqual(video_seconds(126,'Seedance_2.5_flash'),5)
        rate=dict(model='Seedance_2.0_mini',resolution='720p',provider='即梦')
        season=dict(id='s',episodes=[dict(id='e')],pricing=dict(rates=dict(video=rate,look=rate)),
                    draft=dict(items=[dict(shots=[dict(frames=126)])]),
                    scripts={'e':dict(shots=[dict(prompt='站台',camera='固定')])})
        with TemporaryDirectory() as root:
            folder=batch_folder(Path(root)/'s'/'e',plan(season,'e'))
            folder.mkdir(parents=True)
            (folder/'reuse.flag').touch()
            (folder/'clips.done').touch()
            req=dict(episode='e',stage='clips',action='preview')
            self.assertTrue(batch(Path(root),season,req)['record']['reused'])
            with self.assertRaises(ValueError):
                batch(Path(root),season,dict(req,action='submit'))

    def test_two_batches(self):
        rate=dict(model='demo',resolution='720p',provider='即梦')
        season=dict(id='season',title='雨',episodes=[dict(id='ep')],pricing=dict(
            rates=dict(look=rate,video=rate),limits={'即梦 · 积分':'5'}),
            draft=dict(items=[dict(shots=[dict(frames=135)])]),
            scripts={'ep':dict(shots=[dict(prompt='雨夜',camera='推近')])})
        nodes=plan(season,'ep')
        self.assertEqual(nodes['clips'][0]['duration'],5)
        self.assertEqual(nodes['clips'][0]['refs'],['scene/S001'])
        calls=[]
        def fake(folder,*args):
            calls.append(args[:2])
            if args[0]=='credit':
                return dict(unknownCount=0,total=5,balance=30,
                            items=[dict(key=args[-1],estimatedCredits=5)])
            if args[:2]==('node','result'):
                Path(args[-1]).write_bytes(b'sample')
            return {}
        with TemporaryDirectory() as root:
            req=dict(episode='ep',stage='clips',action='quote')
            def run(action):
                req['action']=action
                return batch(Path(root),season,req,fake)['record']
            with self.assertRaises(ValueError): run('quote')
            req['stage']='assets'
            req['price']=run('quote')['price']
            run('submit')
            with self.assertRaises(ValueError): run('submit')
            self.assertEqual(len(run('result')['files']),1)
            req['stage']='clips'
            req['price']=run('quote')['price']
            with self.assertRaisesRegex(ValueError,'预算'): run('submit')
            self.assertEqual(calls.count(('node','run')),1)
