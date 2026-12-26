"""Offline tests only. HTTP transport is replaced before any simulated send."""
import base64
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/layered-wallpaper/scripts"))
import nb3_job as job


class JobTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "A"
        self.folder.mkdir()
        for name in job.FILES:
            Image.new("L", (16, 16), 255).save(self.folder / name)
        (self.folder / "map.json").write_text('{"id":"A"}')
        (self.folder / "prompt.txt").write_text("Extend the sky.")
        self.transport = patch("urllib.request.build_opener").start()
        self.addCleanup(patch.stopall)
        self.http = self.transport.return_value.open
        env = patch.dict(os.environ, {"GEMINI_API_KEY": "test-only-sentinel"})
        env.start()

    def test_mismatched_preview_and_empty_mask(self):
        spec, _ = job.prepare(self.folder, 1)
        (self.folder / "prompt.txt").write_text("Changed")
        with self.assertRaises(ValueError):
            job.send_once(self.folder, *job.prepare(self.folder, 1), spec["fingerprint"])
        Image.new("L", (16, 16), 0).save(self.folder / "mask.png")
        empty, images = job.prepare(self.folder, 1)
        with self.assertRaises(ValueError):
            job.send_once(self.folder, empty, images, empty["fingerprint"])
        self.transport.assert_not_called()
        self.assertFalse((self.folder / "nb3-runs").exists())

    def test_single_send_and_replay(self):
        data = (self.folder / "crop.png").read_bytes()
        block = {"type": "image", "data": base64.b64encode(data).decode()}
        doc = {"steps": [{"type": "model_output", "content": [block]}]}
        self.http.return_value = io.BytesIO(json.dumps(doc).encode())
        spec, images = job.prepare(self.folder, 1)
        args = self.folder, spec, images, spec["fingerprint"]
        dest = job.send_once(*args)
        self.assertEqual(dest.read_bytes(), data)
        payload = json.loads(self.http.call_args.args[0].data)
        self.assertEqual([x["text"] for x in payload["input"] if x["type"] == "text"],
                         job.LABELS + [spec["prompt"]])
        self.assertEqual(payload["response_format"]["image_size"], "2K")
        with self.assertRaises(FileExistsError):
            job.send_once(*args)
        self.http.assert_called_once()

    def test_timeout_blocks_replay_and_redacts(self):
        self.http.side_effect = TimeoutError("test-only-sentinel")
        spec, images = job.prepare(self.folder, 1)
        args = self.folder, spec, images, spec["fingerprint"]
        with self.assertRaises(job.nb3.NB3Error):
            job.send_once(*args)
        with self.assertRaises(FileExistsError):
            job.send_once(*args)
        self.http.assert_called_once()
        for p in self.folder.rglob("*.json"):
            self.assertNotIn("test-only-sentinel", p.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
