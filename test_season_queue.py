import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from season_queue import SeasonQueue, quality
from test_finishing import sample


class QueueTests(unittest.TestCase):
    def test_decoded_movie_and_bad_subtitle(self):
        with tempfile.TemporaryDirectory() as tmp:
            result=sample(Path(tmp),'')
            script={'shots':[{'dialogue':'','narration':''}]}
            quality(result,90,script)
            with self.assertRaises(ValueError): quality(result,89,script)
            Path(result['subtitles']).write_text('wrong')
            with self.assertRaises(ValueError): quality(result,90,script)

    def test_isolate_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            season=dict(id='s',rev=4,episodes=[dict(id='a'),dict(id='b')])
            queue=SeasonQueue(Path(tmp),Mock(request=Mock(return_value=season)))
            output=Path(tmp)/'result'
            output.touch()
            calls=[]
            def advance(season,eid,index,row,language):
                calls.append(eid)
                if eid=='a': raise ValueError('缺少剧本')
                row['output']={'movie':str(output),'subtitles':str(output)}
                row.update(status='通过质检',signature=queue.signature(row['output']))
            state=dict(rows={},language='auto',rev=4)
            with patch.object(queue,'advance',side_effect=advance):
                queue.work(season,state,threading.Event())
                queue.work(season,state,threading.Event())
            self.assertEqual(calls,['a','b','a'])
            saved=queue.request(dict(action='status',id='s'))
            self.assertEqual(saved['rows']['a']['status'],'需处理')
            self.assertFalse(saved['running'])

    def test_submitted_task_only_polled(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue=SeasonQueue(Path(tmp),Mock())
            calls=[]
            def fake(root,season,req):
                calls.append(req['action'])
                return {'record':{'submitted':True}}
            with patch('season_queue.plan',return_value={}),patch('season_queue.batch',side_effect=fake):
                row={}
                queue.advance({'id':'s'},'a',0,row,'auto')
            self.assertEqual(calls,['preview','result'])
            self.assertEqual(row['status'],'等待取件')
