"""Resume Johanna pipeline from existing script — AI images only, no stock, no Kling."""
import os, sys, json
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from dotenv import load_dotenv
load_dotenv("config_johanna.env", override=True)

# Override after load_dotenv so these win
os.environ["MEDIA_MODE"] = "images"
os.environ["KLING_COLD_OPEN"] = "false"
os.environ["MAX_STOCK_VIDEOS"] = "0"
os.environ["MAX_STOCK_PHOTOS"] = "0"
os.environ["PROMPT_PROFILE"] = "johanna"
os.environ["IMAGE_BASE_STYLE"] = "dark cinematic aesthetic, dark blue and grey tones, low light, shadows, silhouettes, night city atmosphere, melancholic and reflective mood, film grain, slow motion feel, emotional depth"

PROJECT_DIR = "./output/c847bb4e"

from pipeline import YouTubePipeline
p = YouTubePipeline()

# Load existing script
with open(os.path.join(PROJECT_DIR, "script.json"), encoding="utf-8") as f:
    script = json.load(f)

# Step 3: Plan scenes
scenes = p.plan_scenes(script)
with open(os.path.join(PROJECT_DIR, "scenes.json"), "w", encoding="utf-8") as f:
    json.dump(scenes, f, indent=2, ensure_ascii=False)

voiceover_path = os.path.join(PROJECT_DIR, "voiceover.mp3")
image_dir = os.path.join(PROJECT_DIR, "images_aionly")
os.makedirs(image_dir, exist_ok=True)

# Distribute timing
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

# No stock media — go straight to AI images
p.generate_images(scenes, image_dir)

# Assemble
output_path = os.path.join(PROJECT_DIR, "final_aionly.mp4")
p.assemble_video(voiceover_path, scenes, image_dir, output_path)

print(f"\nDone! Video: {output_path}")
