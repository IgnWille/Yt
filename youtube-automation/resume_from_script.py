"""Resume pipeline from scene planning — reuse existing script + voiceover."""
import os, sys, json
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from dotenv import load_dotenv
load_dotenv("config.env", override=True)

PROJECT_DIR = "./output/2da1291a"

from pipeline import YouTubePipeline
p = YouTubePipeline()

# Load existing script
with open(os.path.join(PROJECT_DIR, "script.json"), encoding="utf-8") as f:
    script = json.load(f)

# Step 3: Plan scenes (batched)
scenes = p.plan_scenes(script)
with open(os.path.join(PROJECT_DIR, "scenes.json"), "w", encoding="utf-8") as f:
    json.dump(scenes, f, indent=2, ensure_ascii=False)

voiceover_path = os.path.join(PROJECT_DIR, "voiceover.mp3")
image_dir = os.path.join(PROJECT_DIR, "images")
os.makedirs(image_dir, exist_ok=True)

# Step 5: Distribute timing + fetch stock media
from assembler.assembler import VideoAssembler
assembler_tmp = VideoAssembler(
    resolution=os.getenv("VIDEO_RESOLUTION", "1920x1080"),
    fps=int(os.getenv("VIDEO_FPS", "30")),
    font_path=os.getenv("FONT_PATH", "C:/Windows/Fonts/arial.ttf"),
    font_size=int(os.getenv("FONT_SIZE", "48")),
)
duration_audio = assembler_tmp.get_audio_duration(voiceover_path)
words = assembler_tmp.analyze_speech(voiceover_path)
scenes = assembler_tmp.distribute_scenes_smart(scenes, duration_audio, words)

KB_EFFECTS = ["zoom_in","pan_right","zoom_out","pan_left","pan_up","zoom_in","pan_down","pan_right","zoom_out","pan_left","zoom_in","pan_up","static","pan_down"]
for i, scene in enumerate(scenes):
    scene["ken_burns"] = KB_EFFECTS[i % len(KB_EFFECTS)]

video_target_pct = int(os.getenv("VIDEO_TARGET_PCT", "50"))
scenes = p.fetch_stock_media(scenes, image_dir, video_target_pct)

with open(os.path.join(PROJECT_DIR, "scenes.json"), "w", encoding="utf-8") as f:
    json.dump(scenes, f, indent=2, ensure_ascii=False)

# Step 5b: Generate AI images
p.generate_images(scenes, image_dir)

# Step 6: Assemble
output_path = os.path.join(PROJECT_DIR, "final_v3.mp4")
p.assemble_video(voiceover_path, scenes, image_dir, output_path)

print(f"\nDone! Video: {output_path}")
