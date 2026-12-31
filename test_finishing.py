import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import build
from finishing import finish
from production import batch_folder, plan


def sample(root, words):
    rate=dict(provider='即梦',model='演示',resolution='720p')
    season=dict(id='sample',episodes=[dict(id='ep')],pricing=dict(rates=dict(video=rate,look=rate)),
                draft=dict(items=[dict(shots=[dict(frames=90)])]),scripts={'ep':dict(shots=[
                    dict(prompt='晴天',camera='固定',dialogue=words,narration='')])})
    folder=batch_folder(root/'sample'/'ep',plan(season,'ep'))/'output'/'clips'
    folder.mkdir(parents=True)
    subprocess.run([str(build.ff),'-v','error','-f','lavfi','-i','color=blue:s=90x160:r=30:d=3',
                    str(folder/'episode_S001.mp4')],check=True)
    return finish(root,season,'ep')


class FinishTest(unittest.TestCase):
    def test_silent_episode(self):
        with tempfile.TemporaryDirectory() as temp:
            result=sample(Path(temp),'')
            self.assertEqual(result['frames'],90)
            self.assertTrue(Path(result['movie']).is_file())
            self.assertEqual(Path(result['subtitles']).read_text(),'')
