# Rough cost estimate for a 40-min video pipeline

# ── Video parameters ──────────────────────────────────────────
duration_min = 40
scenes_total = int(duration_min * 60 / 5)   # ~5s per scene = 480 scenes
stock_pct = 0.50
ai_images = int(scenes_total * (1 - stock_pct))  # ~240 AI images

print(f"Scenes total:  {scenes_total}")
print(f"AI images:     {ai_images}")
print()

# ── Claude Sonnet 4 pricing (used for research/script/scenes) ─
# $3 / MTok input, $15 / MTok output
sonnet_in  = 3.00 / 1_000_000
sonnet_out = 15.00 / 1_000_000

research_in, research_out = 3000, 1500
script_in, script_out     = 5000, 16000
scenes_in, scenes_out     = 8000, 12000

sonnet_cost = (
    (research_in + script_in + scenes_in) * sonnet_in +
    (research_out + script_out + scenes_out) * sonnet_out
)
print(f"Sonnet (research+script+scenes): ${sonnet_cost:.2f}")

# ── Claude Haiku 4-5 pricing (vision_analyzer per image) ──────
# $0.80 / MTok input, $4.00 / MTok output
# A 1280x720 image ≈ 1600 tokens; prompt ≈ 150 tokens; output ≈ 80 tokens
haiku_in  = 0.80 / 1_000_000
haiku_out = 4.00 / 1_000_000

img_tokens_in  = 1600 + 150   # image + prompt
img_tokens_out = 80

vision_cost = ai_images * (img_tokens_in * haiku_in + img_tokens_out * haiku_out)
print(f"Haiku vision_analyzer ({ai_images} images): ${vision_cost:.2f}")

print()
print(f"TOTAL estimated: ${sonnet_cost + vision_cost:.2f}")
