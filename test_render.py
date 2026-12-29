"""Run from the repository root with python -X utf8 -m unittest -v."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import build


class RenderTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="shorts studio ")
        self.addCleanup(directory.cleanup)
        self.episode = Path(directory.name)
        self.write("shots.txt", "still.png|0.5|110|out\nclip.mp4|0.5|100|in\n")
        self.write("audio.txt", "sound.wav|0.1|-3\n")
        self.write("lines.txt", "0.1|0.8|Hello/Studio\n")

    def write(self, name, content):
        (self.episode / name).write_text(content, encoding="utf-8")

    def render(self):
        return subprocess.run(
            [sys.executable, "-X", "utf8", str(build.base / "build.py"), str(self.episode)],
            capture_output=True, encoding="utf-8", errors="replace", timeout=60
        )

    def test_missing_inputs(self):
        result = self.render()
        self.assertNotEqual(result.returncode, 0)
        for name in ("still.png", "clip.mp4", "sound.wav"):
            self.assertIn(name, result.stdout)
        self.assertFalse((self.episode / "renders").exists())

    def test_short_video(self):
        self.assertTrue(build.ff, "Install FFmpeg with libass and libx264")

        def ffmpeg(*args):
            return subprocess.run(
                [build.ff, "-v", "error", "-xerror", *args], cwd=self.episode,
                check=True, stdout=subprocess.PIPE, timeout=45
            ).stdout

        ffmpeg("-f", "lavfi", "-i", "color=blue:s=180x320", "-frames:v", "1", "still.png")
        ffmpeg("-f", "lavfi", "-i", "color=red:s=180x320:r=30:d=0.3", "clip.mp4")
        ffmpeg("-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "0.5", "sound.wav")
        result = self.render()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr[-1600:])
        movies = list(self.episode.glob("renders/*/Short.mp4"))
        self.assertEqual(len(movies), 1)
        movie = movies[0]
        subtitle = movie.with_name("English.srt").read_text(encoding="utf-8")
        self.assertIn("00:00:00,100 --> 00:00:00,800\nHello\nStudio", subtitle)
        frames = ffmpeg("-i", str(movie), "-map", "0:v", "-vf", "scale=1:1",
                        "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
        self.assertEqual(len(frames), 30 * 3)
        self.assertGreater(frames[2], frames[0])
        self.assertGreater(frames[-3], frames[-1])
        audio = ffmpeg("-i", str(movie), "-map", "0:a", "-ac", "1",
                       "-ar", "48000", "-f", "s16le", "-")
        self.assertAlmostEqual(len(audio) / 96000, 1, delta=0.05)
