"""
Music Selector
==============
Uses Claude to pick the most fitting background music track
from the local music library, then mixes it into the video.
"""

import os
import subprocess
import json
from pathlib import Path
from dotenv import load_dotenv
load_dotenv("config.env", override=True)


MUSIC_DIR = os.path.join(os.path.dirname(__file__), "music")


def get_track_list() -> list[str]:
    """Return list of available music filenames."""
    supported = (".mp3", ".wav", ".m4a", ".ogg", ".flac")
    return [f for f in os.listdir(MUSIC_DIR) if f.lower().endswith(supported)]


def pick_track(topic: str, style: str = "") -> str:
    """
    Use Claude to pick the best track from the library for the given topic.
    Returns full path to the chosen track.
    """
    import anthropic
    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    tracks = get_track_list()
    if not tracks:
        raise FileNotFoundError(f"No music files found in {MUSIC_DIR}")

    # Load descriptions if available
    library_json = os.path.join(MUSIC_DIR, "library.json")
    descriptions = {}
    if os.path.exists(library_json):
        with open(library_json, encoding="utf-8") as f:
            descriptions = json.load(f)

    track_list = "\n".join(
        f"- {t}: {descriptions.get(t, 'no description')}" for t in tracks
    )

    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=100,
        system="You pick the most fitting background music track for a YouTube documentary video. Return ONLY the exact filename, nothing else.",
        messages=[{"role": "user", "content": f"Video topic: {topic}\nStyle: {style}\n\nAvailable tracks:\n{track_list}"}]
    )

    chosen = response.content[0].text.strip()

    # Verify it exists
    if chosen not in tracks:
        # Fuzzy match — find closest
        for t in tracks:
            if chosen.lower() in t.lower() or t.lower() in chosen.lower():
                chosen = t
                break
        else:
            chosen = tracks[0]  # fallback to first track

    print(f"  [music] Selected: {chosen}")
    return os.path.join(MUSIC_DIR, chosen)


def mix_music(
    video_path: str,
    output_path: str,
    track_path: str,
    volume: float = 0.12,
    fade_in: float = 2.0,
    fade_out: float = 3.0,
) -> str:
    """
    Mix background music into video at given volume.
    Loops music if shorter than video, fades in/out smoothly.
    """
    # Get video duration
    probe = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", video_path],
        capture_output=True, text=True
    )
    video_duration = float(probe.stdout.strip())
    fade_out_start = max(0, video_duration - fade_out)

    print(f"  [music] Mixing at {int(volume*100)}% volume, duration: {video_duration:.1f}s")

    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-stream_loop", "-1", "-i", track_path,  # loop music indefinitely
        "-filter_complex",
        f"[1:a]volume={volume},afade=t=in:d={fade_in},afade=t=out:st={fade_out_start:.1f}:d={fade_out}[music];"
        f"[0:a][music]amix=inputs=2:duration=first:dropout_transition=2[aout]",
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        "-t", str(video_duration),
        output_path,
    ]

    subprocess.run(cmd, capture_output=True, check=True)
    print(f"  [music] Done: {output_path}")
    return output_path


if __name__ == "__main__":
    # Test: pick and mix music for the biblical herbs video
    topic = "20 Powerful Biblical Herbs and Their Healing Benefits — ancient, mysterious, calm documentary"
    style = "cinematic biblical herbal medicine, warm natural light, documentary"

    track = pick_track(topic, style)
    mix_music(
        video_path="output/1899b31b/final.mp4",
        output_path="output/1899b31b/final_music.mp4",
        track_path=track,
    )
    print("Open with:")
    print(r'& "C:\Program Files\VideoLAN\VLC\vlc.exe" output\1899b31b\final_music.mp4')
