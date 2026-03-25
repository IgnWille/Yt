import os, sys, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from dotenv import load_dotenv
load_dotenv("config.env", override=True)
import fal_client

mushrooms = [
    (26,  "Reishi_intro",      "Ganoderma lucidum Reishi mushroom growing on ancient oak tree in dark misty forest, photorealistic, cinematic, dramatic lighting, deep rich reds and browns, macro detail, 8K"),
    (60,  "Reishi_ancient",    "Ancient Reishi mushroom Ganoderma lucidum on mossy forest floor, dark atmospheric forest, shafts of light, photorealistic documentary style, ultra detailed"),
    (92,  "Lions_Mane",        "Lions Mane mushroom Hericium erinaceus hanging from ancient tree in dark forest, white cascading tendrils glowing softly, photorealistic, cinematic, dramatic shadows, ultra detailed"),
    (135, "Cordyceps",         "Cordyceps militaris mushroom growing from forest floor, orange glowing stalks emerging from dark soil and moss, photorealistic, dramatic lighting, macro detail, 8K cinematic"),
    (177, "Cordyceps_altitude","Cordyceps sinensis wild mushroom in high altitude Tibetan plateau, dramatic mountain backdrop, golden hour light, photorealistic documentary, ultra detailed"),
    (252, "Chaga",             "Chaga mushroom Inonotus obliquus growing on silver birch tree in Siberian forest, dark moody atmosphere, dramatic lighting, photorealistic, ultra detailed macro"),
    (312, "Shiitake",          "Shiitake mushrooms Lentinula edodes growing on ancient fallen oak log in dark forest, photorealistic, cinematic lighting, rich browns and golds, 8K detail"),
    (348, "Turkey_Tail",       "Turkey Tail mushroom Trametes versicolor on mossy log in forest, colorful concentric rings, dramatic forest lighting, photorealistic macro, ultra detailed"),
    (384, "Psilocybin",        "Psilocybe cubensis mushrooms growing in dark forest floor surrounded by moss, dramatic moody lighting, photorealistic, cinematic atmosphere, ultra detailed"),
    (420, "Tinder_Fungus",     "Fomes fomentarius tinder fungus on ancient birch tree in dark forest, dramatic lighting, photorealistic, cinematic, ultra detailed macro photography"),
    (441, "Fomitopsis",        "Fomitopsis betulina birch polypore mushroom growing on old birch tree in Eastern European forest, dramatic moody lighting, photorealistic, ultra detailed"),
    (466, "Chernobyl_Mushroom","Black melanin-rich mushroom growing in dark radioactive Chernobyl environment, dramatic dark atmosphere, photorealistic, cinematic, ultra detailed"),
    (485, "Amanita_Cloud",     "Rare medicinal mushroom in cloud forest of Central America, dramatic moody lighting, deep shadows, photorealistic macro, cinematic atmosphere, ultra detailed"),
]

out_dir = r'C:\Users\wille\.openclaw\workspace\youtube-automation\output\2da1291a\grok_intros'
os.makedirs(out_dir, exist_ok=True)

for scene_id, name, prompt in mushrooms:
    out_path = os.path.join(out_dir, f"scene_{scene_id}_{name}.jpg")
    if os.path.exists(out_path):
        print(f"Skip {name} (exists)")
        continue
    print(f"Generating: {name}...")
    try:
        import urllib.request
        result = fal_client.run("xai/grok-imagine-image", arguments={"prompt": prompt})
        url = result["images"][0]["url"]
        urllib.request.urlretrieve(url, out_path)
        print(f"  Saved: {out_path}")
        time.sleep(1)
    except Exception as e:
        print(f"  Failed {name}: {e}")

print("All done!")
