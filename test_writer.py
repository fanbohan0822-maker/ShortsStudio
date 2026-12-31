import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from seasons import Store
from writer import generate, validate_script


class WriterTest(unittest.TestCase):
    @patch('local_writer.screenplay')
    def test_local_model_rejects_missing_shots(self, model):
        model.return_value=dict(summary='空站',shots=[])
        with self.assertRaisesRegex(ValueError,'数量'):
            generate({'shots':[{'text':'列车停下'}]},'qwen')
        model.assert_called_once()

    @patch('writer.http.client.HTTPConnection')
    def test_model_to_project(self, connect):
        shot = dict(action='打开信封', dialogue='', narration='', camera='推近', prompt='雨夜，手部特写')
        script = dict(summary='父亲读信', shots=[shot])
        response = connect.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({'choices':[{'message':{'content':json.dumps(script)}}]}).encode()
        result = generate({'shots':[{'text':'父亲打开信封'}]})
        self.assertEqual(result, script)
        ep = uuid4().hex
        with tempfile.TemporaryDirectory() as folder:
            call = Store(Path(folder)/'project.db').request
            ref = call(dict(op='save',title='演示',season=1,episodes=[dict(id=ep,title='来信')],
                            scripts={ep:dict(result,fingerprint='0'*64)}))
            self.assertEqual(call(dict(op='open',id=ref['id']))['scripts'][ep]['shots'],[shot])
            self.assertNotIn('scripts',call(dict(op='export',id=ref['id'])))
        with self.assertRaises(ValueError):
            validate_script(script,2)

