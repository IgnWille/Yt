"""
Subtitle Generator
==================
Takes Whisper word-level timestamps and generates clean documentary-style
SRT subtitles using Claude, then renders them onto video.
"""

import os
import re
import subprocess
import tempfile
from dotenv import load_dotenv
load_dotenv("config.env", override=True)


SUBTITLE_PROMPT = """You are a professional documentary subtitle editor. Your task is to convert spoken dialogue into high-quality cinematic subtitles in a modern documentary style.

Style guidelines:
- Use short, clear sentences.
- Break subtitles naturally where humans pause.
- Maximum 2 lines per subtitle.
- Maximum ~42 characters per line.
- Prioritize readability and pacing over literal transcription.
- Remove filler words like "um", "uh", "you know", unless meaningful.
- Keep the tone calm, cinematic, and natural.

Formatting:
- Use sentence case (not ALL CAPS).
- Avoid unnecessary punctuation.
- Use ellipsis (…) only when a thought trails off.
- Use dashes (—) for interruptions or dialogue shifts.

Timing rules:
- Minimum subtitle duration: ~1 second
- Maximum subtitle duration: ~6 seconds
- Keep reading speed comfortable (≈15–17 characters per second).
- Align subtitles with natural speech pauses.

Narrative style:
- Subtitles should feel like a high-end documentary (Netflix, BBC, National Geographic style).
- Prefer clarity and impact over exact word-for-word transcription.

Output format: Return subtitles in SRT format ONLY. No explanations, no markdown, just the SRT content."""


def _words_to_transcript(words: list[dict]) -> str:
    """Convert word list to a timed transcript string for Claude."""
    lines = []
    for w in words:
        lines.append(f"[{w['start']:.2f}] {w['word']}")
    return "\n".join(lines)


def _parse_srt(srt_text: str) -> list[dict]:
    """Parse SRT format into list of {index, start, end, text} dicts."""
    entries = []
    blocks = re.split(r"\n\n+", srt_text.strip())

    for block in blocks:
        lines = block.strip().splitlines()
        if len(lines) < 3:
            continue
        try:
            index = int(lines[0].strip())
            times = lines[1].strip()
            text = "\n".join(lines[2:]).strip()

            # Parse timecodes: 00:00:01,234 --> 00:00:03,456
            match = re.match(
                r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)",
                times
            )
            if not match:
                continue

            def to_seconds(h, m, s, ms):
                return int(h)*3600 + int(m)*60 + int(s) + int(ms)/1000

            start = to_seconds(*match.groups()[:4])
            end = to_seconds(*match.groups()[4:])

            entries.append({
                "index": index,
                "start": start,
                "end": end,
                "text": text,
            })
        except (ValueError, IndexError):
            continue

    return entries


def generate_srt(words: list[dict], audio_duration: float) -> list[dict]:
    """
    Use Claude to generate clean documentary SRT subtitles from Whisper words.
    Returns list of {index, start, end, text} dicts.
    """
    import anthropic
    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    transcript = _words_to_transcript(words)
    user_msg = f"Audio duration: {audio_duration:.1f} seconds\n\nWord timestamps:\n{transcript}"

    print("  [subtitles] Generating documentary SRT with Claude...")
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=4000,
        system=SUBTITLE_PROMPT,
        messages=[{"role": "user", "content": user_msg}],
    )

    srt_text = response.content[0].text
    entries = _parse_srt(srt_text)
    print(f"  [subtitles] Generated {len(entries)} subtitle blocks")
    return entries


def render_srt_onto_video(
    video_path: str,
    output_path: str,
    srt_entries: list[dict],
    style_name: str = "default",
    video_w: int = 1920,
    video_h: int = 1080,
) -> str:
    """
    Render SRT subtitles onto video using Playwright + ffmpeg overlay.
    """
    from subtitle_renderer import STYLES, _build_srt_html, _screenshot_html

    style = STYLES.get(style_name, STYLES["default"])
    tmpdir = tempfile.mkdtemp(prefix="srt_render_")

    overlay_inputs = []
    overlay_filters = []
    input_idx = 1

    print(f"  [subtitles] Rendering {len(srt_entries)} subtitle blocks...")

    for i, entry in enumerate(srt_entries):
        png_path = os.path.join(tmpdir, f"srt_{i:04d}.png")
        html = _build_srt_html(entry["text"], style, video_w, video_h)
        _screenshot_html(html, png_path, video_w, video_h)

        overlay_inputs.extend(["-i", png_path])
        start = entry["start"]
        end = entry["end"]

        prev = "[0:v]" if i == 0 else f"[v{i-1}]"
        out = f"[v{i}]"
        overlay_filters.append(
            f"{prev}[{input_idx}:v]overlay=0:0:enable='between(t,{start:.3f},{end:.3f})'{out}"
        )
        input_idx += 1

    filter_complex = ";".join(overlay_filters)
    last_out = f"[v{len(srt_entries)-1}]"

    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        *overlay_inputs,
        "-filter_complex", filter_complex,
        "-map", last_out,
        "-map", "0:a?",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "copy",
        output_path,
    ]

    print("  [subtitles] Compositing with ffmpeg...")
    subprocess.run(cmd, capture_output=True, check=True)

    import shutil
    shutil.rmtree(tmpdir, ignore_errors=True)

    print(f"  [subtitles] Done: {output_path}")
    return output_path
