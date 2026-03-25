"""
check_dupes.py — verifierar att inga stockklipp används mer än en gång i videon.
Usage: py -3.11 check_dupes.py output/<project_id>/scenes.json
"""
import json, sys
from collections import Counter

path = sys.argv[1] if len(sys.argv) > 1 else "output/aac539a4/scenes.json"
data = json.load(open(path, encoding="utf-8"))
scenes = data if isinstance(data, list) else data.get("scenes", [])

paths = []
for i, s in enumerate(scenes):
    mp = s.get("media_path") or ""
    mt = s.get("media_type", "?")
    fname = mp.replace("\\", "/").split("/")[-1] if mp else "(no media / AI)"
    print(f"  {i:02d}  [{mt:6s}]  {fname}")
    if mp:
        paths.append(mp)

print()
counts = Counter(paths)
dupes = {p: c for p, c in counts.items() if c > 1}
if dupes:
    print(f"DUBLETTER HITTADE ({len(dupes)} unika klipp anvands fler ganger):")
    for p, c in dupes.items():
        fname = p.replace("\\", "/").split("/")[-1]
        print(f"  {c}x  {fname}")
    sys.exit(1)
else:
    ai_count = sum(1 for s in scenes if s.get("media_type") == "ai" or not s.get("media_type"))
    vid_count = sum(1 for s in scenes if s.get("media_type") == "video")
    photo_count = sum(1 for s in scenes if s.get("media_type") == "photo")
    print(f"Inga dubletter! ({vid_count} video, {photo_count} foto, {ai_count} AI)")
