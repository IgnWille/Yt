"""Generic launcher — edit topic and settings before running."""
import os, sys, json
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from dotenv import load_dotenv
load_dotenv("config_wille.env", override=True)

# --- EDIT THESE ---
TOPIC = "20 Forbidden Mushrooms That Rebuild Your Brain and Conquer Disease"
DURATION_MIN = 35
VIDEO_TYPE = "documentary"
VISUAL_FOCUS = "dark dramatic ancient forest, mushrooms growing on ancient trees and forest floor, mycelium networks glowing underground, moss and roots, moody cinematic nature, deep shadows and god rays through forest canopy, macro mushroom photography"
# ------------------

os.environ["VIDEO_TYPE"] = VIDEO_TYPE
os.environ["VISUAL_FOCUS"] = VISUAL_FOCUS
os.environ["VIDEO_TARGET_PCT"] = "50"

from pipeline import YouTubePipeline
pipeline = YouTubePipeline()
result = pipeline.run(
    topic=TOPIC,
    duration_min=DURATION_MIN,
)
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
print(json.dumps(result, indent=2, ensure_ascii=False))
