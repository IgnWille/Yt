"""Mushroom channel launcher — medicinal mushrooms niche."""
import os, json
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from dotenv import load_dotenv
load_dotenv("config.env", override=True)

os.environ["IMAGE_BASE_STYLE"] = "dark ancient forest atmosphere, soft moonlight filtering through tree canopy, bioluminescent glow, mystical ground fog, cinematic lighting, no harsh sunlight, photorealistic, 8K"
os.environ["VIDEO_TYPE"] = "factual"
os.environ["VISUAL_FOCUS"] = "medicinal mushrooms close-up, ancient dark forest, fungi on tree bark, lion's mane, reishi, chaga, cordyceps, bioluminescent mushrooms, forest floor moss, nature macro photography — NO people, NO humans, NO scientists, NO researchers"
os.environ["VIDEO_TARGET_PCT"] = "50"

from pipeline import YouTubePipeline
pipeline = YouTubePipeline()
result = pipeline.run(
    topic="20 Medicinal Mushrooms That Reverse Aging",
    duration_min=5,
)
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
print(json.dumps(result, indent=2, ensure_ascii=False))
