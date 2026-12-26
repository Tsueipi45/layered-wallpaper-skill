#!/usr/bin/env python3
"""Review one masked patch offline. Sending requires explicit, current approval."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import sys
from datetime import datetime, timezone
from PIL import Image
from vendor import nb3

LABELS = ["图一 原画局部", "图二 补画蒙版（白色可改）", "图三 相邻纹理参考"]
FILES = ["crop.png", "mask.png", "ref.png"]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def png(data):
    with Image.open(io.BytesIO(data), formats=["PNG"]) as pic:
        if getattr(pic, "is_animated", False):
            raise ValueError("Expected static PNG")
        pic.load()
        return pic.copy()


def prepare(folder, attempt, config=None):
    mapping = (folder / "map.json").read_bytes()
    meta = json.loads(mapping)
    job = folder.name
    if meta.get("id", job) != job:
        raise ValueError("map.json ID differs from job directory")
    cfg = {}
    if config:
        cfg = json.loads(config.read_text("utf-8-sig"))
        matches = [j for j in cfg["jobs"] if j["id"] == job]
        if len(matches) != 1 or matches[0].get("files", FILES) != FILES:
            raise ValueError("Expected one job with crop, mask and reference in order")
        prompt = matches[0]["prompt"]
        if attempt > cfg.get("max_attempts_per_job", attempt):
            raise ValueError("Attempt exceeds job cap")
    else:
        prompt = (folder / "prompt.txt").read_text("utf-8-sig")
    if not prompt.strip() or attempt < 1:
        raise ValueError("Expected a nonempty prompt and positive attempt")
    raw = [(folder / name).read_bytes() for name in FILES]
    hashes = dict(zip(FILES, map(digest, raw)))
    if meta.get("sha256", hashes) != hashes:
        raise ValueError("Input hash mismatch")
    crop, mask, _ = map(png, raw)
    if crop.width != crop.height or mask.size != crop.size:
        raise ValueError("Square crop and registered mask required")
    if mask.mode not in ("1", "L") or "transparency" in mask.info:
        raise ValueError("Use an opaque grayscale mask")
    if any(mask.convert("L").histogram()[1:255]):
        raise ValueError("Expected binary mask with white editable pixels")
    spec = dict(job=job, attempt=attempt, model=cfg.get("model", nb3.DEFAULT_MODEL),
                image_size=cfg.get("image_size", "2K"), thinking=cfg.get("thinking", "medium"),
                endpoint=nb3.ENDPOINT, api_revision=nb3.API_REVISION, aspect_ratio="1:1",
                files=FILES, labels=LABELS, prompt=prompt, sha256=hashes,
                map_sha256=digest(mapping), skip=bool(meta.get("skip") or not mask.getbbox()))
    spec["fingerprint"] = digest(json.dumps(spec, sort_keys=True).encode())
    return spec, list(zip(LABELS, raw))


def send_once(folder, spec, images, approved):
    if spec["skip"]:
        raise ValueError("Skipped job or empty mask")
    if approved != spec["fingerprint"]:
        raise ValueError("Preview does not match. Review inputs and approval again.")
    if not os.environ.get("GEMINI_API_KEY", "").strip():
        raise ValueError("Missing GEMINI_API_KEY")
    runs = folder / "nb3-runs"
    if runs.is_symlink():
        raise ValueError("Use a local job directory")
    runs.mkdir(exist_ok=True)
    slot = runs / ("attempt-%04d" % spec["attempt"])
    slot.mkdir(exist_ok=False)  # An interrupted reservation also blocks replay.

    def record(name, **fields):
        with (slot / (name + ".json")).open("x", encoding="utf-8") as out:
            json.dump(dict(at=datetime.now(timezone.utc).isoformat(),
                           fingerprint=approved, **fields), out, ensure_ascii=False)
            out.flush()
            os.fsync(out.fileno())

    record("reserved", attempt=spec["attempt"], model=spec["model"])
    try:
        results = nb3.call(spec["prompt"], images, image_size=spec["image_size"],
                           thinking=spec["thinking"], model=spec["model"], retries=1)
    except nb3.NB3Error as exc:
        record("unresolved", reason=str(exc))
        raise
    if len(results) != 1:
        record("unresolved", images=len(results))
        raise ValueError("Expected exactly one image. Inspect status before any retry.")
    pic = png(results[0])
    if pic.width != pic.height:
        record("unresolved", size=pic.size)
        raise ValueError("Non-square candidate")
    target = slot / "candidate.png"
    with target.open("xb") as out:
        out.write(results[0])
    record("received", sha256=digest(results[0]), size=pic.size, review="pending")
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--config", type=Path, help="Optional jobs.json")
    parser.add_argument("--attempt", type=int, default=1)
    parser.add_argument("--send-once", metavar="FINGERPRINT",
                        help="Paid request. Only after approval of this exact attempt.")
    opts = parser.parse_args()
    try:
        spec, images = prepare(opts.folder, opts.attempt, opts.config)
        if opts.send_once is None:
            print(json.dumps(dict(mode="offline", requests_sent=0, **spec),
                             indent=2, ensure_ascii=False))
        else:
            print(send_once(opts.folder, spec, images, opts.send_once))
    except (ValueError, OSError, KeyError, TypeError, nb3.NB3Error) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
