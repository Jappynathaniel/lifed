"""Make uploads safe to keep: photos re-encoded, videos re-wrapped, all metadata dropped."""
from __future__ import annotations

import io
import json
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageOps

from lifed.config import MAX_SIDE, MAX_VIDEO_SECONDS
from lifed.util import new_id

FFMPEG, FFPROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")
HEIF_BRANDS = {b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1", b"avif"}


def clean_image(data: bytes) -> tuple[bytes, str, str]:
    """Re-encode: keeps the picture, drops EXIF (GPS, device) and anything hidden in the file."""
    img = Image.open(io.BytesIO(data))
    img.load()
    img = ImageOps.exif_transpose(img)  # keep the photo the right way up after EXIF is gone
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    out = io.BytesIO()
    if alpha:
        img.convert("RGBA").save(out, format="PNG")
        return out.getvalue(), ".png", "image/png"
    img.convert("RGB").save(out, format="JPEG", quality=88)
    return out.getvalue(), ".jpg", "image/jpeg"


class NotAVideo(Exception):
    pass


def looks_like_video(head: bytes) -> bool:
    """MP4/MOV ('ftyp' box) or WebM (EBML header). HEIC/AVIF photos also use 'ftyp', so their brands are excluded."""
    if head[:4] == b"\x1aE\xdf\xa3":
        return True
    return head[4:8] == b"ftyp" and head[8:12] not in HEIF_BRANDS


def clean_video(src: Path, dst_dir: Path) -> tuple[str, str]:
    """Check it's a real, short enough video, then copy its picture and sound into a new file with
    every piece of metadata dropped (GPS location, phone model, dates, titles). No re-encoding, so
    quality stays the same. Returns (file name, content type)."""
    if not (FFMPEG and FFPROBE):
        raise NotAVideo("Videos need ffmpeg installed on the server")
    probe = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=format_name,duration:stream=codec_type,codec_name",
                            "-of", "json", str(src)], capture_output=True, timeout=60)
    try:
        info = json.loads(probe.stdout or b"{}")
        fmt = info["format"]["format_name"]
        duration = float(info["format"].get("duration") or 0)
    except (ValueError, KeyError):
        raise NotAVideo("One of the files isn't a video we can read") from None
    video = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
    if probe.returncode or not video:
        raise NotAVideo("One of the files isn't a video we can read") from None
    if duration > MAX_VIDEO_SECONDS:
        raise NotAVideo(f"Videos can be up to {MAX_VIDEO_SECONDS // 60} minutes long")
    webm = "webm" in fmt or "matroska" in fmt
    if not webm and "mp4" not in fmt and "mov" not in fmt:
        raise NotAVideo("Videos must be MP4, MOV or WebM")
    ext, ctype, muxer = (".webm", "video/webm", "webm") if webm else (".mp4", "video/mp4", "mp4")
    name = new_id() + ext
    cmd = [FFMPEG, "-v", "error", "-y", "-i", str(src), "-map", "0:v:0", "-map", "0:a:0?",
           "-map_metadata", "-1", "-map_chapters", "-1", "-c", "copy",
           "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact"]
    if not webm:
        cmd += ["-movflags", "+faststart"]  # starts playing before the whole file arrives
        if video[0].get("codec_name") == "hevc":
            cmd += ["-tag:v", "hvc1"]  # iPhone HEVC: lets Safari play it
    out = dst_dir / name
    done = subprocess.run(cmd + ["-f", muxer, str(out)], capture_output=True, timeout=300)
    if done.returncode or not out.exists():
        out.unlink(missing_ok=True)
        raise NotAVideo("One of the files isn't a video we can read") from None
    return name, ctype

