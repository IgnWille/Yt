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
        """Break script into individual scenes with image prompts."""
        print(f"\n{'='*60}")
        print(f"🎬 STEP 3: Planning scenes")
        print(f"{'='*60}")

        system = self._load_prompt("scene_planner")
        script_text = json.dumps(script["script"], indent=2)
        focus = os.getenv("VISUAL_FOCUS", "objects")
        user = f"Visual Style: {focus}\n\nScript sections:\n{script_text}"

        raw = self._call_claude(system, user, max_tokens=16000)
        scenes = self._extract_json(raw)

        if isinstance(scenes, dict):
            scenes = scenes.get("scenes", [])

        print(f"    ✅ Planned {len(scenes)} scenes")
        return scenes

    # =========================================
    # Step 4: Generate Voiceover
    # =========================================
    def generate_voiceover(self, script: dict, output_path: str) -> str:
        """Generate voiceover audio. Uses Kokoro (local) in dev mode, ElevenLabs in prod."""
        print(f"\n{'='*60}")
        print(f"🎙️ STEP 4: Generating voiceover ({self.mode.upper()} mode)")
        print(f"{'='*60}")

        full_text = " ".join(s["text"] for s in script["script"])
        print(f"    Text length: {len(full_text)} characters")

        if self.mode == "dev":
            return self._generate_voiceover_kokoro(full_text, output_path)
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
        Uses quality-first cascade: Pexels video → Pexels photo → Pixabay video → Pixabay photo → AI fallback.

        video_target_pct: soft target for how many scenes should be videos (0-100).
                          Never sacrifices quality to hit the target.
        """
        from media_fetcher import fetch_scene_media

        print(f"\n{'='*60}")
        print(f"STEP 5b: Fetching stock media (video target: {video_target_pct}%)")
        print(f"{'='*60}")

        cache_dir = os.path.join(output_dir, "..", "media_cache")
        cache_dir = os.path.abspath(cache_dir)
        os.makedirs(cache_dir, exist_ok=True)
        os.makedirs(output_dir, exist_ok=True)

        total = len(scenes)
        video_target = round(total * video_target_pct / 100)
        video_count = 0
        used_clip_ids = set()  # shared across all scenes to avoid duplicate clips

        # Pre-assign which scenes get video slots — spread evenly across the video
        if video_target > 0:
            step = total / video_target
            video_slots = set(round(step * k) for k in range(video_target))
        else:
            video_slots = set()

        for i, scene in enumerate(scenes):
            scene_id = scene["scene_id"]
            keywords = scene.get("search_keywords") or " ".join(scene.get("image_prompt", "").split()[:6])
            duration = scene.get("duration", 5.0)
            output_path = os.path.join(output_dir, f"{scene_id}_media")

            # Prefer video only for pre-assigned evenly-spread slots
            prefer_video = i in video_slots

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
            else:
                scene["media_type"] = "ai"
                scene["media_path"] = None

        ai_count = sum(1 for s in scenes if s.get("media_type") == "ai")
        photo_count = sum(1 for s in scenes if s.get("media_type") == "photo")
        print(f"    Videos: {video_count} | Photos: {photo_count} | AI: {ai_count} (target was {video_target_pct}% video)")
        return scenes

    # =========================================
    # Step 5: Generate Images
    # =========================================
    def generate_images(self, scenes: list[dict], output_dir: str) -> str:
        """Generate images for each scene using Flux via fal.ai."""
        print(f"\n{'='*60}")
        ai_scenes = [s for s in scenes if s.get("media_type") == "ai" or not s.get("media_type")]
        print(f"STEP 5: Generating {len(ai_scenes)} AI images (stock media covers the rest)")
        print(f"{'='*60}")

        os.makedirs(output_dir, exist_ok=True)
        import fal_client

        for i, scene in enumerate(scenes):
            # Skip scenes that already have stock media
            if scene.get("media_type") in ("video", "photo"):
                continue

            img_path = os.path.join(output_dir, f"{scene['scene_id']}.png")

            # Skip if already generated (resume support)
            if os.path.exists(img_path):
                continue

            prompt = scene["image_prompt"]
            # Append base style to ensure visual consistency
            base_style = os.getenv("IMAGE_BASE_STYLE", "")
            if base_style:
                prompt = f"{prompt}. {base_style}"

            try:
                result = fal_client.subscribe(
                    self.fal_model,
                    arguments={
                        "prompt": prompt,
                        "image_size": "landscape_16_9",
                        "num_images": 1,
                    },
                )

                # Download the image
                img_url = result["images"][0]["url"]
                img_data = requests.get(img_url).content
                with open(img_path, "wb") as f:
                    f.write(img_data)

                if (i + 1) % 25 == 0:
                    print(f"    Generated {i + 1}/{len(scenes)} images...")

            except Exception as e:
                print(f"    ⚠ Failed scene {scene['scene_id']}: {e}")
                # Create a placeholder black image
                from PIL import Image
                img = Image.new("RGB", (1920, 1080), color=(20, 20, 30))
                img.save(img_path)

            # Small delay to avoid rate limits
            time.sleep(0.2)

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

        # Use smart Whisper timing (same as fix_video.py)
        duration = assembler.get_audio_duration(voiceover_path)
        words = assembler.analyze_speech(voiceover_path)
        mapped = assembler.distribute_scenes_smart(scenes, duration, words)

        # Assign varied Ken Burns effects
        KB_EFFECTS = [
            "zoom_in", "pan_right", "zoom_out", "pan_left",
            "pan_up", "zoom_in", "pan_down", "pan_right",
            "zoom_out", "pan_left", "zoom_in", "pan_up",
            "static", "pan_down"
        ]
        for i, scene in enumerate(mapped):
            scene["ken_burns"] = KB_EFFECTS[i % len(KB_EFFECTS)]

        # Fetch stock media (video target from env)
        video_target_pct = int(os.getenv("VIDEO_TARGET_PCT", "50"))
        mapped = self.fetch_stock_media(mapped, image_dir, video_target_pct)

        # Generate clips
        tmpdir = tempfile.mkdtemp(prefix="yt_pipeline_")
        clips = []
        print(f"[3/6] Generating {len(mapped)} scene clips...")
        for i, scene in enumerate(mapped):
            clip = os.path.join(tmpdir, f"clip_{i:04d}.mp4")
            media_type = scene.get("media_type", "ai")
            media_path = scene.get("media_path")
            try:
                if media_type == "video" and media_path and os.path.exists(media_path):
                    # Stock video: already trimmed/scaled, use directly
                    import shutil as _shutil
                    _shutil.copy(media_path, clip)
                    if i < 3: print(f"    [debug] Scene {scene['scene_id']}: STOCK VIDEO {media_path[-40:]}")
                elif media_type == "photo" and media_path and os.path.exists(media_path):
                    # Stock photo: apply Ken Burns same as AI image
                    assembler.generate_scene_clip(scene, media_path, clip)
                    if i < 3: print(f"    [debug] Scene {scene['scene_id']}: STOCK PHOTO {media_path[-40:]}")
                else:
                    # AI generated image
                    img = os.path.join(image_dir, f"{scene['scene_id']}.png")
                    if i < 3: print(f"    [debug] Scene {scene['scene_id']}: AI IMAGE (media_type={media_type}, path_exists={os.path.exists(media_path) if media_path else 'no_path'})")
                    assembler.generate_scene_clip(scene, img, clip)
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

        # Step 5: Images
        image_dir = os.path.join(project_dir, "images")
        self.generate_images(scenes, image_dir)

        # Step 6: Assemble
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
        """Extract JSON from LLM response (handles markdown code blocks)."""
        import re
        # Try to find JSON in code block
        match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
        if match:
            return json.loads(match.group(1))
        # Try parsing whole response
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Try finding first { or [
            for i, char in enumerate(text):
                if char in "{[":
                    try:
                        return json.loads(text[i:])
                    except json.JSONDecodeError:
                        continue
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
