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
        self.anthropic_key = os.getenv("ANTHROPIC_API_KEY")
        self.elevenlabs_key = os.getenv("ELEVENLABS_API_KEY")
        self.elevenlabs_voice = os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")
        self.elevenlabs_model = os.getenv("ELEVENLABS_MODEL", "eleven_multilingual_v2")
        self.fal_key = os.getenv("FAL_KEY")
        self.fal_model = os.getenv("FAL_MODEL", "fal-ai/flux/schnell")
        self.brave_key = os.getenv("BRAVE_API_KEY")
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
            user = (
                f"Topic: {topic}\n"
                f"Target Duration: {duration_min} minutes\n\n"
                f"Research Brief:\n{research_brief}"
            )
        raw = self._call_claude(system, user, max_tokens=16000)

        # Parse JSON from response
        script = self._extract_json(raw)
        total_words = sum(len(s["text"].split()) for s in script.get("script", []))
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
        user = f"Script sections:\n{script_text}"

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
        """Generate voiceover audio from script using ElevenLabs."""
        print(f"\n{'='*60}")
        print(f"🎙️ STEP 4: Generating voiceover")
        print(f"{'='*60}")

        # Combine all script text
        full_text = " ".join(s["text"] for s in script["script"])
        print(f"    Text length: {len(full_text)} characters")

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

            # Rate limit
            if i < len(chunks) - 1:
                time.sleep(1)

        # Concatenate audio parts with FFmpeg
        if len(audio_parts) == 1:
            os.rename(audio_parts[0], output_path)
        else:
            concat_file = output_path + ".concat.txt"
            with open(concat_file, "w") as f:
                for p in audio_parts:
                    # Use absolute path to avoid ffmpeg relative path issues
                    abs_p = os.path.abspath(p).replace("\\", "/")
                    f.write(f"file '{abs_p}'\n")

            import subprocess
            subprocess.run([
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0",
                "-i", concat_file,
                "-c:a", "libmp3lame", "-b:a", "192k",
                output_path,
            ], capture_output=True, check=True)

            # Cleanup
            os.remove(concat_file)
            for p in audio_parts:
                os.remove(p)

        size_mb = os.path.getsize(output_path) / (1024 * 1024)
        print(f"    ✅ Voiceover saved: {output_path} ({size_mb:.1f} MB)")
        return output_path

    # =========================================
    # Step 5: Generate Images
    # =========================================
    def generate_images(self, scenes: list[dict], output_dir: str) -> str:
        """Generate images for each scene using Flux via fal.ai."""
        print(f"\n{'='*60}")
        print(f"🖼️ STEP 5: Generating {len(scenes)} images")
        print(f"{'='*60}")

        os.makedirs(output_dir, exist_ok=True)
        import fal_client

        for i, scene in enumerate(scenes):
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

        assembler = VideoAssembler(
            resolution=os.getenv("VIDEO_RESOLUTION", "1920x1080"),
            fps=int(os.getenv("VIDEO_FPS", "30")),
            font_path=os.getenv("FONT_PATH", "C:/Windows/Fonts/arial.ttf"),
            font_size=int(os.getenv("FONT_SIZE", "48")),
        )
        return assembler.assemble(voiceover_path, scenes, image_dir, output_path, music_path)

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
        print(f"🎉 PIPELINE COMPLETE!")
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

    if len(sys.argv) < 2:
        print("Usage: python pipeline.py \"Topic\" [duration_min] [\"image style\"]")
        print()
        print("Examples:")
        print("  python pipeline.py \"WWII story\" 5 \"photorealistic, cinematic, 1940s WWII, muted tones, European forest, film grain\"")
        print("  python pipeline.py \"AI business tips\" 40 \"clean corporate, flat design, blue tones, modern\"")
        print("  python pipeline.py \"Bedtime story\" 10")
        sys.exit(1)

    topic = sys.argv[1]
    duration = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    image_style = sys.argv[3] if len(sys.argv) > 3 else ""
    video_type = sys.argv[4] if len(sys.argv) > 4 else "factual"  # "story" or "factual"

    if image_style:
        os.environ["IMAGE_BASE_STYLE"] = image_style
        print(f"Image style: {image_style}")

    if video_type == "story":
        os.environ["VIDEO_TYPE"] = "story"
        print(f"Mode: Story")
    else:
        os.environ["VIDEO_TYPE"] = "factual"
        print(f"Mode: Factual")

    pipeline = YouTubePipeline()
    result = pipeline.run(topic, duration)
    print(json.dumps(result, indent=2))
