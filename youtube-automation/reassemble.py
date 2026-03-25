"""Reassemble video from existing project files - normalize all clips first."""
import os, json, sys, shutil, subprocess, re
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, '.')
import imageio_ffmpeg
ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

project_dir = 'C:/Users/wille/.openclaw/workspace/youtube-automation/output/48146d71'
scenes = json.load(open(f'{project_dir}/scenes.json', encoding='utf-8'))
voiceover = f'{project_dir}/voiceover.mp3'
clips_dir = f'{project_dir}/clips_norm'
os.makedirs(clips_dir, exist_ok=True)
concat_path = f'{project_dir}/concat2.mp4'
output_path = f'{project_dir}/final_fixed2.mp4'

clips = []
print(f'Processing {len(scenes)} scenes...')

for i, scene in enumerate(scenes):
    clip = os.path.join(clips_dir, f'clip_{i:04d}.mp4')
    media_type = scene.get('media_type', 'ai')
    media_path = scene.get('media_path')

    if media_path and not os.path.isabs(media_path):
        media_path = os.path.abspath(media_path)

    src = None
    if media_type == 'video' and media_path and os.path.exists(media_path):
        src = media_path
    else:
        img = os.path.join(project_dir, 'images', f"{scene['scene_id']}.png")
        if os.path.exists(img):
            src = img  # will handle below

    if src is None:
        print(f'  SKIP {i}: no source')
        continue

    try:
        duration = scene.get('duration', 5.0)
        if src.endswith('.png'):
            # Image to video with Ken Burns
            r = subprocess.run([
                ffmpeg, '-y', '-loop', '1', '-i', src,
                '-t', str(duration),
                '-vf', 'scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080',
                '-c:v', 'libx264', '-preset', 'fast', '-pix_fmt', 'yuv420p', '-r', '30',
                '-an', clip
            ], capture_output=True, text=True)
        else:
            # Normalize video to 1920x1080 30fps
            r = subprocess.run([
                ffmpeg, '-y', '-i', src,
                '-vf', 'scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080',
                '-c:v', 'libx264', '-preset', 'fast', '-pix_fmt', 'yuv420p', '-r', '30',
                '-an', clip
            ], capture_output=True, text=True)

        if r.returncode == 0:
            clips.append(clip)
        else:
            print(f'  ERR {i}: {r.stderr[-200:]}')
    except Exception as e:
        print(f'  ERR {i}: {e}')

    if (i+1) % 10 == 0:
        print(f'  {i+1}/{len(scenes)} clips ready')

print(f'Total clips: {len(clips)}/{len(scenes)}')

# Concat with copy (all same format now)
concat_file = concat_path + '.txt'
with open(concat_file, 'w') as f:
    for c in clips:
        f.write(f"file '{c.replace(os.sep, '/')}'\n")

r = subprocess.run([ffmpeg, '-y', '-f', 'concat', '-safe', '0', '-i', concat_file, '-c', 'copy', concat_path], capture_output=True, text=True)
os.remove(concat_file)
m = re.search(r'Duration:\s*(\S+)', subprocess.run([ffmpeg, '-i', concat_path], capture_output=True, text=True).stderr)
print(f'Concat duration: {m.group(1) if m else "unknown"}')

# Mix audio
r2 = subprocess.run([
    ffmpeg, '-y', '-i', concat_path, '-i', voiceover,
    '-filter_complex', '[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[a]',
    '-map', '0:v', '-map', '[a]',
    '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
    '-shortest', output_path
], capture_output=True, text=True)

m2 = re.search(r'Duration:\s*(\S+)', subprocess.run([ffmpeg, '-i', output_path], capture_output=True, text=True).stderr)
print(f'Final duration: {m2.group(1) if m2 else "unknown"}')
print(f'Done! {output_path}')
