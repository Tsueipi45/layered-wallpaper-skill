#!/usr/bin/env python3
"""Offline checks for a single-stream silent wallpaper and lossless A/B crops."""
import argparse
from fractions import Fraction
import json
import os
from pathlib import Path
import re
import subprocess
import sys

FFMPEG = os.environ.get("FFMPEG") or "ffmpeg"


def local(path):
    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise ValueError(f"Expected a video file: {path.name}")
    return ["-protocol_whitelist", "file", "-noautorotate", "-i", str(path)]


def run(args, capture=False):
    proc = subprocess.run([FFMPEG, "-nostdin", "-hide_banner", "-nostats",
                           "-loglevel", "info", "-xerror", *args],
                          stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                          stderr=subprocess.PIPE)
    log = proc.stderr.decode("utf-8", "replace")
    if proc.returncode:
        raise ValueError(log[-1200:])
    return (log, proc.stdout) if capture else log


def verify(opts):
    log = run(["-copyts", *local(opts.video), "-map", "0:v:0", "-an",
               "-vf", "showinfo=checksum=0", "-fps_mode", "passthrough",
               "-f", "null", "-"])
    header = log.partition("Stream mapping:")[0]
    streams = re.findall(r"Stream #0:\d+[^:\n]*: Video: (\w+)", header)
    audio = bool(re.search(r"Stream #0:\d+[^:\n]*: Audio:", header))
    configs = set(re.findall(r"config in time_base:\s*(\d+/\d+),\s*frame_rate:\s*(\d+/\d+)", log))
    if len(configs) != 1 or len(streams) != 1:
        raise ValueError("Expected one stable video stream and FFmpeg showinfo metadata")
    tb, rate = map(Fraction, configs.pop())
    if tb <= 0:
        raise ValueError("Invalid time base")
    # Integer ticks can alternate for fractional frame rates. Allow rounding
    # at each timestamp but reject a missing frame or a duplicate timestamp.
    pattern = (r"\bn:\s*(\d+)\s+pts:\s*(-?\d+)\s+pts_time:\S+"
               r".*?\bduration:\s*(-?\d+).*?\bfmt:(\S+).*?\bs:(\d+x\d+)")
    rows = re.findall(pattern, log)
    if not rows:
        raise ValueError("No decoded frames. Use FFmpeg with showinfo frame durations.")
    expected = opts.fps
    bad = []
    prev = None
    formats = set()
    for i, (index, pts, duration, fmt, size) in enumerate(rows):
        t, d = int(pts), int(duration)
        formats.add((fmt, size))
        if (int(index) != i or (prev is not None and t <= prev)
                or abs(t - Fraction(i, 1) / expected / tb) > Fraction(1, 2)
                or d <= 0 or abs((t+d) - Fraction(i+1, 1) / expected / tb) > 1):
            bad.append(i)
        prev = t
    checks = {"frames": len(rows) == opts.frames, "timestamps": not bad,
              "fps": rate == expected, "silent": not audio,
              "codec": streams[0] == opts.codec,
              "pixels": formats == {(opts.pix_fmt, opts.size)}}
    return {"pass": all(checks.values()), "checks": checks,
            "frames": len(rows), "fps": str(rate), "time_base": str(tb),
            "seconds": float((int(rows[-1][1]) + int(rows[-1][2])) * tb),
            "codec": streams[0], "formats": sorted(formats),
            "first_bad_frames": bad[:10]}


def compare(opts):
    x, y, w, h = opts.crop
    if min(x, y, opts.frame) < 0 or min(w, h) <= 0:
        raise ValueError("Invalid zero-based crop or frame")
    out = Path(opts.output).absolute()
    if out.suffix.lower() != ".png" or out.exists() or out.is_symlink() or "%" in out.name:
        raise ValueError("Choose an unused literal PNG filename")
    # Convert after frame selection so odd crop coordinates stay exact.
    filters = []
    for i in range(2):
        filters.append(f"[{i}:v:0]select=eq(n\\,{opts.frame}),setpts=PTS-STARTPTS,"
                       f"format=rgb24,crop={w}:{h}:{x}:{y},setsar=1[v{i}]")
    filters.append("[v0][v1]hstack=inputs=2:shortest=1[pair]")
    log, image = run([*local(opts.before), *local(opts.after),
               "-filter_complex", ";".join(filters), "-map", "[pair]",
               "-frames:v", "1", "-c:v", "png", "-f", "image2pipe", "pipe:1"],
               capture=True)
    sizes = re.findall(r"Video: [^\n]*?[, ](\d+)x(\d+)(?:[ ,\[]|$)",
                       log.partition("Stream mapping:")[0], re.M)
    if len(sizes) != 2 or any(x+w > int(a) or y+h > int(b) for a, b in sizes):
        raise ValueError("Crop exceeds a source frame, or input dimensions unavailable")
    if not image.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Frame missing from one or both inputs")
    with out.open("xb") as dest:
        dest.write(image)
    return {"pass": True, "frame": opts.frame, "crop": opts.crop,
            "layout": ["before", "after"], "output": out.name}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    v = sub.add_parser("verify", help="Decode every frame and check silent CFR output")
    v.add_argument("video")
    v.add_argument("--size", required=True, help="WIDTHxHEIGHT")
    v.add_argument("--fps", type=Fraction, required=True)
    v.add_argument("--frames", type=int, required=True)
    v.add_argument("--codec", default="h264")
    v.add_argument("--pix-fmt", default="yuv420p")
    c = sub.add_parser("compare", help="Extract a side-by-side crop, left = before")
    c.add_argument("before")
    c.add_argument("after")
    c.add_argument("output")
    c.add_argument("--crop", type=int, nargs=4, required=True, metavar=("X","Y","W","H"))
    c.add_argument("--frame", type=int, required=True)
    opts = parser.parse_args()
    try:
        if opts.action == "verify" and (opts.fps <= 0 or opts.frames <= 0):
            raise ValueError("Expected positive fps and frame count")
        report = verify(opts) if opts.action == "verify" else compare(opts)
    except (OSError, ValueError, ZeroDivisionError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
