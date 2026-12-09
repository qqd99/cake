#!/usr/bin/env python3
"""Check a reel locally using FFmpeg/FFprobe; JSON on stdout, no files changed."""
import argparse
import array
from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess
import sys

SR = 48000
CHANNELS = 2
HALF = SR // 2
NEAR = SR // 20

def run(*cmd):
    p = subprocess.run([str(x) for x in cmd], capture_output=True, check=False)
    if p.returncode:
        raise ValueError(p.stderr.decode(errors="replace").strip() or f"{cmd[0]} failed")
    return p.stdout

def probe(path):
    return json.loads(run("ffprobe", "-v", "error", "-show_streams", "-of", "json", path))["streams"]

def video_hash(path):
    return run("ffmpeg", "-v", "error", "-i", path, "-map", "0:v:0", "-c:v", "copy",
               "-f", "hash", "-hash", "sha256", "-").decode().strip()

def decode(path, seconds):
    a = array.array("f")
    a.frombytes(run("ffmpeg", "-v", "error", "-i", path, "-map", "0:a:0", "-t",
                    str(seconds), "-ar", SR, "-ac", CHANNELS, "-f", "f32le", "-"))
    if sys.byteorder != "little":
        a.byteswap()
    if len(a) % CHANNELS or not a or not all(map(math.isfinite, a)):
        raise ValueError("Decoded PCM is empty, malformed, or non-finite")
    return a

def rms_db(values):
    return 20 * math.log10(max(1e-12, math.sqrt(sum(z*z for z in values) / len(values))))

def seam_metrics(a):
    size = CHANNELS * min(NEAR, len(a)//(2*CHANNELS))
    joined = a[-size:] + a[:size]
    jump = max(abs(a[c] - a[len(a)-CHANNELS+c]) for c in range(CHANNELS))
    steps = sorted(
        max(abs(joined[i+c] - joined[i-CHANNELS+c]) for c in range(CHANNELS))
        for i in range(CHANNELS, len(joined), CHANNELS) if i != size
    )
    if not steps:
        raise ValueError("Too few samples for seam analysis")
    p95 = steps[round((len(steps)-1)*.95)]
    window = CHANNELS * min(HALF, len(a)//(2*CHANNELS))
    edge = [rms_db(a[-window:]), rms_db(a[:window])]
    return {
        "sample_jump": round(jump, 7),
        "nearby_step_p95": round(p95, 7),
        "last_first_rms_dbfs": [round(z, 2) for z in edge],
        "rms_change_db": round(edge[1]-edge[0], 2),
        "review_recommended": jump > max(.012, 1.5*p95) or abs(edge[1]-edge[0]) > 5.0,
    }

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mp4", type=Path)
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--fps", default="60")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--original-video", type=Path, help="Require identical encoded picture packets")
    cfg = ap.parse_args()
    try:
        rate = Fraction(cfg.fps)
        if not math.isfinite(cfg.duration) or not 0 < cfg.duration <= 300 or rate <= 0:
            raise ValueError("Use positive FPS and a reel duration up to 300 seconds")
        streams = probe(cfg.mp4)
        v, a = [next(s for s in streams if s["codec_type"] == k) for k in ("video", "audio")]
        errors = []
        if (v["width"], v["height"]) != (cfg.width,cfg.height): errors.append("Unexpected dimensions")
        if Fraction(v["avg_frame_rate"]) != rate: errors.append("Unexpected frame rate")
        frames = int(v["nb_frames"]) if v.get("nb_frames") not in [None,"N/A"] else None
        if frames is None:
            data = json.loads(run("ffprobe","-v","error","-select_streams","v:0","-count_frames",
                                  "-show_entries","stream=nb_read_frames","-of","json",cfg.mp4))
            frames = int(data["streams"][0]["nb_read_frames"])
        if frames != round(cfg.duration * rate): errors.append("Unexpected frame count")
        for st in (v,a):
            k = st["codec_type"]
            if abs(float(st["duration"])-cfg.duration) > .001: errors.append(f"Unexpected {k} duration")
            if abs(float(st.get("start_time",0))) > .001: errors.append(f"Non-zero {k} start")
        x = decode(cfg.mp4,cfg.duration)
        if len(x)//CHANNELS != round(cfg.duration*SR): errors.append("Unexpected decoded sample count")
        same = video_hash(cfg.mp4)==video_hash(cfg.original_video) if cfg.original_video else None
        if same is False: errors.append("Encoded picture differs from the original")
        print(json.dumps({
            "structure_ok": not errors, "errors": errors, "seconds": cfg.duration,
            "video_frames": frames, "decoded_48khz_audio_frames": len(x)//CHANNELS,
            "original_video_packets_identical": same, "audio_join": seam_metrics(x),
            "note": "Metrics do not assess visual poses, encoded-player gaps, or musical continuity by ear."
        }, indent=2))
        return 1 if errors else 0
    except (OSError,ValueError,KeyError,ZeroDivisionError,StopIteration) as e:
        print(json.dumps({"structure_ok":False,"errors":[str(e) or "Required video/audio missing"]},indent=2))
        return 1

if __name__ == "__main__":
    sys.exit(main())
