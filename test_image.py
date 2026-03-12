import os
from dotenv import load_dotenv
load_dotenv("config.env", override=True)
import fal_client
import requests

prompt = "Close-up of amber-colored frankincense resin crystals scattered on weathered stone surface, warm golden light catching the translucent edges, soft shadows between the pieces, shallow depth of field with blurred background, ancient temple atmosphere, photorealistic, cinematic, warm earth tones, film grain, 16:9"

print("Generating image...")
result = fal_client.subscribe(
    "fal-ai/flux/schnell",
    arguments={"prompt": prompt, "image_size": "landscape_16_9", "num_images": 1}
)
url = result["images"][0]["url"]
img_data = requests.get(url).content
with open("test_scene.png", "wb") as f:
    f.write(img_data)
print("Saved: test_scene.png")
