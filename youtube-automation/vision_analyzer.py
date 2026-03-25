"""
Analyze a generated image with Claude vision to determine
the best ken_burns effect and composition.
"""
import base64
import json
import anthropic

_client = None

def _get_client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client

def analyze_image_for_kenburns(img_path: str) -> dict:
    """
    Analyze image and return best ken_burns effect + pan start offset.
    Returns dict with: best_effect, subject_position, pan_offset_x, pan_offset_y
    """
    with open(img_path, "rb") as f:
        img_b64 = base64.standard_b64encode(f.read()).decode()

    # Detect image type
    ext = img_path.lower().split(".")[-1]
    media_type = "image/png" if ext == "png" else "image/jpeg"

    client = _get_client()
    response = client.messages.create(
        model="claude-haiku-4-5",  # Fast + cheap for this task
        max_tokens=200,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": media_type, "data": img_b64}
                },
                {
                    "type": "text",
                    "text": """Analyze this image for a cinematic pan/zoom effect. Reply ONLY with JSON, no markdown:
{
  "subject_position": "left|right|center|top|bottom",
  "composition": "wide|tight|vertical",
  "best_effect": "pan_right|pan_left|pan_up|pan_down|zoom_in|zoom_out|static",
  "pan_offset": "start_left|start_right|start_center|start_top|start_bottom"
}

Rules:
- wide horizontal scene → pan_left or pan_right (pan toward subject gaze/motion direction)
- tight centered subject → zoom_in
- vast vertical scene (sky, depth, ocean) → pan_up
- dramatic close-up with no movement needed → static
- pan_offset = where to START the pan (opposite of where subject is)
  e.g. subject on left → pan_right → start_left"""
                }
            ]
        }]
    )

    raw = response.content[0].text.strip()
    # Strip markdown if present
    if "```" in raw:
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    try:
        data = json.loads(raw)
        return data
    except Exception:
        # Fallback to safe defaults
        return {
            "subject_position": "center",
            "composition": "wide",
            "best_effect": "pan_right",
            "pan_offset": "start_left"
        }
