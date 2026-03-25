"""
YouTube Automation Pipeline
============================
Complete pipeline: Topic → Research → Script → Voiceover → Images → Assembly → Upload

Can be run standalone or called from the API server (which n8n hits).
"""

import json
import os
import time
import hashlib
import requests
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

load_dotenv("config.env", override=True)


class YouTubePipeline:
    def __init__(self):
        self.mode = os.getenv("MODE", "prod").lower()  # "dev" = local Kokoro, "prod" = ElevenLabs
        self.anthropic_key = os.getenv("ANTHROPIC_API_KEY")
        self.elevenlabs_key = os.getenv("ELEVENLABS_API_KEY")
        self.elevenlabs_voice = os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")
        self.elevenlabs_model = os.getenv("ELEVENLABS_MODEL", "eleven_multilingual_v2")
        self.kokoro_model = os.getenv("KOKORO_MODEL", "kokoro-v1.0.int8.onnx")
        self.kokoro_voices = os.getenv("KOKORO_VOICES", "voices-v1.0.bin")
        self.kokoro_voice = os.getenv("KOKORO_VOICE", "am_michael")
        self.fal_key = os.getenv("FAL_KEY")
        self.fal_model = os.getenv("FAL_MODEL", "fal-ai/flux/schnell")
        self.brave_key = os.getenv("BRAVE_API_KEY")
        self.pexels_key = os.getenv("PEXELS_API_KEY", "")
        self.pixabay_key = os.getenv("PIXABAY_API_KEY", "")
        if self.pexels_key:
            os.environ["PEXELS_API_KEY"] = self.pexels_key
        if self.pixabay_key:
            os.environ["PIXABAY_API_KEY"] = self.pixabay_key
        self.output_dir = os.getenv("OUTPUT_DIR", "./output")

        self.prompts_dir = Path(__file__).parent / "prompts"
        os.makedirs(self.output_dir, exist_ok=True)

    def _load_prompt(self, name: str) -> str:
        profile = os.getenv("PROMPT_PROFILE", "")
        if profile:
            profile_path = self.prompts_dir / f"{name}_{profile}.md"
            if profile_path.exists():
                return profile_path.read_text(encoding="utf-8")
        path = self.prompts_dir / f"{name}.md"
        return path.read_text(encoding="utf-8")

    def _call_claude(self, system: str, user: str, max_tokens: int = 8000) -> str:
        """Call Anthropic Claude API."""
        import anthropic
        client = anthropic.Anthropic(api_key=self.anthropic_key)
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return response.content[0].text

    # =========================================
    # Step 1: Research
    # =========================================
    def research(self, topic: str) -> str:
        """Search the web and compile a research brief."""
        print(f"\n{'='*60}")
        print(f"📚 STEP 1: Researching '{topic}'")
        print(f"{'='*60}")

        # Search with Brave
        search_results = []
        if self.brave_key:
            headers = {"X-Subscription-Token": self.brave_key}
            params = {"q": topic, "count": 10}
            resp = requests.get(
                "https://api.search.brave.com/res/v1/web/search",
                headers=headers, params=params
            )
            if resp.ok:
                data = resp.json()
                for result in data.get("web", {}).get("results", []):
                    search_results.append({
                        "title": result.get("title", ""),
                        "description": result.get("description", ""),
                        "url": result.get("url", ""),
                    })

        search_text = json.dumps(search_results, indent=2) if search_results else "No search results available."

        # Story mode skips web research — Claude writes from knowledge
        if os.getenv("VIDEO_TYPE") == "story":
            print("    Story mode — skipping web research")
            return f"Story premise: {topic}"

        system = self._load_prompt("research")
        user = f"Topic: {topic}\n\nSearch Results:\n{search_text}"
        brief = self._call_claude(system, user, max_tokens=4000)

        print(f"    ✅ Research brief: {len(brief)} chars")
        return brief

    # =========================================
    # Step 2: Script Generation
    # =========================================
    def generate_script(self, topic: str, research_brief: str, duration_min: int = 40) -> dict:
        """Generate a complete video script with visual cues."""
        print(f"\n{'='*60}")
        print(f"📝 STEP 2: Writing script ({duration_min} min)")
        print(f"{'='*60}")

        # Choose prompt based on video type
        if os.getenv("VIDEO_TYPE") == "story":
            system = self._load_prompt("storyteller")
            user = (
                f"Story premise: {topic}\n"
                f"Target Duration: {duration_min} minutes"
            )
        else:
            system = self._load_prompt("scriptwriter")
            target_words = duration_min * 160
            user = (
                f"Topic: {topic}\n"
                f"Target Duration: {duration_min} minutes (minimum {target_words} words of narration)\n\n"
                f"Research Brief:\n{research_brief}"
            )
        raw = self._call_claude(system, user, max_tokens=16000)

        # Parse JSON from response
        script = self._extract_json(raw)
        total_words = sum(len(s["text"].split()) for s in script.get("script", []))
        print(f"    Script: {len(script.get('script', []))} sections, {total_words} words (~{total_words // 150} min)")

        # If script is too short, ask Claude to expand it
        target_words = duration_min * 160
        if total_words < target_words * 0.8:
            shortage = target_words - total_words
            print(f"    ⚠ Script too short ({total_words} words, need {target_words}). Expanding...")
            expand_user = (
                f"This script is too short. It has {total_words} words but needs at least {target_words} words for a {duration_min}-minute video.\n"
                f"Add approximately {shortage} more words by expanding EACH section — more detail, more explanation, more storytelling.\n"
                f"Return the complete expanded script in the same JSON format.\n\n"
                f"Current script:\n{json.dumps(script, indent=2)}"
            )
            raw2 = self._call_claude(system, expand_user, max_tokens=16000)
            script2 = self._extract_json(raw2)
            total_words2 = sum(len(s["text"].split()) for s in script2.get("script", []))
            if total_words2 > total_words:
                script = script2
                total_words = total_words2
                print(f"    Expanded to {total_words} words")

        print(f"    ✅ Script: {len(script.get('script', []))} sections, {total_words} words (~{total_words // 150} min)")
        return script

    # =========================================
    # Step 3: Scene Planning
    # =========================================
    def plan_scenes(self, script: dict) -> list[dict]:
        """Break script into individual scenes with image prompts — batched to avoid truncation."""
        print(f"\n{'='*60}")
        print(f"🎬 STEP 3: Planning scenes (batched)")
        print(f"{'='*60}")

        max_stock = int(os.getenv("MAX_STOCK_VIDEOS", "8"))
        system = self._load_prompt("scene_planner").replace("exactly 8", f"exactly {max_stock}").replace("{max_stock}", str(max_stock))
        focus = os.getenv("VISUAL_FOCUS", "objects")
        sections = script["script"]

        # Split sections into batches of 5 to avoid truncation
        BATCH_SIZE = 5
        batches = [sections[i:i+BATCH_SIZE] for i in range(0, len(sections), BATCH_SIZE)]
        all_scenes = []
        scene_id_offset = 0

        for batch_idx, batch in enumerate(batches):
            print(f"    Batch {batch_idx+1}/{len(batches)} ({len(batch)} sections)...")
            batch_text = json.dumps(batch, indent=2)
            video_title = script.get("title", "")
            video_topic = script.get("topic", video_title)
            user = f"Video title: {video_title}\nVideo topic: {video_topic}\n\nStock video scenes to use: {max_stock}\n\nVisual Style: {focus}\n\nScript sections:\n{batch_text}"
            raw = self._call_claude(system, user, max_tokens=16000)
            batch_scenes = self._extract_json(raw)

            if isinstance(batch_scenes, dict):
                batch_scenes = batch_scenes.get("scenes", [])

            # Re-number scene_ids to be globally unique
            for scene in batch_scenes:
                scene["scene_id"] = scene_id_offset + (scene["scene_id"] if isinstance(scene.get("scene_id"), int) else (batch_scenes.index(scene) + 1))
            scene_id_offset += len(batch_scenes)
            all_scenes.extend(batch_scenes)
            print(f"    +{len(batch_scenes)} scenes (total: {len(all_scenes)})")

        print(f"    ✅ Planned {len(all_scenes)} scenes total")
        return all_scenes

    # =========================================
    # Step 4: Generate Voiceover
    # =========================================
    def generate_voiceover(self, script: dict, output_path: str) -> str:
        """Generate voiceover audio.
        Modes:
          dev        = local Kokoro (fast, low quality)
          indextts   = local IndexTTS voice cloning (free, high quality)
          prod       = ElevenLabs API (paid, best quality)
        """
        print(f"\n{'='*60}")
        print(f"🎙️ STEP 4: Generating voiceover ({self.mode.upper()} mode)")
        print(f"{'='*60}")

        full_text = " ".join(s["text"] for s in script["script"])
        print(f"    Text length: {len(full_text)} characters")

        if self.mode == "dev":
            return self._generate_voiceover_kokoro(full_text, output_path)
        elif self.mode == "indextts":
            return self._generate_voiceover_indextts(full_text, output_path)
        else:
            return self._generate_voiceover_elevenlabs(full_text, output_path)

    def _generate_voiceover_kokoro(self, full_text: str, output_path: str) -> str:
        """Generate voiceover using local Kokoro ONNX (free, runs on GPU/CPU)."""
        import soundfile as sf
        import numpy as np
        from kokoro_onnx import Kokoro

        script_dir = os.path.dirname(os.path.abspath(__file__))
        model_path = os.path.join(script_dir, self.kokoro_model)
        voices_path = os.path.join(script_dir, self.kokoro_voices)

        print(f"    Voice: {self.kokoro_voice} (Kokoro local)")
        kokoro = Kokoro(model_path, voices_path)

        # Kokoro works best with chunks ~500 chars
        chunks = self._chunk_text(full_text, max_chars=500)
        print(f"    Split into {len(chunks)} chunks")

        all_samples = []
        sample_rate = None
        for i, chunk in enumerate(chunks):
            print(f"    Generating chunk {i + 1}/{len(chunks)}...")
            samples, sr = kokoro.create(chunk, voice=self.kokoro_voice, speed=1.0, lang="en-us")
            all_samples.append(samples)
            sample_rate = sr

        # Concatenate all chunks
        combined = np.concatenate(all_samples)

        # Save as WAV first, then convert to MP3 with FFmpeg
        wav_path = output_path + ".tmp.wav"
        sf.write(wav_path, combined, sample_rate)

        import subprocess
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run([
            ffmpeg, "-y", "-i", wav_path,
            "-af", (
                "highpass=f=120,"
                "equalizer=f=250:width_type=o:width=2:g=-5,"
                "equalizer=f=3500:width_type=o:width=2:g=-4,"
                "equalizer=f=8000:width_type=o:width=2:g=-3"
            ),
            "-c:a", "libmp3lame", "-b:a", "192k",
            output_path,
        ], capture_output=True, check=True)
        os.remove(wav_path)

        size_mb = os.path.getsize(output_path) / (1024 * 1024)
        print(f"    ✅ Voiceover saved: {output_path} ({size_mb:.1f} MB)")
        return output_path

    def _generate_voiceover_indextts(self, full_text: str, output_path: str) -> str:
        """Generate voiceover using local IndexTTS voice cloning (free, GPU-accelerated)."""
        import subprocess
        import sys

        indextts_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "index-tts")
        indextts_dir = os.path.abspath(indextts_dir)
        venv_python = os.path.join(indextts_dir, "venv", "Scripts", "python.exe")
        model_dir = os.path.join(indextts_dir, "checkpoints")
        cfg_path = os.path.join(model_dir, "config.yaml")
        ref_audio = os.getenv("INDEXTTS_REF_AUDIO", os.path.join(os.path.dirname(os.path.abspath(__file__)), "assist_ref.wav"))

        print(f"    Voice: IndexTTS (reference: {os.path.basename(ref_audio)})")

        # Write text to temp file to avoid shell escaping issues
        import tempfile
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write(full_text)
            text_file = f.name

        wav_path = output_path + ".tmp.wav"

        script = f"""
import os, sys
os.environ['PYTHONIOENCODING'] = 'utf-8'
sys.stdout.reconfigure(encoding='utf-8')
from indextts.infer import IndexTTS
tts = IndexTTS(model_dir=r'{model_dir}', cfg_path=r'{cfg_path}')
with open(r'{text_file}', 'r', encoding='utf-8') as f:
    text = f.read()
tts.infer(audio_prompt=r'{ref_audio}', text=text, output_path=r'{wav_path}')
print('Done!')
"""
        result = subprocess.run([venv_python, "-c", script], capture_output=True, text=True, encoding="utf-8")
        os.unlink(text_file)

        if result.returncode != 0:
            raise RuntimeError(f"IndexTTS failed: {result.stderr[-500:]}")

        # Convert WAV to MP3 with 8% speed reduction
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run([
            ffmpeg, "-y", "-i", wav_path,
            "-filter:a", "atempo=0.92",
            "-c:a", "libmp3lame", "-b:a", "192k",
            output_path,
        ], capture_output=True, check=True)
        os.remove(wav_path)

        size_mb = os.path.getsize(output_path) / (1024 * 1024)
        print(f"    ✅ Voiceover saved: {output_path} ({size_mb:.1f} MB)")
        return output_path

    def _generate_voiceover_elevenlabs(self, full_text: str, output_path: str) -> str:
        """Generate voiceover using ElevenLabs API."""
        # ElevenLabs has a 5000 char limit per request — chunk it
        chunks = self._chunk_text(full_text, max_chars=4500)
        print(f"    Split into {len(chunks)} chunks")

        audio_parts = []
        for i, chunk in enumerate(chunks):
            print(f"    Generating chunk {i + 1}/{len(chunks)}...")
            url = f"https://api.elevenlabs.io/v1/text-to-speech/{self.elevenlabs_voice}"
            headers = {
                "xi-api-key": self.elevenlabs_key,
                "Content-Type": "application/json",
            }
            payload = {
                "text": chunk,
                "model_id": self.elevenlabs_model,
                "voice_settings": {
                    "stability": 0.5,
                    "similarity_boost": 0.75,
                    "style": 0.0,
                    "use_speaker_boost": True,
                },
            }
            resp = requests.post(url, json=payload, headers=headers)
            resp.raise_for_status()

            part_path = f"{output_path}.part{i}.mp3"
            with open(part_path, "wb") as f:
                f.write(resp.content)
            audio_parts.append(part_path)

            if i < len(chunks) - 1:
                time.sleep(1)

        # Concatenate audio parts with FFmpeg
        if len(audio_parts) == 1:
            os.rename(audio_parts[0], output_path)
        else:
            concat_file = output_path + ".concat.txt"
            with open(concat_file, "w") as f:
                for p in audio_parts:
                    abs_p = os.path.abspath(p).replace("\\", "/")
                    f.write(f"file '{abs_p}'\n")

            import subprocess, imageio_ffmpeg
            _ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            subprocess.run([
                _ffmpeg, "-y",
                "-f", "concat", "-safe", "0",
                "-i", concat_file,
                "-c:a", "libmp3lame", "-b:a", "192k",
                output_path,
            ], capture_output=True, check=True)

            os.remove(concat_file)
            for p in audio_parts:
                os.remove(p)

        size_mb = os.path.getsize(output_path) / (1024 * 1024)
        print(f"    ✅ Voiceover saved: {output_path} ({size_mb:.1f} MB)")
        return output_path

    # =========================================
    # Step 5b: Fetch Stock Media
    # =========================================
    def fetch_stock_media(self, scenes: list[dict], output_dir: str, video_target_pct: int = 50) -> list[dict]:
        """
        For each scene, try to find matching stock media (video or photo).

        MEDIA_MODE controls what sources are used:
          mixed    (default) — stock video → stock photo → AI image
          images              — stock photo only → AI image (no video)
          ai_only             — AI image only (no stock media at all)

        video_target_pct: soft target for how many scenes should be videos (0-100).
                          Only used in mixed mode.
        """
        from media_fetcher import fetch_scene_media

        media_mode = os.getenv("MEDIA_MODE", "mixed").lower()

        # ai_only: skip stock media entirely, mark all scenes as AI
        if media_mode == "ai_only":
            print(f"\n{'='*60}")
            print("STEP 5b: MEDIA_MODE=ai_only — skipping stock media, all scenes → Flux AI")
            print(f"{'='*60}")
            for scene in scenes:
                scene["media_type"] = "ai"
                scene["media_path"] = None
            return scenes

        print(f"\n{'='*60}")
        if media_mode == "images":
            print("STEP 5b: MEDIA_MODE=images — stock photos only (no video), AI fallback")
        else:
            print(f"STEP 5b: MEDIA_MODE=mixed — stock video + photo, AI fallback (video target: {video_target_pct}%)")
        print(f"{'='*60}")

        cache_dir = os.path.join(output_dir, "..", "media_cache")
        cache_dir = os.path.abspath(cache_dir)
        os.makedirs(cache_dir, exist_ok=True)
        os.makedirs(output_dir, exist_ok=True)

        total = len(scenes)
        video_count = 0
        used_clip_ids = set()

        # In images mode, never assign video slots
        if media_mode == "mixed":
            video_target = round(total * video_target_pct / 100)
            if video_target > 0:
                step = total / video_target
                video_slots = set(round(step * k) for k in range(video_target))
            else:
                video_slots = set()
        else:
            video_target = 0
            video_slots = set()

        MAX_STOCK_VIDEOS = int(os.getenv("MAX_STOCK_VIDEOS", "7"))
        MAX_STOCK_PHOTOS = int(os.getenv("MAX_STOCK_PHOTOS", "20"))
        photo_count = 0

        for i, scene in enumerate(scenes):
            scene_id = scene["scene_id"]
            keywords = scene.get("search_keywords") or " ".join(scene.get("image_prompt", "").split()[:6])
            duration = scene.get("duration", 5.0)
            output_path = os.path.join(output_dir, f"{scene_id}_media")
            media_hint = scene.get("media_hint", "ai")

            # If Claude marked this as stock_video and we haven't hit the cap, prefer video
            # (ignored in images mode — no videos allowed there)
            if media_hint == "stock_video" and video_count < MAX_STOCK_VIDEOS and video_count < video_target and media_mode != "images":
                result = fetch_scene_media(
                    keywords=keywords,
                    duration=duration,
                    output_path=output_path,
                    prefer_video=True,
                    cache_dir=cache_dir,
                    scene_index=i,
                    used_clip_ids=used_clip_ids,
                )
            elif media_mode == "images":
                if photo_count < MAX_STOCK_PHOTOS:
                    result = fetch_scene_media(
                        keywords=keywords,
                        duration=duration,
                        output_path=output_path,
                        prefer_video=False,
                        photo_only=True,
                        cache_dir=cache_dir,
                        scene_index=i,
                        used_clip_ids=used_clip_ids,
                    )
                else:
                    print(f"    [media] Stock photo cap ({MAX_STOCK_PHOTOS}) reached — scene {scene_id} → Flux AI")
                    result = {"type": None, "path": None}
            else:
                # Hard cap — if we've hit MAX_STOCK_VIDEOS, send to Flux AI
                if video_count >= MAX_STOCK_VIDEOS:
                    result = {"type": None, "path": None}
                else:
                    prefer_video = i in video_slots and video_count < MAX_STOCK_VIDEOS
                    result = fetch_scene_media(
                        keywords=keywords,
                        duration=duration,
                        output_path=output_path,
                        prefer_video=prefer_video,
                        cache_dir=cache_dir,
                        scene_index=i,
                        used_clip_ids=used_clip_ids,
                    )

            if result["type"] == "video":
                scene["media_type"] = "video"
                scene["media_path"] = result["path"]
                video_count += 1
            elif result["type"] == "photo":
                scene["media_type"] = "photo"
                scene["media_path"] = result["path"]
                photo_count += 1
            else:
                scene["media_type"] = "ai"
                scene["media_path"] = None

        ai_count = sum(1 for s in scenes if s.get("media_type") == "ai")
        photo_count = sum(1 for s in scenes if s.get("media_type") == "photo")
        print(f"    Videos: {video_count} | Photos: {photo_count} | AI: {ai_count} (target was {video_target_pct}% video)")

        # Redistribute videos evenly across all scenes
        # (videos may have clumped at the start due to API hits/misses)
        video_scenes = [i for i, s in enumerate(scenes) if s.get("media_type") == "video"]
        non_video_scenes = [i for i, s in enumerate(scenes) if s.get("media_type") != "video"]

        if video_scenes and non_video_scenes and video_count > 0:
            # Calculate evenly spaced target positions — deduplicated to avoid collisions
            step = total / video_count
            seen = set()
            target_positions = []
            for k in range(video_count):
                pos = min(round(step * k), total - 1)
                while pos in seen:
                    pos = min(pos + 1, total - 1)
                seen.add(pos)
                target_positions.append(pos)

            # Check if redistribution is needed
            if sorted(video_scenes) != sorted(target_positions):
                print(f"    Redistributing {video_count} videos to even positions")
                # Collect existing media
                video_media = [scenes[i]["media_path"] for i in video_scenes]
                non_video_media = [(scenes[i]["media_type"], scenes[i].get("media_path")) for i in non_video_scenes]

                # Assign videos to target positions
                for idx, pos in enumerate(target_positions):
                    scenes[pos]["media_type"] = "video"
                    scenes[pos]["media_path"] = video_media[idx]

                # Fill remaining with non-video (no round-robin — use index directly, clamp to available)
                remaining = [i for i in range(total) if i not in seen]
                for idx, pos in enumerate(remaining):
                    clamped = min(idx, len(non_video_media) - 1)
                    mtype, mpath = non_video_media[clamped]
                    scenes[pos]["media_type"] = mtype
                    scenes[pos]["media_path"] = mpath

        return scenes

    # =========================================
    # Step 5c: Generate Kling Cold Open Videos
    # =========================================
    def generate_kling_cold_open(self, scenes: list[dict], output_dir: str) -> list[dict]:
        """
        Generate Kling cold open videos using kling_prompt from scene planner if available,
        otherwise fall back to profile-specific default prompts.
        Maps to scenes 1-N (KLING_COLD_OPEN_SCENES).
        """
        import fal_client, urllib.request
        os.environ["FAL_KEY"] = self.fal_key

        num_kling = int(os.getenv("KLING_COLD_OPEN_SCENES", "4"))

        print(f"\n{chr(61)*60}")
        print(f"STEP 5c: Generating {num_kling} Kling cold open videos")
        print(f"{chr(61)*60}")

        # Profile-specific fallback prompts (used if scene has no kling_prompt)
        profile = os.getenv("PROMPT_PROFILE", "").lower()
        if profile == "johanna":
            FALLBACK_PROMPTS = [
                "Slow camera drift through empty rain-soaked city street at night, wet pavement reflections, distant street lamps, fog, dark cinematic",
                "Lone silhouette standing at floor-to-ceiling window high above night city, camera slowly pushing in from behind, city lights below, melancholic",
                "Rain falling on dark still water, ripples spreading outward, camera slowly pulling back to reveal empty park bench, night, cinematic slow motion",
                "Empty subway platform at 2am, single fluorescent light flickering, camera drifting forward slowly, dark blue atmosphere, cinematic",
            ]
        else:
            # Default: mushroom/nature (original)
            FALLBACK_PROMPTS = [
                "Ancient forest floor at dawn, slow camera push through thick morning mist, massive mushroom cluster glowing in shaft of light, mycelium network visible beneath moss, cinematic 4K",
                "Extreme macro: Lions Mane mushroom slowly emerging from dark forest bark, white tendrils unfurling in slow motion, dark moody background, dramatic side lighting, cinematic",
                "Aerial descent through ancient forest canopy, morning mist swirling between massive trees, forest floor visible below covered in moss and fungi, cinematic drone shot, golden hour",
                "Underground mycelium network glowing bioluminescent blue-white beneath dark forest floor, camera slowly pulling back to reveal forest above, cinematic, otherworldly",
            ]

        final_ids = [scenes[i]["scene_id"] for i in range(min(num_kling, len(scenes)))]
        print(f"    Kling scenes: {final_ids}")

        for idx, scene in enumerate(scenes[:num_kling]):
            # Use scene's own kling_prompt if available, otherwise use fallback
            kling_prompt = scene.get("kling_prompt") or FALLBACK_PROMPTS[idx % len(FALLBACK_PROMPTS)]
            sid = scene["scene_id"]
            print(f"    [kling] Generating: {sid} -- {kling_prompt[:60]}...")
            try:
                result = fal_client.run("fal-ai/kling-video/v3/pro/text-to-video", arguments={"prompt": f"{kling_prompt}, cinematic 4K, slow camera movement", "duration": "5", "aspect_ratio": "16:9"})
                video_url = result.get("video", {}).get("url")
                if video_url:
                    dest = os.path.join(output_dir, f"{sid}_kling.mp4")
                    urllib.request.urlretrieve(video_url, dest)
                    scene["media_type"] = "video"
                    scene["media_path"] = dest
                    print(f"    [kling] ✓ {sid}")
            except Exception as e:
                print(f"    [kling] Failed: {e}")

        return scenes
    # Step 5: Generate Images
    # =========================================
    def generate_images(self, scenes: list[dict], output_dir: str) -> str:
        """Generate images for each scene using fal.ai Flux schnell at 1280x720, then upscale to 2560x1440 with ESRGAN."""
        print(f"\n{'='*60}")
        ai_scenes = [s for s in scenes if s.get("media_type") == "ai" or not s.get("media_type")]
        print(f"STEP 5: Generating {len(ai_scenes)} AI images via fal.ai (1280x720 -> ESRGAN -> 2560x1440)")
        print(f"{'='*60}")

        os.makedirs(output_dir, exist_ok=True)

        if not ai_scenes:
            print(f"    ✅ No AI images needed — all scenes have stock media")
            return output_dir

        import fal_client
        import urllib.request
        from upscaler import upscale_image

        max_flux = int(os.getenv("MAX_FLUX_IMAGES", "150"))
        flux_count = 0

        for i, scene in enumerate(scenes):
            # Skip scenes that already have stock media
            if scene.get("media_type") in ("video", "photo"):
                continue

            img_path = os.path.join(output_dir, f"{scene['scene_id']}.png")

            # Skip if already generated (resume support)
            if os.path.exists(img_path):
                flux_count += 1
                continue

            # --- Grok mushroom intro image ---
            if scene.get("media_hint") == "grok_mushroom":
                species = scene.get("mushroom_species", "medicinal mushroom")
                grok_prompt = (
                    f"Hyper-realistic macro photograph of {species} mushroom in its natural habitat, "
                    f"dark dramatic forest background, cinematic lighting, photorealistic, 8K detail, "
                    f"National Geographic style, no text, no people"
                )
                print(f"    [grok] {species}: {grok_prompt[:60]}...")
                try:
                    result = fal_client.run("xai/grok-imagine-image", arguments={"prompt": grok_prompt})
                    grok_url = result["images"][0]["url"]
                    urllib.request.urlretrieve(grok_url, img_path)
                    print(f"    [grok] ✓ {species} → {os.path.basename(img_path)}")
                except Exception as e:
                    print(f"    [grok] Failed {species}: {e} — falling back to Flux")
                    # Fall through to Flux below
                else:
                    flux_count += 1
                    continue

            # Hard cap on Flux generations — rest will loop
            if flux_count >= max_flux:
                print(f"    [flux cap] Reached MAX_FLUX_IMAGES={max_flux}, remaining scenes will loop")
                break

            flux_count += 1

            prompt = scene["image_prompt"]
            # Append base style to ensure visual consistency
            base_style = os.getenv("IMAGE_BASE_STYLE", "")
            if base_style:
                prompt = f"{prompt}. {base_style}"

            try:
                result = fal_client.run(
                    "fal-ai/flux/schnell",
                    arguments={
                        "prompt": prompt,
                        "image_size": {"width": 1280, "height": 720},
                        "num_inference_steps": 4,
                    }
                )
                url = result["images"][0]["url"]
                tmp_path = img_path + ".tmp.jpg"
                urllib.request.urlretrieve(url, tmp_path)

                # Upscale with ESRGAN -> 2560x1440
                try:
                    upscale_image(tmp_path, img_path)
                    os.remove(tmp_path)
                except Exception as ue:
                    print(f"    [upscale] Failed for {scene['scene_id']}: {ue}")
                    os.rename(tmp_path, img_path)

                # Analyze image to pick best ken_burns effect
                try:
                    from vision_analyzer import analyze_image_for_kenburns
                    analysis = analyze_image_for_kenburns(img_path)
                    scene["ken_burns"] = analysis["best_effect"]
                    scene["pan_offset"] = analysis.get("pan_offset", "start_center")
                    print(f"    [{scene['scene_id']}] {analysis['best_effect']} ({analysis.get('subject_position','?')}) — {analysis.get('composition','?')}")
                except Exception as ve:
                    print(f"    Vision analysis failed for {scene['scene_id']}: {ve}")

                if (i + 1) % 10 == 0:
                    print(f"    Generated {i + 1}/{len(scenes)} images...")

            except Exception as e:
                print(f"    ⚠ Failed scene {scene['scene_id']}: {e}")
                # Create a placeholder black image
                from PIL import Image
                img = Image.new("RGB", (1280, 720), color=(20, 20, 30))
                img.save(img_path)



        print(f"    ✅ Images saved to {output_dir}")
        return output_dir

    # =========================================
    # Step 6: Assemble Video
    # =========================================
    def assemble_video(
        self,
        voiceover_path: str,
        scenes: list[dict],
        image_dir: str,
        output_path: str,
        music_path: Optional[str] = None,
    ) -> str:
        """Assemble the final video."""
        print(f"\n{'='*60}")
        print(f"🎬 STEP 6: Assembling video")
        print(f"{'='*60}")

        from assembler.assembler import VideoAssembler
        import tempfile, shutil

        assembler = VideoAssembler(
            resolution=os.getenv("VIDEO_RESOLUTION", "1920x1080"),
            fps=int(os.getenv("VIDEO_FPS", "30")),
            font_path=os.getenv("FONT_PATH", "C:/Windows/Fonts/arial.ttf"),
            font_size=int(os.getenv("FONT_SIZE", "48")),
        )

        # If scenes already have timing (from run()), use as-is.
        # Otherwise distribute timing now (for standalone calls to assemble_video).
        if not scenes or "duration" not in scenes[0]:
            duration_audio = assembler.get_audio_duration(voiceover_path)
            words = assembler.analyze_speech(voiceover_path)
            scenes = assembler.distribute_scenes_smart(scenes, duration_audio, words)
            KB_EFFECTS = [
                "zoom_in", "pan_right", "zoom_out", "pan_left",
                "pan_up", "zoom_in", "pan_down", "pan_right",
                "zoom_out", "pan_left", "zoom_in", "pan_up",
                "static", "pan_down"
            ]
            for i, scene in enumerate(scenes):
                scene["ken_burns"] = KB_EFFECTS[i % len(KB_EFFECTS)]
            video_target_pct = int(os.getenv("VIDEO_TARGET_PCT", "50"))
            scenes = self.fetch_stock_media(scenes, image_dir, video_target_pct)

        mapped = scenes

        # Generate clips
        tmpdir = tempfile.mkdtemp(prefix="yt_pipeline_")
        clips = []
        recent_videos = []   # track recently used stock videos to avoid consecutive repeats
        recent_images = []   # track recently used AI images to avoid consecutive repeats
        LOOP_COOLDOWN = 30   # minimum scenes before same clip can repeat

        # Clip cache — store rendered clips next to images so we can reuse them
        clip_cache_dir = os.path.join(image_dir, ".clip_cache")
        os.makedirs(clip_cache_dir, exist_ok=True)

        print(f"[3/6] Generating {len(mapped)} scene clips...")
        for i, scene in enumerate(mapped):
            clip = os.path.join(tmpdir, f"clip_{i:04d}.mp4")
            cached_clip = os.path.join(clip_cache_dir, f"clip_{i:04d}.mp4")
            media_type = scene.get("media_type", "ai")
            media_path = scene.get("media_path")
            # Resolve relative paths against project dir
            if media_path and not os.path.isabs(media_path):
                media_path = os.path.abspath(media_path)
            try:
                # Use cached clip if available and scene not marked as dirty
                if os.path.exists(cached_clip) and not scene.get("dirty", False):
                    import shutil as _shutil
                    _shutil.copy2(cached_clip, clip)
                    clips.append(clip)
                    if (i + 1) % 50 == 0:
                        print(f"    [cache] {i + 1}/{len(mapped)} clips from cache...")
                    continue

                # Loop stock videos if media_path is missing
                if media_type == "video" and (not media_path or not os.path.exists(media_path)):
                    existing_videos = [
                        os.path.join(image_dir, f) for f in os.listdir(image_dir)
                        if f.endswith((".mp4", ".mov"))
                    ]
                    if existing_videos:
                        import random
                        candidates = [v for v in existing_videos if v not in recent_videos[-LOOP_COOLDOWN:]]
                        if not candidates:
                            candidates = existing_videos
                        media_path = random.choice(candidates)
                        recent_videos.append(media_path)
                        print(f"    [loop] Scene {scene.get('scene_id')}: no video, looping {os.path.basename(media_path)}")

                if media_type == "video" and media_path and os.path.exists(media_path):
                    # Stock video: re-encode to normalize codec/fps/resolution for concat compatibility
                    import subprocess as _sp
                    _sp.run([
                        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                        "-i", media_path,
                        "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
                        "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2",
                        "-r", "30", "-an",
                        clip,
                    ], check=True)
                    if i < 3: print(f"    [debug] Scene {scene['scene_id']}: STOCK VIDEO {media_path[-40:]}")
                elif media_type == "photo" and media_path and os.path.exists(media_path):
                    # Stock photo: apply Ken Burns same as AI image
                    assembler.generate_scene_clip(scene, media_path, clip)
                    if i < 3: print(f"    [debug] Scene {scene['scene_id']}: STOCK PHOTO {media_path[-40:]}")
                else:
                    # AI generated image — fall back to looping if image doesn't exist
                    img = os.path.join(image_dir, f"{scene['scene_id']}.png")
                    if not os.path.exists(img):
                        # Loop: pick a random existing AI image with 30-scene cooldown
                        existing_imgs = [os.path.join(image_dir, f) for f in os.listdir(image_dir) if f.endswith(".png")]
                        if existing_imgs:
                            import random
                            candidates = [f for f in existing_imgs if f not in recent_images[-LOOP_COOLDOWN:]]
                            if not candidates:
                                candidates = existing_imgs
                            img = random.choice(candidates)
                            recent_images.append(img)
                            print(f"    [loop] Scene {scene['scene_id']}: no image, looping {os.path.basename(img)}")
                    if i < 3: print(f"    [debug] Scene {scene['scene_id']}: AI IMAGE (media_type={media_type}, path_exists={os.path.exists(media_path) if media_path else 'no_path'})")
                    assembler.generate_scene_clip(scene, img, clip)
                # Save to cache
                import shutil as _shutil
                _shutil.copy2(clip, cached_clip)
                clips.append(clip)
                if (i + 1) % 10 == 0:
                    print(f"    Generated {i + 1}/{len(mapped)} clips...")
            except Exception as e:
                print(f"    Failed clip {i}: {e}")

        print(f"    Generated {len(clips)} clips")

        concat = os.path.join(tmpdir, "concat.mp4")
        assembler.concatenate_clips(clips, concat)
        assembler.mix_audio(concat, voiceover_path, output_path, music_path)

        shutil.rmtree(tmpdir, ignore_errors=True)
        return output_path

    # =========================================
    # Full Pipeline
    # =========================================
    def run(
        self,
        topic: str,
        duration_min: int = 40,
        music_path: Optional[str] = None,
    ) -> dict:
        """
        Run the complete pipeline from topic to finished video.

        Returns dict with all paths and metadata.
        """
        # Create project directory
        project_id = hashlib.md5(f"{topic}_{time.time()}".encode()).hexdigest()[:8]
        project_dir = os.path.join(self.output_dir, project_id)
        os.makedirs(project_dir, exist_ok=True)

        print(f"\n{'#'*60}")
        print(f"🚀 Starting pipeline: '{topic}'")
        print(f"   Project: {project_dir}")
        print(f"   Duration: {duration_min} min")
        print(f"{'#'*60}")

        # Step 1: Research
        brief = self.research(topic)
        with open(os.path.join(project_dir, "research.md"), "w", encoding="utf-8") as f:
            f.write(brief)

        # Step 2: Script
        script = self.generate_script(topic, brief, duration_min)
        with open(os.path.join(project_dir, "script.json"), "w", encoding="utf-8") as f:
            json.dump(script, f, indent=2, ensure_ascii=False)

        # Step 3: Scene planning
        scenes = self.plan_scenes(script)
        with open(os.path.join(project_dir, "scenes.json"), "w", encoding="utf-8") as f:
            json.dump(scenes, f, indent=2, ensure_ascii=False)

        # Step 4: Voiceover
        voiceover_path = os.path.join(project_dir, "voiceover.mp3")
        self.generate_voiceover(script, voiceover_path)

        # Step 5: Fetch stock media (before image gen — skip AI for scenes that got stock)
        image_dir = os.path.join(project_dir, "images")
        os.makedirs(image_dir, exist_ok=True)

        # Distribute scenes with timing before stock fetch (needed for duration field)
        from assembler.assembler import VideoAssembler
        assembler_tmp = VideoAssembler(
            resolution=os.getenv("VIDEO_RESOLUTION", "1920x1080"),
            fps=int(os.getenv("VIDEO_FPS", "30")),
            font_path=os.getenv("FONT_PATH", "C:/Windows/Fonts/arial.ttf"),
            font_size=int(os.getenv("FONT_SIZE", "48")),
        )
        duration_audio = assembler_tmp.get_audio_duration(voiceover_path)
        words = assembler_tmp.analyze_speech(voiceover_path)
        scenes = assembler_tmp.distribute_scenes_smart(scenes, duration_audio, words)

        # Assign varied Ken Burns effects
        KB_EFFECTS = [
            "zoom_in", "pan_right", "zoom_out", "pan_left",
            "pan_up", "zoom_in", "pan_down", "pan_right",
            "zoom_out", "pan_left", "zoom_in", "pan_up",
            "static", "pan_down"
        ]
        for i, scene in enumerate(scenes):
            scene["ken_burns"] = KB_EFFECTS[i % len(KB_EFFECTS)]

        video_target_pct = int(os.getenv("VIDEO_TARGET_PCT", "50"))
        scenes = self.fetch_stock_media(scenes, image_dir, video_target_pct)

        # Step 5c: Kling cold open (optional — set KLING_COLD_OPEN=true in config.env)
        use_kling = os.getenv("KLING_COLD_OPEN", "false").lower() == "true"
        kling_scenes = int(os.getenv("KLING_COLD_OPEN_SCENES", "5"))
        if use_kling and self.fal_key:
            scenes = self.generate_kling_cold_open(scenes, image_dir)

        # Save scenes.json with media_type + media_path populated
        with open(os.path.join(project_dir, "scenes.json"), "w", encoding="utf-8") as f:
            json.dump(scenes, f, indent=2, ensure_ascii=False)
        print(f"    ✅ scenes.json updated with stock media assignments")

        # Step 5b: Generate AI images (only for scenes without stock media)
        self.generate_images(scenes, image_dir)

        # Step 6: Assemble (stock already fetched — skip re-fetch inside)
        video_path = os.path.join(project_dir, "final.mp4")
        self.assemble_video(voiceover_path, scenes, image_dir, video_path, music_path)

        # Step 7: Add background music
        video_with_music = os.path.join(project_dir, "final_music.mp4")
        try:
            from music_selector import pick_track, mix_music
            print(f"\n{'='*60}")
            print(f"STEP 7: Adding background music")
            print(f"{'='*60}")
            track = pick_track(topic, os.getenv("IMAGE_BASE_STYLE", ""))
            mix_music(video_path, video_with_music, track)
            video_path = video_with_music
        except Exception as e:
            print(f"  [music] Skipped: {e}")

        # Save metadata
        metadata = {
            "topic": topic,
            "title": script.get("title", topic),
            "description": script.get("description", ""),
            "tags": script.get("tags", []),
            "duration_target_min": duration_min,
            "scene_count": len(scenes),
            "project_dir": project_dir,
            "video_path": video_path,
        }
        with open(os.path.join(project_dir, "metadata.json"), "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2, ensure_ascii=False)

        print(f"\n{'#'*60}")
        print(f"PIPELINE COMPLETE!")
        print(f"   Video: {video_path}")
        print(f"   Title: {script.get('title', topic)}")
        print(f"{'#'*60}")

        return metadata

    # =========================================
    # Helpers
    # =========================================
    def _chunk_text(self, text: str, max_chars: int = 4500) -> list[str]:
        """Split text into chunks at sentence boundaries."""
        sentences = []
        current = ""
        for char in text:
            current += char
            if char in ".!?" and len(current) > 20:
                sentences.append(current.strip())
                current = ""
        if current.strip():
            sentences.append(current.strip())

        chunks = []
        current_chunk = ""
        for sentence in sentences:
            if len(current_chunk) + len(sentence) + 1 > max_chars:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                current_chunk = sentence
            else:
                current_chunk += " " + sentence

        if current_chunk.strip():
            chunks.append(current_chunk.strip())

        return chunks if chunks else [text]

    def _extract_json(self, text: str):
        """Extract JSON from LLM response (handles markdown code blocks and truncated JSON)."""
        import re

        def try_parse(s):
            try:
                return json.loads(s)
            except json.JSONDecodeError:
                return None

        # Try code block first
        match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
        if match:
            result = try_parse(match.group(1))
            if result is not None:
                return result

        # Try whole response
        result = try_parse(text)
        if result is not None:
            return result

        # Find first [ or { and try from there
        for i, char in enumerate(text):
            if char in "{[":
                snippet = text[i:]
                result = try_parse(snippet)
                if result is not None:
                    return result
                # Try to recover truncated JSON array by closing it
                if char == "[":
                    last_obj = snippet.rfind("},")
                    if last_obj == -1:
                        last_obj = snippet.rfind("}")
                    if last_obj > 0:
                        truncated = snippet[:last_obj+1] + "]"
                        result = try_parse(truncated)
                        if result is not None:
                            print(f"    ⚠️  JSON was truncated — recovered {len(result)} items")
                            return result
                # Try to recover truncated JSON object by closing it
                if char == "{":
                    last_val = snippet.rfind('",')
                    if last_val == -1:
                        last_val = snippet.rfind('"')
                    if last_val > 0:
                        truncated = snippet[:last_val+1] + "}"
                        result = try_parse(truncated)
                        if result is not None:
                            print(f"    ⚠️  JSON object was truncated — recovered partial response")
                            return result
                break

        raise ValueError(f"Could not extract JSON from response: {text[:200]}...")


if __name__ == "__main__":
    import sys

    print("=" * 40)
    print("  YouTube Automation Pipeline")
    print("=" * 40)

    topic = input("\nTopic / Story premise:\n> ").strip()

    type_input = input("\nType [s = story / f = factual] (default: f):\n> ").strip().lower()
    video_type = "story" if type_input == "s" else "factual"

    duration_input = input("\nDuration in minutes (default: 5):\n> ").strip()
    duration = int(duration_input) if duration_input.isdigit() else 5

    image_style = input("\nImage style (leave blank to skip):\n> ").strip()

    print("\nVisual style — describe what you want the video to look like:")
    print("Examples: 'divers exploring dark ocean, submarines, sea creatures'")
    print("          'ancient ruins, torches, stone carvings, desert landscapes'")
    print("          'dark forest, wolves, moonlight, fog'")
    print("Leave blank for auto (Claude decides based on topic)")
    focus_input = input("> ").strip()
    focus = focus_input if focus_input else "auto — match the topic visually"

    video_pct_input = input("\nTarget % of scenes as video clips (0-100, default: 50):\n> ").strip()
    video_pct = int(video_pct_input) if video_pct_input.isdigit() else 50

    print()
    print(f"Topic:    {topic}")
    print(f"Type:     {video_type}")
    print(f"Duration: {duration} min")
    print(f"Style:    {image_style or '(none)'}")
    print(f"Focus:    {focus}")
    print(f"Video %:  {video_pct}% (soft target)")
    confirm = input("\nRun? [y/n]: ").strip().lower()
    if confirm != "y":
        print("Cancelled.")
        sys.exit(0)

    if image_style:
        os.environ["IMAGE_BASE_STYLE"] = image_style
    os.environ["VIDEO_TYPE"] = video_type
    os.environ["VISUAL_FOCUS"] = focus
    os.environ["VIDEO_TARGET_PCT"] = str(video_pct)

    pipeline = YouTubePipeline()
    result = pipeline.run(topic, duration)
    print(json.dumps(result, indent=2))
