"""
Pexels Video Fetcher
====================
Fetches HD stock video clips from Pexels API based on keywords.
Always targets 1920x1080 (Full HD) or best available resolution.
"""

import os
import requests
import subprocess
from pathlib import Path


PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")


def search_video(query: str, per_page: int = 5) -> list[dict]:
    """Search Pexels for videos matching query. Returns list of video metadata."""
    headers = {"Authorization": PEXELS_API_KEY}
    params = {
        "query": query,
        "per_page": per_page,
        "orientation": "landscape",
        "size": "large",  # large = 1920x1080+
    }
    resp = requests.get("https://api.pexels.com/videos/search", headers=headers, params=params)
    resp.raise_for_status()
    data = resp.json()
    return data.get("videos", [])


def best_video_file(video: dict, min_width: int = 1280) -> dict | None:
    """Pick the best HD video file from a Pexels video entry."""
    files = video.get("video_files", [])
    # Sort by resolution descending, prefer 1080p
    candidates = [f for f in files if f.get("width", 0) >= min_width and f.get("file_type") == "video/mp4"]
    if not candidates:
        candidates = [f for f in files if f.get("file_type") == "video/mp4"]
    if not candidates:
        return None
    # Prefer 1920x1080, otherwise highest resolution
    candidates.sort(key=lambda f: abs(f.get("width", 0) - 1920))
    return candidates[0]


def download_clip(url: str, output_path: str) -> str:
    """Download a video file from URL to output_path."""
    resp = requests.get(url, stream=True, timeout=60)
    resp.raise_for_status()
    with open(output_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=65536):
            f.write(chunk)
    return output_path


def trim_and_scale_clip(input_path: str, output_path: str, duration: float, start_offset: float = 2.0) -> str:
    """
    Trim clip to `duration` seconds starting from `start_offset`.
    Scale to 1920x1080, crop to fill if needed.
    """
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start_offset),
        "-i", input_path,
        "-t", str(duration),
        "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-an",  # no audio from stock clip
        "-r", "30",
        output_path,
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


def fetch_scene_video(keywords: str, duration: float, output_path: str, cache_dir: str = None) -> str | None:
    """
    High-level: search Pexels, download best HD clip, trim to duration.
    Returns output_path if successful, None if failed.

    cache_dir: if set, caches raw downloads to avoid re-downloading same clip.
    """
    if not PEXELS_API_KEY:
        print(f"    âš  PEXELS_API_KEY not set â€” skipping video clip for: {keywords}")
        return None

    try:
        videos = search_video(keywords, per_page=5)
        if not videos:
            print(f"    âš  No Pexels results for: {keywords}")
            return None

        # Try videos in order until one works
        for video in videos:
            file_info = best_video_file(video)
            if not file_info:
                continue

            clip_url = file_info["link"]
            raw_path = output_path + ".raw.mp4"
            if cache_dir:
                os.makedirs(cache_dir, exist_ok=True)
                raw_path = os.path.join(cache_dir, f"pexels_{video['id']}.mp4")

            # Download if not cached
            if not os.path.exists(raw_path):
                print(f"    â†“ Downloading Pexels clip ({file_info.get('width')}x{file_info.get('height')}): {keywords}")
                download_clip(clip_url, raw_path)

            # Check clip is long enough
            probe = subprocess.run(
                ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", raw_path],
                capture_output=True, text=True
            )
            clip_duration = float(probe.stdout.strip() or "0")
            if clip_duration < duration + 2.0:
                # Clip too short â€” try next
                if not cache_dir and os.path.exists(raw_path):
                    os.remove(raw_path)
                continue

            trim_and_scale_clip(raw_path, output_path, duration)

            # Clean up raw if not caching
            if not cache_dir and os.path.exists(raw_path):
                os.remove(raw_path)

            print(f"    âœ… Pexels clip ready: {keywords} ({duration:.1f}s)")
            return output_path

        print(f"    âš  All Pexels clips too short for: {keywords}")
        return None

    except Exception as e:
        print(f"    âš  Pexels fetch failed for '{keywords}': {e}")
        return None
