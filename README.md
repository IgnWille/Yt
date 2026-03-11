# 🎬 YouTube Longform Automation Pipeline

Automated faceless YouTube video generation: **Topic → Research → Script → Voiceover → Images → Video**

Estimated cost: **~$12-20 per 40-min video** (vs $145+ on VidRush).

---

## 📁 Project Structure

```
youtube-automation/
├── config.env.example    # API keys template → copy to config.env
├── pipeline.py           # Main pipeline (orchestrates everything)
├── server.py             # Flask API server (for n8n to call)
├── n8n-workflow.json      # Importable n8n workflow
├── assembler/
│   ├── assembler.py      # Video assembly engine (FFmpeg + Whisper)
│   └── requirements.txt  # Python dependencies
├── prompts/
│   ├── research.md       # Research agent prompt
│   ├── scriptwriter.md   # Scriptwriter agent prompt
│   └── scene_planner.md  # Scene planner agent prompt
├── assets/               # Background music, fonts, etc.
└── output/               # Generated videos land here
```

## 🚀 Setup (One-Time)

### 1. Install Prerequisites

**FFmpeg** (required for video assembly):
```bash
# Option A: winget
winget install ffmpeg

# Option B: choco
choco install ffmpeg

# Option C: Download from https://ffmpeg.org/download.html
# Add to PATH after installing
```

Verify: `ffmpeg -version`

**Python 3.10+** (should already have this):
```bash
python --version
```

### 2. Install Python Dependencies

```bash
cd youtube-automation
pip install -r assembler/requirements.txt
```

### 3. Configure API Keys

```bash
copy config.env.example config.env
```

Edit `config.env` with your keys:

| Service | Key Needed | Where to Get |  Cost |
|---------|-----------|-------------|-------|
| **Anthropic** | ANTHROPIC_API_KEY | [console.anthropic.com](https://console.anthropic.com) | ~$0.50/video |
| **ElevenLabs** | ELEVENLABS_API_KEY | [elevenlabs.io](https://elevenlabs.io) | Pro plan $99/mo (covers 20+ videos) |
| **fal.ai** | FAL_KEY | [fal.ai](https://fal.ai) | ~$3-5/video |
| **Brave Search** | BRAVE_API_KEY | [brave.com/search/api](https://brave.com/search/api/) | Free (2000 queries/mo) |
| **Pexels** | PEXELS_API_KEY | [pexels.com/api](https://www.pexels.com/api/) | Free |

### 4. Choose Your Voice

Browse voices: `https://api.elevenlabs.io/v1/voices` (with your API key in header)

Or browse at [elevenlabs.io/voice-library](https://elevenlabs.io/voice-library) and copy the voice ID.

Set `ELEVENLABS_VOICE_ID` in config.env.

---

## ▶️ Usage

### Option A: Command Line (Direct)

```bash
cd youtube-automation
python pipeline.py "Top 10 AI Tools That Will Replace Jobs in 2026" 40
```

The video will be saved in `output/<project_id>/final.mp4`.

### Option B: API Server + n8n (Automated)

**Start the server:**
```bash
python server.py
# → Running on http://localhost:5555
```

**Import n8n workflow:**
1. Open n8n
2. Import from file → select `n8n-workflow.json`
3. Activate the workflow
4. Fill in the form trigger with your topic

**API Endpoints:**

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/generate` | Start async pipeline (returns job_id) |
| POST | `/generate-sync` | Run pipeline synchronously (blocks) |
| GET | `/status/<job_id>` | Check pipeline status |
| POST | `/research` | Research step only |
| POST | `/script` | Script generation only |
| GET | `/download/<job_id>` | Download finished video |
| GET | `/health` | Health check |

**Example (curl):**
```bash
# Start pipeline
curl -X POST http://localhost:5555/generate \
  -H "Content-Type: application/json" \
  -d '{"topic": "How AI is Changing Finance in 2026", "duration_min": 40}'

# Check status
curl http://localhost:5555/status/<job_id>
```

---

## 💰 Cost Breakdown (per 40-min video)

| Component | Service | Cost |
|-----------|---------|------|
| Research | Brave (free) + Claude API | ~$0.50 |
| Script | Claude API | ~$0.50 |
| Voiceover | ElevenLabs (Pro plan) | ~$8 |
| Images | Flux Schnell via fal.ai | ~$3-5 |
| Assembly | FFmpeg (local) | $0 |
| **Total** | | **~$12-20** |

Monthly (12 videos): **~$145-240** + ElevenLabs Pro $99 = **~$245-340**

---

## 🔧 Customization

### Change Image Style
Edit `prompts/scene_planner.md` — modify the image prompt format and style instructions.

### Change Script Style  
Edit `prompts/scriptwriter.md` — adjust tone, structure, retention techniques.

### Video Settings
In `config.env`:
- `VIDEO_RESOLUTION` — default 1920x1080
- `VIDEO_FPS` — default 30
- `FONT_SIZE` — caption size (default 48)
- `SCENE_DURATION_MIN/MAX` — how long each scene lasts

### Background Music
Place a royalty-free .mp3 in `assets/` and pass the path:
```bash
python pipeline.py "Your Topic" 40 --music assets/background.mp3
```

---

## 🔄 Pipeline Flow

```
Topic Input
    │
    ▼
┌─────────────┐     Brave Search API
│  Research    │────→ Claude summarizes
└─────┬───────┘
      │
      ▼
┌─────────────┐     Claude API
│  Script      │────→ JSON with sections + visual cues
└─────┬───────┘
      │
      ├──────────────────┐
      ▼                  ▼
┌──────────┐      ┌───────────┐
│ Voiceover│      │  Scene    │
│(ElevenLabs)     │  Planning │
└────┬─────┘      └─────┬─────┘
     │                  │
     │            ┌─────▼─────┐     Flux via fal.ai
     │            │  Images   │────→ ~500 images
     │            └─────┬─────┘
     │                  │
     ▼                  ▼
┌────────────────────────────┐
│     Video Assembly         │
│  (Whisper + FFmpeg)        │
│  - Transcribe → timestamps │
│  - Ken Burns on images     │
│  - Captions overlay        │
│  - Mix audio + music       │
└────────────┬───────────────┘
             │
             ▼
        final.mp4 🎉
```

---

## ⚠️ Known Limitations

1. **Processing time** — A 40-min video takes ~30-60 min to generate (mostly image generation + FFmpeg)
2. **Image consistency** — AI images may vary in style between scenes. The scene planner prompt mitigates this.
3. **Caption sync** — Whisper is ~95% accurate. Occasional misalignment on rare words.
4. **No stock video** — Currently uses only AI images with Ken Burns. Add Pexels video integration for more variety.

## 🗺️ Future Improvements

- [ ] Pexels stock video integration for b-roll
- [ ] Runway/Kling API for short AI video clips
- [ ] Auto-upload to YouTube via API
- [ ] Thumbnail generation (Claude → Flux)
- [ ] A/B title testing
- [ ] Batch mode (queue multiple videos)
- [ ] Progress webhook for n8n
