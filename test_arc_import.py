import tempfile
import unittest
from pathlib import Path

from arc_import import plan


class ImportTest(unittest.TestCase):
    def test_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('a.mp4', 'b.png', 'voice.wav', 'music.wav'):
                (root / name).write_bytes(name.encode())
            (root / 'shots.txt').write_text('a.mp4|3|100|-\nb.png|2|110|out\n')
            (root / 'audio.txt').write_text('voice.wav|0|7\nmusic.wav|1|-3\n')
            files, ops = plan(root)
            self.assertEqual(ops[0]['material_id'], files['b.png'])
            self.assertEqual(ops[0]['duration'], 2)
            self.assertEqual(ops[1]['trim']['source_out'], 3)
            self.assertEqual(ops[2]['volume'], 1)
            self.assertEqual(ops[3]['volume'], 0.3162)
            (root / 'shots.txt').write_text('../a.mp4|3|100|-\n')
            with self.assertRaises(ValueError):
                plan(root)
