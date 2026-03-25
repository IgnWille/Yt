"""Quick fix: reassemble video without subtitles."""
from assembler.assembler import VideoAssembler
import json, os, tempfile, shutil

import sys
project = sys.argv[1] if len(sys.argv) > 1 else './output/779ad37d'
with open(os.path.join(project, 'scenes.json')) as f:
    scenes = json.load(f)

a = VideoAssembler()
voiceover = os.path.join(project, 'voiceover.mp3')
images_dir = os.path.join(project, 'images')
duration = a.get_audio_duration(voiceover)

# Filter valid images
valid = []
for s in scenes:
    img = os.path.join(images_dir, f"{s['scene_id']}.png")
    if os.path.exists(img) and os.path.getsize(img) > 1000:
        valid.append(s)

print(f"Valid scenes: {len(valid)}, Duration: {duration:.1f}s")

# Smart timing: Whisper speech analysis + content analysis
words = a.analyze_speech(voiceover)
mapped = a.distribute_scenes_smart(valid, duration, words)

# Assign varied Ken Burns effects — ~7% static (1 per 14)
KB_EFFECTS = [
    "zoom_in", "pan_right", "zoom_out", "pan_left",
    "pan_up", "zoom_in", "pan_down", "pan_right",
    "zoom_out", "pan_left", "zoom_in", "pan_up",
    "static", "pan_down"
]
for i, scene in enumerate(mapped):
    scene["ken_burns"] = KB_EFFECTS[i % len(KB_EFFECTS)]

tmpdir = tempfile.mkdtemp(prefix='yt_fix_')
clips = []

print("Generating clips...")
for i, scene in enumerate(mapped):
    img = os.path.join(images_dir, f"{scene['scene_id']}.png")
    clip = os.path.join(tmpdir, f'clip_{i:04d}.mp4')
    try:
        a.generate_scene_clip(scene, img, clip)
        clips.append(clip)
        if (i + 1) % 10 == 0:
            print(f"  {i + 1}/{len(mapped)} clips")
    except Exception as e:
        print(f"  Failed {i}: {e}")

print(f"Generated {len(clips)} clips")

concat = os.path.join(tmpdir, 'concat.mp4')
a.concatenate_clips(clips, concat)

output = os.path.join(project, 'final_v2.mp4')
a.mix_audio(concat, voiceover, output)
print(f"\nDone! Open with: start .\\output\\a01dad91\\final_v2.mp4")

shutil.rmtree(tmpdir, ignore_errors=True)
