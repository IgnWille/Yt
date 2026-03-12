import os
from dotenv import load_dotenv
load_dotenv("config.env", override=True)
import anthropic
import json

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
prompt = open("prompts/scene_planner.md").read()

script = [{"text": "Frankincense was one of the most precious substances in the ancient world. Kings traded it, priests burned it in temples, and healers used it to treat inflammation and wounds.", "visual_note": "frankincense resin"}]

response = client.messages.create(
    model="claude-sonnet-4-20250514",
    max_tokens=500,
    system=prompt,
    messages=[{"role": "user", "content": f"Visual focus: objects\n\nScript sections:\n{json.dumps(script)}"}]
)
print(response.content[0].text)
