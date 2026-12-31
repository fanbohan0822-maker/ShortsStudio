from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch

from publishing import deliver,future,publish
from season_queue import SeasonQueue


class DeliveryTest(unittest.TestCase):
    def test_schedule_resume(self):
        service=Mock()
        videos=service.videos.return_value
        videos.insert.return_value.execute.return_value=dict(id='video',status=dict(privacyStatus='private'))
        target='2099-01-01T08:00:00+08:00'
        self.assertEqual(future(target),'2099-01-01T00:00:00Z')
        videos.update.return_value.execute.return_value=dict(status=dict(publishAt=target))
        rows=[dict(sha256='a',title='Title',movie='fake')]
        req=dict(channel='channel',mode='private',kids=False)
        with tempfile.TemporaryDirectory() as temp:
            deliver(Path(temp),rows,req,service,Mock())
            videos.update.assert_not_called()
            req.update(mode='schedule',time=target)
            for _ in range(2):
                deliver(Path(temp),rows,req,service,Mock())
            videos.insert.assert_called_once()
            videos.update.assert_called_once()
            videos.insert.return_value.execute.side_effect=TimeoutError
            rows[0]['sha256']='b'
            with self.assertRaises(TimeoutError): deliver(Path(temp),rows,req,service,Mock())
            with self.assertRaises(ValueError): deliver(Path(temp),rows,req,service,Mock())
            self.assertEqual(videos.insert.call_count,2)

    @patch('publishing.connect')
    def test_export_without_account(self,connect):
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/'example'
            file.write_bytes(b'fixture')
            output=dict(movie=str(file),subtitles=str(file))
            queue=Mock()
            queue.request.return_value=dict(rev=1,rows={'e':dict(status='通过质检',output=output,
                signature=SeasonQueue.signature(output))})
            queue.store.request.return_value=dict(archived=False,rev=1,season=1,title='Demo',
                episodes=[dict(id='e',title='Start')])
            req=dict(id='s',rev=1,mode='export')
            self.assertEqual(publish(queue,req)['rows'][0]['title'],'S01E001 Demo Start')
            file.write_bytes(b'changed media')
            with self.assertRaises(ValueError): publish(queue,req)
            connect.assert_not_called()
