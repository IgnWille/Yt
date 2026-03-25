"""Replace a specific scene's media and reassemble — only re-renders that scene."""
import os, sys, json, shutil
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from dotenv import load_dotenv
load_dotenv("config.env", override=True)

# ---- EDIT THESE ----
PROJECT_DIR   = "./output/2da1291a"
SCENE_ID      = 1          # which scene to replace (1-based)
NEW_MEDIA     = ""         # path to new image or video file
OUTPUT_NAME   = "final_v5.mp4"
# --------------------

with open(os.path.join(PROJECT_DIR, "scenes.json"), encoding="utf-8") as f:
    scenes = json.load(f)

# Find and update the scene
for scene in scenes:
    if scene["scene_id"] == SCENE_ID:
        scene["media_path"] = os.path.abspath(NEW_MEDIA) if NEW_MEDIA else scene["media_path"]
        scene["media_type"] = "video" if NEW_MEDIA.endswith((".mp4", ".mov")) else "photo" if NEW_MEDIA.endswith((".jpg", ".png")) else scene["media_type"]
        scene["dirty"] = True  # force re-render
        print(f"Scene {SCENE_ID} updated: {scene['media_type']} -> {scene['media_path']}")
        break

# Save updated scenes
with open(os.path.join(PROJECT_DIR, "scenes.json"), "w", encoding="utf-8") as f:
    json.dump(scenes, f, indent=2, ensure_ascii=False)

# Delete cached clip for this scene
scene_idx = SCENE_ID - 1
cached = os.path.join(PROJECT_DIR, "images", ".clip_cache", f"clip_{scene_idx:04d}.mp4")
if os.path.exists(cached):
    os.remove(cached)
    print(f"Cleared cache for scene {SCENE_ID}")

# Reassemble
from pipeline import YouTubePipeline
p = YouTubePipeline()
output_path = os.path.join(PROJECT_DIR, OUTPUT_NAME)
result = p.assemble_video(
    voiceover_path=os.path.join(PROJECT_DIR, "voiceover.mp3"),
    scenes=scenes,
    image_dir=os.path.join(PROJECT_DIR, "images"),
    output_path=output_path,
)
print(f"\nDone! {output_path}")
