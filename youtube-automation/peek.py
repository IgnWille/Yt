import json
d = json.load(open("output/aac539a4/scenes.json", encoding="utf-8"))
print(list(d[0].keys()))
print(d[0])
