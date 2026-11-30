from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.analysis.video_downloader import VideoDownloader
from tools.video import stream_layout
from tools.video.auto_reframe import AutoReframe


def _probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        check=True, text=True, capture_output=True,
    ).stdout
    return json.loads(out)


@unittest.skipUnless(shutil.which("ffmpeg") and stream_layout.available(), "FFmpeg + OpenCV required")
class StreamLayoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        # 16:9 "gameplay" with a moving action block and audio, 3s.
        self.src = self.root / "stream.mp4"
        subprocess.run([
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=c=0x101418:s=640x360:r=30:d=3",
            "-f", "lavfi", "-i", "color=c=orange:s=60x60:r=30:d=3",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
            "-filter_complex", "[0:v][1:v]overlay=x='40+150*t':y=150[v]",
            "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-c:a", "aac", "-shortest",
            str(self.src),
        ], check=True, capture_output=True)

    def _check_portrait(self, out: Path):
        info = _probe(out)
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        self.assertEqual((v["width"], v["height"]), (1080, 1920))
        self.assertTrue(any(s["codec_type"] == "audio" for s in info["streams"]))
        self.assertAlmostEqual(float(info["format"]["duration"]), 3.0, delta=0.15)

    def test_auto_without_webcam_tracks_action(self):
        out = self.root / "auto.mp4"
        r = AutoReframe().execute({"input_path": str(self.src), "output_path": str(out), "layout": "auto"})
        self.assertTrue(r.success, r.error)
        self.assertEqual(r.data["method"], "action_tracked")
        self._check_portrait(out)

    def test_stacked_with_known_webcam_box(self):
        out = self.root / "stacked.mp4"
        r = AutoReframe().execute({
            "input_path": str(self.src), "output_path": str(out),
            "layout": "stacked", "webcam_box": [480, 240, 150, 110],
        })
        self.assertTrue(r.success, r.error)
        self.assertEqual(r.data["method"], "stacked_webcam_gameplay")
        self._check_portrait(out)

    def test_action_track_follows_motion_right(self):
        a = stream_layout.analyze(self.src, 5)
        _, xs, _ = stream_layout.action_track(a, 202, 360)
        self.assertGreater(xs[-1], xs[0])


class NativePortraitPickTests(unittest.TestCase):
    def test_picks_portrait_rendition(self):
        fmts = [
            {"format_id": "1080", "width": 1920, "height": 1080, "vcodec": "avc1"},
            {"format_id": "portrait-1080", "width": 1080, "height": 1920, "vcodec": "avc1"},
        ]
        self.assertEqual(VideoDownloader._pick_portrait_format(fmts), "portrait-1080")

    def test_none_when_landscape_only(self):
        self.assertIsNone(VideoDownloader._pick_portrait_format(
            [{"format_id": "a", "width": 1920, "height": 1080, "vcodec": "avc1"}]))

    def test_twitch_platform_detected(self):
        self.assertEqual(VideoDownloader()._detect_platform("https://clips.twitch.tv/Foo"), "twitch")


if __name__ == "__main__":
    unittest.main()
