import os, subprocess
from dotenv import load_dotenv
load_dotenv("config.env", override=True)
from subtitle_renderer import STYLES, _build_srt_html, _screenshot_html

test_text = "Frankincense was one of\nthe most precious substances"

for style_name, style in STYLES.items():
    if style_name == "default":
        continue
    out = f"test_style_{style_name}.png"
    html = _build_srt_html(test_text, style, 1920, 1080)
    _screenshot_html(html, out, 1920, 1080)
    print(f"Saved: {out}")
