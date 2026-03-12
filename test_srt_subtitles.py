import os, subprocess
from dotenv import load_dotenv
load_dotenv("config.env", override=True)
from subtitle_generator import generate_srt, render_srt_onto_video

# Create 10s black test video
subprocess.run([
    "ffmpeg", "-y",
    "-f", "lavfi", "-i", "color=c=black:size=1920x1080:rate=30",
    "-t", "10", "-c:v", "libx264", "-preset", "fast",
    "test_sub_base.mp4"
], capture_output=True, check=True)
print("Base clip created")

# Simulate Whisper words
words = [
    {"word": "Frankincense", "start": 0.5, "end": 1.0},
    {"word": "was", "start": 1.0, "end": 1.3},
    {"word": "one", "start": 1.3, "end": 1.6},
    {"word": "of", "start": 1.6, "end": 1.8},
    {"word": "the", "start": 2.0, "end": 2.2},
    {"word": "most", "start": 2.2, "end": 2.5},
    {"word": "precious", "start": 2.5, "end": 3.0},
    {"word": "substances", "start": 3.0, "end": 3.6},
    {"word": "in", "start": 3.8, "end": 4.0},
    {"word": "the", "start": 4.0, "end": 4.2},
    {"word": "ancient", "start": 4.2, "end": 4.7},
    {"word": "world", "start": 4.7, "end": 5.2},
    {"word": "Kings", "start": 5.5, "end": 5.9},
    {"word": "traded", "start": 5.9, "end": 6.3},
    {"word": "it", "start": 6.3, "end": 6.5},
    {"word": "and", "start": 6.7, "end": 6.9},
    {"word": "priests", "start": 6.9, "end": 7.3},
    {"word": "burned", "start": 7.3, "end": 7.7},
    {"word": "it", "start": 7.7, "end": 7.9},
    {"word": "in", "start": 8.0, "end": 8.2},
    {"word": "temples", "start": 8.2, "end": 8.8},
]

# Generate SRT with Claude
srt_entries = generate_srt(words, audio_duration=10.0)

# Render onto video
render_srt_onto_video(
    video_path="test_sub_base.mp4",
    output_path="test_srt_final.mp4",
    srt_entries=srt_entries,
    style_name="default",
)

print("Done!")
