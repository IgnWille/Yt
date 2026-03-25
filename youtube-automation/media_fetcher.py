"""
Media Fetcher
=============
Fetches the best available media for a scene using a quality-first cascade:

  1. Pexels VIDEO   (HD, real footage)
  2. Pexels PHOTO   (HD, real photo — Ken Burns applied)
  3. Pixabay VIDEO  (HD, real footage)
  4. Pixabay PHOTO  (HD, real photo — Ken Burns applied)
  5. Mixkit VIDEO   (curated, high quality, free)
  6. None           (caller falls back to Flux AI image generation)

Usage:
    result = fetch_scene_media(
        keywords="frankincense resin burning stone bowl",
        duration=5.0,
        output_path="output/scene_001_media.mp4",
        prefer_video=True,
        cache_dir="output/media_cache",
    )
    # result = {"type": "video"|"photo"|None, "path": str|None}
"""

import os
import hashlib
import requests
import subprocess
import imageio_ffmpeg
from pathlib import Path


def _file_hash(path: str) -> str:
    """Return MD5 hash of first 2MB of file — fast duplicate detection."""
    h = hashlib.md5()
    with open(path, "rb") as f:
        h.update(f.read(2 * 1024 * 1024))
    return f"hash_{h.hexdigest()}"


# ── API keys (read from env) ──────────────────────────────────────────────────
def _pexels_key():
    return os.environ.get("PEXELS_API_KEY", "")

def _pixabay_key():
    return os.environ.get("PIXABAY_API_KEY", "")


# ── Quality thresholds ────────────────────────────────────────────────────────
MIN_VIDEO_WIDTH = 1280   # at least 720p
MIN_PHOTO_WIDTH = 1920   # full HD photos only


# ── Helpers ───────────────────────────────────────────────────────────────────

def _download(url: str, dest: str, timeout: int = 60) -> str:
    resp = requests.get(url, stream=True, timeout=timeout)
    resp.raise_for_status()
    with open(dest, "wb") as f:
        for chunk in resp.iter_content(65536):
            f.write(chunk)
    return dest


def _video_duration(path: str) -> float:
    r = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-i", path],
        capture_output=True, text=True,
    )
    import re
    match = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", r.stderr)
    if match:
        h, m, s = int(match.group(1)), int(match.group(2)), float(match.group(3))
        return h * 3600 + m * 60 + s
    return 0.0


def _trim_and_scale_video(src: str, dest: str, duration: float, start: float = 2.0) -> str:
    """Trim to `duration` seconds starting at `start` and scale/crop to 1920x1080."""
    subprocess.run([
        imageio_ffmpeg.get_ffmpeg_exe(), "-y",
        "-ss", str(start), "-i", src,
        "-t", str(duration),
        "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-an", "-r", "30",
        dest,
    ], capture_output=True, check=True)
    return dest


def _pick_start_offset(clip_duration: float, scene_duration: float, scene_index: int) -> float:
    """Pick a varied start offset so repeated clips from same source look different."""
    usable = max(0.0, clip_duration - scene_duration - 1.0)
    if usable <= 0:
        return 0.0
    # Spread starts evenly across the usable range based on scene index
    import math
    offset = (scene_index * 7.3) % usable  # 7.3 = irrational-ish spread
    return round(offset, 1)


def _photo_to_clip(src: str, dest: str, duration: float) -> str:
    """Convert a still photo to a video clip (no Ken Burns — assembler handles that)."""
    subprocess.run([
        imageio_ffmpeg.get_ffmpeg_exe(), "-y",
        "-loop", "1", "-i", src,
        "-t", str(duration),
        "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-an", "-r", "30",
        dest,
    ], capture_output=True, check=True)
    return dest


# ── Pexels ────────────────────────────────────────────────────────────────────

def _pexels_video(keywords: str, duration: float, dest: str, cache_dir: str,
                  scene_index: int = 0, used_ids: set = None) -> str | None:
    key = _pexels_key()
    if not key:
        return None
    if used_ids is None:
        used_ids = set()
    try:
        import random
        page = random.randint(1, 3)  # Randomize page to get varied results
        resp = requests.get(
            "https://api.pexels.com/videos/search",
            headers={"Authorization": key},
            params={"query": keywords, "per_page": 20, "orientation": "landscape", "size": "large", "page": page},
            timeout=15,
        )
        resp.raise_for_status()
        videos = resp.json().get("videos", [])

        for video in videos:
            vid_id = f"pexels_v_{video['id']}"
            # Skip if already used by another scene
            if vid_id in used_ids:
                continue

            files = [f for f in video.get("video_files", [])
                     if f.get("file_type") == "video/mp4" and f.get("width", 0) >= MIN_VIDEO_WIDTH]
            if not files:
                continue
            files.sort(key=lambda f: abs(f.get("width", 0) - 1920))
            best = files[0]

            raw = os.path.join(cache_dir, f"{vid_id}.mp4")
            if not os.path.exists(raw):
                _download(best["link"], raw)

            # Skip if same source file or ID already used
            file_hash = _file_hash(raw)
            if vid_id in used_ids or file_hash in used_ids or raw in used_ids:
                continue

            clip_dur = _video_duration(raw)
            if clip_dur < duration + 1.0:
                continue

            start = _pick_start_offset(clip_dur, duration, scene_index)
            _trim_and_scale_video(raw, dest, duration, start)
            used_ids.add(vid_id)
            used_ids.add(file_hash)
            used_ids.add(raw)  # track source path too
            print(f"    [media] Pexels VIDEO: {keywords} ({best.get('width')}x{best.get('height')}, start={start}s)")
            return dest

    except Exception as e:
        print(f"    [media] Pexels video failed: {e}")
    return None


def _pexels_photo(keywords: str, duration: float, dest: str, cache_dir: str) -> str | None:
    key = _pexels_key()
    if not key:
        return None
    try:
        resp = requests.get(
            "https://api.pexels.com/v1/search",
            headers={"Authorization": key},
            params={"query": keywords, "per_page": 8, "orientation": "landscape"},
            timeout=15,
        )
        resp.raise_for_status()
        photos = resp.json().get("photos", [])

        for photo in photos:
            w = photo.get("width", 0)
            if w < MIN_PHOTO_WIDTH:
                continue
            url = photo["src"].get("original") or photo["src"].get("large2x")
            if not url:
                continue

            raw = os.path.join(cache_dir, f"pexels_p_{photo['id']}.jpg")
            if not os.path.exists(raw):
                _download(url, raw)

            print(f"    [media] Pexels PHOTO: {keywords} ({w}px wide)")
            # Return raw photo path — assembler will apply Ken Burns
            return raw

    except Exception as e:
        print(f"    [media] Pexels photo failed: {e}")
    return None


# ── Pixabay ───────────────────────────────────────────────────────────────────

def _pixabay_video(keywords: str, duration: float, dest: str, cache_dir: str,
                   scene_index: int = 0, used_ids: set = None) -> str | None:
    key = _pixabay_key()
    if not key:
        return None
    if used_ids is None:
        used_ids = set()
    try:
        resp = requests.get(
            "https://pixabay.com/api/videos/",
            params={
                "key": key, "q": keywords, "per_page": 15,
                "video_type": "film", "orientation": "horizontal",
            },
            timeout=15,
        )
        resp.raise_for_status()
        hits = resp.json().get("hits", [])

        for hit in hits:
            vid_id = f"pixabay_v_{hit['id']}"
            if vid_id in used_ids:
                continue

            videos = hit.get("videos", {})
            for size in ("large", "medium"):
                v = videos.get(size, {})
                if v.get("width", 0) >= MIN_VIDEO_WIDTH and v.get("url"):
                    raw = os.path.join(cache_dir, f"{vid_id}_{size}.mp4")
                    if not os.path.exists(raw):
                        _download(v["url"], raw)
                    file_hash = _file_hash(raw)
                    if vid_id in used_ids or file_hash in used_ids or raw in used_ids:
                        continue
                    clip_dur = _video_duration(raw)
                    if clip_dur < duration + 1.0:
                        continue
                    start = _pick_start_offset(clip_dur, duration, scene_index)
                    _trim_and_scale_video(raw, dest, duration, start)
                    used_ids.add(vid_id)
                    used_ids.add(file_hash)
                    used_ids.add(raw)  # track source path too
                    print(f"    [media] Pixabay VIDEO: {keywords} ({v['width']}x{v.get('height')}, start={start}s)")
                    return dest

    except Exception as e:
        print(f"    [media] Pixabay video failed: {e}")
    return None


def _pixabay_photo(keywords: str, duration: float, dest: str, cache_dir: str) -> str | None:
    key = _pixabay_key()
    if not key:
        return None
    try:
        resp = requests.get(
            "https://pixabay.com/api/",
            params={
                "key": key, "q": keywords, "per_page": 8,
                "image_type": "photo", "orientation": "horizontal",
                "min_width": MIN_PHOTO_WIDTH,
            },
            timeout=15,
        )
        resp.raise_for_status()
        hits = resp.json().get("hits", [])

        for hit in hits:
            url = hit.get("largeImageURL") or hit.get("webformatURL")
            if not url:
                continue
            w = hit.get("imageWidth", 0)
            if w < MIN_PHOTO_WIDTH:
                continue

            raw = os.path.join(cache_dir, f"pixabay_p_{hit['id']}.jpg")
            if not os.path.exists(raw):
                _download(url, raw)

            print(f"    [media] Pixabay PHOTO: {keywords} ({w}px wide)")
            return raw

    except Exception as e:
        print(f"    [media] Pixabay photo failed: {e}")
    return None


# ── Mixkit ────────────────────────────────────────────────────────────────────

def _mixkit_video(keywords: str, duration: float, dest: str, cache_dir: str,
                  scene_index: int = 0, used_ids: set = None) -> str | None:
    """Search Mixkit for free curated stock video clips."""
    if used_ids is None:
        used_ids = set()
    try:
        # Mixkit has a public search API via their website
        resp = requests.get(
            "https://mixkit.co/free-stock-video/",
            params={"q": keywords},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=15,
        )
        # Parse video URLs from response
        import re
        # Find .mp4 download links
        matches = re.findall(r'https://[^"\']+\.mp4[^"\']*', resp.text)
        # Filter for HD clips
        hd_matches = [m for m in matches if 'hd' in m.lower() or '1080' in m.lower() or '720' in m.lower()]
        candidates = hd_matches if hd_matches else matches

        for i, url in enumerate(candidates[:5]):
            vid_id = f"mixkit_v_{abs(hash(url))}"
            if vid_id in used_ids:
                continue

            raw = os.path.join(cache_dir, f"{vid_id}.mp4")
            if not os.path.exists(raw):
                try:
                    _download(url, raw)
                except Exception:
                    continue

            file_hash = _file_hash(raw)
            if file_hash in used_ids or raw in used_ids:
                continue

            clip_dur = _video_duration(raw)
            if clip_dur < duration + 1.0:
                continue

            start = _pick_start_offset(clip_dur, duration, scene_index)
            _trim_and_scale_video(raw, dest, duration, start)
            used_ids.add(vid_id)
            used_ids.add(file_hash)
            used_ids.add(raw)
            print(f"    [media] Mixkit VIDEO: {keywords} (start={start}s)")
            return dest

    except Exception as e:
        print(f"    [media] Mixkit video failed: {e}")
    return None


# ── Public API ────────────────────────────────────────────────────────────────

# Track which raw clips have been used and how many times
_clip_usage: dict[str, int] = {}


def fetch_scene_media(
    keywords: str,
    duration: float,
    output_path: str,
    prefer_video: bool = True,
    photo_only: bool = False,
    cache_dir: str = "output/media_cache",
    scene_index: int = 0,
    used_clip_ids: set = None,
) -> dict:
    """
    Fetch the best available media for a scene.

    photo_only=True  → skip all video sources, try stock photos only (MEDIA_MODE=images)
    photo_only=False → normal cascade based on prefer_video

    Returns:
        {"type": "video", "path": str}   — ready-to-use trimmed video clip
        {"type": "photo", "path": str}   — HD photo path (Ken Burns applied by assembler)
        {"type": None,    "path": None}  — nothing found, use AI image generation
    """
    os.makedirs(cache_dir, exist_ok=True)

    import os as _os
    base = _os.path.splitext(_os.path.abspath(output_path))[0]
    video_dest = base + "_stock.mp4"
    photo_dest = base + "_stock.jpg"

    if used_clip_ids is None:
        used_clip_ids = set()

    # MEDIA_MODE=images: photos only, no video
    if photo_only:
        r = _pexels_photo(keywords, duration, photo_dest, cache_dir)
        if r:
            return {"type": "photo", "path": r}
        r = _pixabay_photo(keywords, duration, photo_dest, cache_dir)
        if r:
            return {"type": "photo", "path": r}
        print(f"    [media] No stock photo found for: {keywords} — will use AI image")
        return {"type": None, "path": None}

    # MEDIA_MODE=mixed: video cascade → AI fallback
    # 1. Pexels video
    r = _pexels_video(keywords, duration, video_dest, cache_dir, scene_index, used_clip_ids)
    if r:
        return {"type": "video", "path": r}

    # 2. Pixabay video
    r = _pixabay_video(keywords, duration, video_dest, cache_dir, scene_index, used_clip_ids)
    if r:
        return {"type": "video", "path": r}

    # 3. Mixkit video
    r = _mixkit_video(keywords, duration, video_dest, cache_dir, scene_index, used_clip_ids)
    if r:
        return {"type": "video", "path": r}

    print(f"    [media] No stock media found for: {keywords} — will use AI image")
    return {"type": None, "path": None}
