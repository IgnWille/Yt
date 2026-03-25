import json, sys, os

project = sys.argv[1] if len(sys.argv) > 1 else "output/5aaf77d6"

with open(os.path.join(project, "scenes.json"), encoding="utf-8") as f:
    scenes = json.load(f)
with open(os.path.join(project, "script.json"), encoding="utf-8") as f:
    script = json.load(f)

title = script.get("title", "Video Preview")

html = f"""<html><head><meta charset="utf-8">
<title>{title}</title>
<style>
body{{font-family:Arial;max-width:1200px;margin:40px auto;background:#111;color:#eee;padding:20px}}
h1{{color:#4af;margin-bottom:4px}}
h2{{color:#888;font-size:14px;font-weight:normal;margin-top:0}}
.scene{{display:flex;gap:20px;margin:16px 0;padding:16px;background:#1a1a1a;border-radius:8px}}
.scene img{{width:320px;height:180px;object-fit:cover;border-radius:4px;flex-shrink:0;background:#333}}
.info{{flex:1}}
.scene-id{{color:#4af;font-size:12px;font-weight:bold;margin-bottom:6px}}
.text{{font-size:15px;line-height:1.6;margin-bottom:8px}}
.prompt{{color:#666;font-size:12px;border-top:1px solid #333;padding-top:8px;margin-top:8px}}
</style></head><body>
<h1>{title}</h1>
<h2>{len(scenes)} scenes</h2>
"""

for s in scenes:
    img_path = f"{project}/images/{s['scene_id']}.png"
    kb = s.get("ken_burns", "?")
    html += f"""<div class="scene">
    <img src="{img_path}">
    <div class="info">
        <div class="scene-id">Scene {s['scene_id']} &nbsp;·&nbsp; {kb}</div>
        <div class="text">{s['text']}</div>
        <div class="prompt">🖼 {s['image_prompt']}</div>
    </div>
</div>
"""

html += "</body></html>"

out = os.path.join(project, "preview.html")
with open(out, "w", encoding="utf-8") as f:
    f.write(html)

print(f"Preview saved: {out}")
os.startfile(out)
