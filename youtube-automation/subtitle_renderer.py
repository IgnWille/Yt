"""
Subtitle Renderer
=================
Renders styled subtitles using HTML/CSS via Playwright (headless Chromium).
Screenshots each subtitle frame as a transparent PNG, then overlays onto video with ffmpeg.

Usage:
    from subtitle_renderer import render_subtitles

    render_subtitles(
        video_path="input.mp4",
        output_path="output.mp4",
        words=[{"word": "hello", "start": 0.0, "end": 0.4}, ...],
        style="default",  # or "highlight" or "minimal"
    )
"""

import os
import json
import subprocess
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright


# ── Subtitle styles ───────────────────────────────────────────────────────────

STYLES = {

    # 1. Clean — subtil, modern, Inter font. Standard dokumentär.
    "clean": {
        "font_family": "'Inter', 'DM Sans', 'Helvetica Neue', sans-serif",
        "font_size": "48px",
        "font_weight": "500",
        "text_color": "#FFFFFF",
        "highlight_color": "#FFD700",
        "outline_color": "#000000",
        "outline_width": "0px",
        "shadow": "0px 2px 14px rgba(0,0,0,0.9)",
        "line_height": "1.4",
        "max_words": 4,
        "bottom_offset": "100px",
        "uppercase": False,
        "pill_bg": "transparent",
    },

    # 2. Pill — halvtransparent bakgrund, ingen outline, Netflix-känsla
    "pill": {
        "font_family": "'Inter', 'DM Sans', sans-serif",
        "font_size": "46px",
        "font_weight": "500",
        "text_color": "#FFFFFF",
        "highlight_color": "#FFD700",
        "outline_color": "#000000",
        "outline_width": "0px",
        "shadow": "none",
        "line_height": "1.4",
        "max_words": 4,
        "bottom_offset": "100px",
        "uppercase": False,
        "pill_bg": "rgba(0,0,0,0.55)",
    },

    # 3. Cinematic — serif, tidlös, BBC/National Geographic-känsla
    "cinematic": {
        "font_family": "'Georgia', 'Times New Roman', serif",
        "font_size": "46px",
        "font_weight": "400",
        "text_color": "#F5F0E8",
        "highlight_color": "#D4A843",
        "outline_color": "#000000",
        "outline_width": "0px",
        "shadow": "0px 2px 18px rgba(0,0,0,0.95), 0px 0px 6px rgba(0,0,0,0.7)",
        "line_height": "1.5",
        "max_words": 5,
        "bottom_offset": "110px",
        "uppercase": False,
        "pill_bg": "transparent",
    },

    # 4. Bold — DM Sans bold, kraftfull men ren, bra för fakta-tunga videos
    "bold": {
        "font_family": "'DM Sans', 'Inter', sans-serif",
        "font_size": "52px",
        "font_weight": "700",
        "text_color": "#FFFFFF",
        "highlight_color": "#FFD700",
        "outline_color": "#000000",
        "outline_width": "0px",
        "shadow": "0px 3px 16px rgba(0,0,0,0.95)",
        "line_height": "1.35",
        "max_words": 4,
        "bottom_offset": "100px",
        "uppercase": False,
        "pill_bg": "transparent",
    },

    # 5. Warm — mjuk beige färg, Georgia italic, berättarkänsla
    "warm": {
        "font_family": "'Georgia', serif",
        "font_size": "46px",
        "font_weight": "400",
        "font_style": "italic",
        "text_color": "#FFF5E0",
        "highlight_color": "#FFB347",
        "outline_color": "#000000",
        "outline_width": "0px",
        "shadow": "0px 2px 20px rgba(0,0,0,0.95)",
        "line_height": "1.5",
        "max_words": 5,
        "bottom_offset": "110px",
        "uppercase": False,
        "pill_bg": "transparent",
    },

    # Keep "default" as alias for clean
    "default": {
        "font_family": "'Inter', 'DM Sans', 'Helvetica Neue', sans-serif",
        "font_size": "48px",
        "font_weight": "500",
        "text_color": "#FFFFFF",
        "highlight_color": "#FFD700",
        "outline_color": "#000000",
        "outline_width": "0px",
        "shadow": "0px 2px 14px rgba(0,0,0,0.9)",
        "line_height": "1.4",
        "max_words": 4,
        "bottom_offset": "100px",
        "uppercase": False,
        "pill_bg": "transparent",
    },
}


# ── HTML template ─────────────────────────────────────────────────────────────

def _build_html(words_chunk: list[dict], current_word_idx: int, style: dict, video_w: int, video_h: int) -> str:
    """Build HTML for a subtitle frame with current word highlighted."""
    
    font = style["font_family"]
    size = style["font_size"]
    weight = style["font_weight"]
    color = style["text_color"]
    highlight = style["highlight_color"]
    outline = style["outline_color"]
    outline_w = style["outline_width"]
    shadow = style["shadow"]
    bottom = style["bottom_offset"]

    # Build word spans
    spans = []
    for i, w in enumerate(words_chunk):
        word_text = w["word"].strip()
        if i == current_word_idx:
            # Current word: highlight color
            spans.append(f'<span class="word current">{word_text}</span>')
        else:
            spans.append(f'<span class="word">{word_text}</span>')

    words_html = " ".join(spans)

    uppercase = style.get("uppercase", False)
    pill_bg = style.get("pill_bg", "transparent")
    text_transform = "uppercase" if uppercase else "none"

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=DM+Sans:wght@400;500&display=swap" rel="stylesheet">
<style>
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  html, body {{
    width: {video_w}px;
    height: {video_h}px;
    background: transparent;
    overflow: hidden;
  }}
  .subtitle-container {{
    position: absolute;
    bottom: {bottom};
    left: 0;
    right: 0;
    text-align: center;
    padding: 0 80px;
  }}
  .pill {{
    display: inline-block;
    background: {pill_bg};
    border-radius: 12px;
    padding: 8px 24px;
  }}
  .word {{
    display: inline;
    font-family: {font};
    font-size: {size};
    font-weight: {weight};
    color: {color};
    line-height: {style["line_height"]};
    -webkit-text-stroke: {outline_w} {outline};
    text-shadow: {shadow};
    white-space: pre-wrap;
    letter-spacing: 0.04em;
    text-transform: {text_transform};
    margin: 0 5px;
  }}
  .word.current {{
    color: {highlight};
  }}
</style>
</head>
<body>
  <div class="subtitle-container">
    <div class="pill">
      <p>{words_html}</p>
    </div>
  </div>
</body>
</html>"""


# ── SRT HTML builder ─────────────────────────────────────────────────────────

def _build_srt_html(text: str, style: dict, video_w: int, video_h: int) -> str:
    """Build HTML for a full SRT subtitle block (no word highlighting)."""
    font = style["font_family"]
    size = style["font_size"]
    weight = style["font_weight"]
    color = style["text_color"]
    outline = style["outline_color"]
    outline_w = style["outline_width"]
    shadow = style["shadow"]
    bottom = style["bottom_offset"]
    uppercase = style.get("uppercase", False)
    pill_bg = style.get("pill_bg", "transparent")
    font_style = style.get("font_style", "normal")
    text_transform = "uppercase" if uppercase else "none"

    text_html = text.replace("\n", "<br>")

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:ital,wght@0,400;0,500;0,700;1,400&family=DM+Sans:ital,wght@0,400;0,500;0,700;1,400&display=swap" rel="stylesheet">
<style>
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  html, body {{
    width: {video_w}px;
    height: {video_h}px;
    background: transparent;
    overflow: hidden;
  }}
  .subtitle-container {{
    position: absolute;
    bottom: {bottom};
    left: 0;
    right: 0;
    text-align: center;
    padding: 0 80px;
  }}
  .pill {{
    display: inline-block;
    background: {pill_bg};
    border-radius: 14px;
    padding: 10px 32px;
  }}
  .text {{
    font-family: {font};
    font-size: {size};
    font-weight: {weight};
    font-style: {font_style};
    color: {color};
    line-height: {style["line_height"]};
    -webkit-text-stroke: {outline_w} {outline};
    text-shadow: {shadow};
    letter-spacing: 0.03em;
    text-transform: {text_transform};
  }}
</style>
</head>
<body>
  <div class="subtitle-container">
    <div class="pill">
      <p class="text">{text_html}</p>
    </div>
  </div>
</body>
</html>"""


# ── Screenshot with Playwright ────────────────────────────────────────────────

def _screenshot_html(html: str, output_png: str, video_w: int, video_h: int):
    """Render HTML to transparent PNG using headless Chromium."""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": video_w, "height": video_h})
        page.set_content(html)
        page.screenshot(path=output_png, omit_background=True)
        browser.close()


# ── Group words into chunks ───────────────────────────────────────────────────

def _group_words_into_chunks(words: list[dict], max_words: int) -> list[dict]:
    """
    Group words into display chunks of max_words.
    Returns list of {words: [...], start: float, end: float, current_indices: [...]}
    Each entry = one 'subtitle block' shown on screen.
    """
    chunks = []
    i = 0
    while i < len(words):
        chunk_words = words[i:i + max_words]
        chunk_start = chunk_words[0]["start"]
        chunk_end = chunk_words[-1]["end"]
        
        # For each word in chunk, create a frame where that word is highlighted
        for j, word in enumerate(chunk_words):
            chunks.append({
                "words": chunk_words,
                "current_idx": j,
                "start": word["start"],
                "end": word["end"],
            })
        i += max_words
    return chunks


# ── Main render function ──────────────────────────────────────────────────────

def render_subtitles(
    video_path: str,
    output_path: str,
    words: list[dict],
    style_name: str = "default",
    video_w: int = 1920,
    video_h: int = 1080,
) -> str:
    """
    Render subtitles onto video with word-by-word highlighting.
    
    Args:
        video_path: Input video file
        output_path: Output video file
        words: List of {word, start, end} dicts (from Whisper)
        style_name: "default", "highlight", or "minimal"
        video_w/h: Video dimensions
    
    Returns:
        output_path
    """
    style = STYLES.get(style_name, STYLES["default"])
    max_words = style["max_words"]
    
    print(f"  [subtitles] Rendering {len(words)} words with style '{style_name}'...")
    
    # Group words into display chunks with per-word highlighting
    chunks = _group_words_into_chunks(words, max_words)
    
    tmpdir = tempfile.mkdtemp(prefix="subtitles_")
    
    # Generate PNG for each unique word chunk state
    # Build ffmpeg overlay filter with timing
    overlay_inputs = []
    overlay_filters = []
    input_idx = 1  # video is input 0
    
    print(f"  [subtitles] Generating {len(chunks)} subtitle frames...")
    
    for ci, chunk in enumerate(chunks):
        png_path = os.path.join(tmpdir, f"sub_{ci:04d}.png")
        
        html = _build_html(
            words_chunk=chunk["words"],
            current_word_idx=chunk["current_idx"],
            style=style,
            video_w=video_w,
            video_h=video_h,
        )
        
        _screenshot_html(html, png_path, video_w, video_h)
        overlay_inputs.extend(["-i", png_path])
        
        start = chunk["start"]
        end = chunk["end"]
        
        # Build overlay filter: show this PNG from start to end
        if ci == 0:
            prev = "[0:v]"
        else:
            prev = f"[v{ci-1}]"
        
        out = f"[v{ci}]"
        overlay_filters.append(
            f"{prev}[{input_idx}:v]overlay=0:0:enable='between(t,{start:.3f},{end:.3f})'{out}"
        )
        input_idx += 1
    
    # Build final ffmpeg command
    filter_complex = ";".join(overlay_filters)
    last_out = f"[v{len(chunks)-1}]"
    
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
    
    print(f"  [subtitles] Compositing with ffmpeg...")
    subprocess.run(cmd, capture_output=True, check=True)
    
    # Cleanup
    import shutil
    shutil.rmtree(tmpdir, ignore_errors=True)
    
    print(f"  [subtitles] Done: {output_path}")
    return output_path


# ── Standalone test ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    from dotenv import load_dotenv
    load_dotenv("config.env", override=True)
    
    # Quick test: render a subtitle PNG and show it
    style = STYLES["default"]
    
    test_words = [
        {"word": "Frankincense", "start": 0.0, "end": 0.5},
        {"word": "was", "start": 0.5, "end": 0.7},
        {"word": "one", "start": 0.7, "end": 0.9},
        {"word": "of", "start": 0.9, "end": 1.0},
    ]
    
    html = _build_html(test_words, current_word_idx=0, style=style, video_w=1920, video_h=1080)
    _screenshot_html(html, "test_subtitle.png", 1920, 1080)
    print("Saved: test_subtitle.png")
    os.system("start test_subtitle.png")
