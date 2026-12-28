"""Shared by the other scripts: finds FFmpeg and runs it."""
import json, os, re, shutil, subprocess, sys
from pathlib import Path

QUIET = ["-hide_banner", "-nostdin", "-loglevel", "error", "-y"]


def utf8():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")


def find(name, tools=None):
    """The one in <tools>/ffmpeg/bin, or else the one on PATH"""
    if tools:
        for file in (name + ".exe", name):
            path = Path(tools).resolve() / "ffmpeg" / "bin" / file
            if path.is_file():
                return str(path)
    return shutil.which(name)


class FF:
    def __init__(self, tools=None):
        self.ffmpeg, self.ffprobe = find("ffmpeg", tools), find("ffprobe", tools)
        if not self.ffmpeg or not self.ffprobe:
            sys.exit("ERROR: FFmpeg not found. Run doctor.py")

    def run(self, *options):
        """Run ffmpeg, stop on failure. The output file is the last option, and is removed if the job failed."""
        done = subprocess.run([self.ffmpeg, *QUIET, *map(str, options)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done.returncode:
            if os.path.isfile(options[-1]):
                os.remove(options[-1])
            sys.exit("ERROR: ffmpeg failed: " + "\n".join(done.stderr.strip().splitlines()[-6:]))

    def report(self, *options):
        """What ffmpeg prints about a file, for the measuring filters"""
        done = subprocess.run([self.ffmpeg, "-hide_banner", "-nostdin", "-nostats", *map(str, options), "-f", "null", "-"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done.returncode:
            sys.exit("ERROR: ffmpeg failed: " + "\n".join(done.stderr.strip().splitlines()[-6:]))
        return done.stderr

    def probe(self, path):
        """(container, video stream or None, audio stream or None). Streams have "seconds"."""
        done = subprocess.run([self.ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done.returncode:
            sys.exit(f"ERROR: cannot read {path}: {done.stderr.strip()[-300:]}")
        data = json.loads(done.stdout)
        found = {}
        for stream in data["streams"]:
            if stream.get("disposition", {}).get("attached_pic"):       # a cover picture is not the video
                continue
            seconds = stream.get("duration") or data["format"].get("duration")
            stream["seconds"] = float(seconds) if seconds not in (None, "N/A") else 0.0
            if stream["codec_type"] == "video":
                top, bottom = map(int, stream["avg_frame_rate"].split("/"))
                stream["fps"] = top / bottom if bottom else 0.0
                turn = next((abs(int(side["rotation"])) for side in stream.get("side_data_list", []) if "rotation" in side), 0)
                stream["shown"] = (stream["height"], stream["width"]) if turn % 180 == 90 else (stream["width"], stream["height"])
            found.setdefault(stream["codec_type"], stream)
        return data["format"], found.get("video"), found.get("audio")


def loudness(text):
    """(integrated LUFS, true peak dB) from the report of ebur128=peak=true"""
    level, peak = re.findall(r"I:\s+(\S+) LUFS", text), re.findall(r"Peak:\s+(\S+) dBFS", text)
    return float(level[-1]), float(peak[-1])


def size(text):
    width, height = map(int, text.lower().split("x"))
    if width % 2 or height % 2:
        raise ValueError("width and height must be even")
    return width, height
