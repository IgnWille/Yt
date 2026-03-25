"""
Reassemble video with stock media using existing voiceover + images.
Usage: py -3.11 assemble_with_stock.py ./output/aac539a4 60
"""
import sys, json, os
from dotenv import load_dotenv
load_dotenv("config.env")

project = sys.argv[1] if len(sys.argv) > 1 else "./output/aac539a4"
video_pct = int(sys.argv[2]) if len(sys.argv) > 2 else 60

# Set video target via env so assemble_video picks it up internally
os.environ["VIDEO_TARGET_PCT"] = str(video_pct)

from pipeline import YouTubePipeline

with open(os.path.join(project, "scenes.json"), encoding="utf-8") as f:
    scenes = json.load(f)

voiceover_path = os.path.join(project, "voiceover.mp3")
image_dir = os.path.join(project, "images")
output_path = os.path.join(project, "final_with_stock.mp4")

pipeline = YouTubePipeline()

print(f"Assembling with {video_pct}% video target...")
pipeline.assemble_video(voiceover_path, scenes, image_dir, output_path)

print(f"\nDone! {output_path}")
