import os
from dotenv import load_dotenv
load_dotenv("config.env", override=True)
from media_fetcher import _pixabay_video, _pixabay_photo

os.makedirs("test_media_cache", exist_ok=True)

print("Testing Pixabay VIDEO...")
r = _pixabay_video("herbs wooden table", 5.0, "test_pixabay_video.mp4", "test_media_cache", scene_index=0, used_ids=set())
print("Video result:", r)

print("\nTesting Pixabay PHOTO...")
r = _pixabay_photo("herbs wooden table", 5.0, "test_pixabay_photo.jpg", "test_media_cache")
print("Photo result:", r)
