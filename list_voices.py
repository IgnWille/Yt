import os, requests, json
from dotenv import load_dotenv
load_dotenv("config.env", override=True)
resp = requests.get("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": os.getenv("ELEVENLABS_API_KEY")})
print(json.dumps(resp.json(), indent=2)[:3000])
