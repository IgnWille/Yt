"""Johanna's channel — love theory & relationship problems."""
import os, json
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from dotenv import load_dotenv
load_dotenv("config_johanna.env", override=True)

# Overrides — must be after load_dotenv
os.environ["PROMPT_PROFILE"] = "johanna"
os.environ["IMAGE_BASE_STYLE"] = "dark cinematic aesthetic, dark blue and grey tones, low light, shadows, silhouettes, night city atmosphere, melancholic and reflective mood, film grain, slow motion feel, emotional depth"
os.environ["VIDEO_TYPE"] = "storytelling"
os.environ["VISUAL_FOCUS"] = "lone silhouettes from behind, empty city streets at night, rain on windows, phone screens in dark rooms, empty benches, reflections in glass, night atmosphere — NO faces, NO bright or warm lighting, NO couples posed"
os.environ["VIDEO_TARGET_PCT"] = "50"
os.environ["MODE"] = "elevenlabs"
os.environ["KLING_COLD_OPEN"] = "true"
os.environ["KLING_COLD_OPEN_SCENES"] = "4"
os.environ["MEDIA_MODE"] = "mixed"
os.environ["MAX_STOCK_VIDEOS"] = "999"
os.environ["MAX_STOCK_PHOTOS"] = "999"
os.environ["MAX_FLUX_IMAGES"] = "0"

from pipeline import YouTubePipeline
pipeline = YouTubePipeline()
result = pipeline.run(
    topic="Why You Can't Forget Them",
    duration_min=30,
)
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
print(json.dumps(result, indent=2, ensure_ascii=False))
