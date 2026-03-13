import os, requests, subprocess
from dotenv import load_dotenv
load_dotenv("config.env", override=True)
import anthropic

# Step 1: Claude picks search keyword
client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
response = client.messages.create(
    model="claude-sonnet-4-20250514",
    max_tokens=20,
    system="Pick a single Jamendo music search keyword for a documentary video. Return ONLY 1-2 words.",
    messages=[{"role": "user", "content": "Video: Ancient Biblical Herbs — calm, mysterious, historical documentary."}]
)
keyword = response.content[0].text.strip()
print(f"Music keyword: {keyword}")

# Step 2: Search Jamendo (no API key needed for basic search)
resp = requests.get(
    "https://api.jamendo.com/v3.0/tracks/",
    params={
        "client_id": "b6747d04",  # Jamendo public demo client_id
        "format": "json",
        "limit": 5,
        "search": keyword,
        "tags": "ambient+instrumental",
        "audioformat": "mp31",
        "include": "musicinfo",
        "fuzzytags": 1,
    },
    timeout=15,
)
data = resp.json()
tracks = data.get("results", [])

if not tracks:
    print("Trying fallback: 'meditation ambient'...")
    resp = requests.get(
        "https://api.jamendo.com/v3.0/tracks/",
        params={
            "client_id": "b6747d04",
            "format": "json",
            "limit": 5,
            "tags": "meditation+ambient",
            "audioformat": "mp31",
        },
        timeout=15,
    )
    tracks = resp.json().get("results", [])

if not tracks:
    print("No tracks found!")
    exit()

track = tracks[0]
music_url = track["audio"]
print(f"Track: {track['name']} by {track['artist_name']}")
print(f"URL: {music_url}")

# Step 3: Download
music_path = "test_music_track.mp3"
r = requests.get(music_url, stream=True, timeout=60)
with open(music_path, "wb") as f:
    for chunk in r.iter_content(65536):
        f.write(chunk)
print(f"Downloaded: {music_path}")

# Step 4: Mix into video at 15% volume
video_in = "output/1899b31b/final.mp4"
video_out = "output/1899b31b/final_music.mp4"

subprocess.run([
    "ffmpeg", "-y",
    "-i", video_in,
    "-i", music_path,
    "-filter_complex",
    "[1:a]volume=0.15,afade=t=in:d=2,afade=t=out:st=140:d=3[music];"
    "[0:a][music]amix=inputs=2:duration=first[aout]",
    "-map", "0:v",
    "-map", "[aout]",
    "-c:v", "copy",
    "-c:a", "aac", "-b:a", "192k",
    video_out
], check=True)

print(f"Done: {video_out}")
