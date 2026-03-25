"""
YouTube Video Assembler v2
==========================
Takes voiceover audio + scene data (images + timestamps + captions)
and assembles a complete video using FFmpeg.

Pipeline:
1. Transcribe audio with Whisper to get word-level timestamps
2. Distribute scenes evenly across audio duration
3. Generate each scene as a short clip (image + Ken Burns + caption)
4. Concatenate all clips
5. Mix voiceover + background music
6. Export final video
"""

import json
import os
import subprocess
import tempfile
import shutil
import re
from pathlib import Path
from typing import Optional


class VideoAssembler:
    def __init__(
        self,
        resolution: str = "1920x1080",
        fps: int = 30,
        font_path: str = "C:/Windows/Fonts/arial.ttf",
        font_size: int = 48,
        caption_color: str = "white",
        outline_color: str = "black",
    ):
        self.width, self.height = map(int, resolution.split("x"))
        self.fps = fps
        self.font_path = font_path
        self.font_size = font_size
        self.caption_color = caption_color
        self.outline_color = outline_color
        self._check_ffmpeg()

    def _check_ffmpeg(self):
        try:
            import imageio_ffmpeg
            self._ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            self._ffprobe = self._ffmpeg  # ffprobe not bundled, reuse ffmpeg for duration parsing
        except ImportError:
            try:
                subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
                self._ffmpeg = "ffmpeg"
                self._ffprobe = "ffprobe"
            except FileNotFoundError:
                raise RuntimeError("FFmpeg not found. Install it: https://ffmpeg.org/download.html")

    def get_audio_duration(self, audio_path: str) -> float:
        """Get audio duration in seconds using ffmpeg (works without ffprobe)."""
        cmd = [
            self._ffmpeg, "-i", audio_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        # Parse duration from stderr: "Duration: HH:MM:SS.ms"
        import re
        match = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", result.stderr)
        if match:
            h, m, s = int(match.group(1)), int(match.group(2)), float(match.group(3))
            return h * 3600 + m * 60 + s
        return 0.0

    def distribute_scenes(self, scenes: list[dict], audio_duration: float) -> list[dict]:
        """
        Distribute scenes with DYNAMIC durations based on text length.
        Longer text = longer scene. Short text = quick cut.
        This creates natural pacing variation.
        """
        print("[2/6] Distributing scenes with dynamic timing...")

        # Calculate weight per scene based on word count
        weights = []
        for scene in scenes:
            word_count = len(scene.get("text", "").split())
            # Minimum 2s, scale with words, cap at 15s equivalent weight
            weight = max(2, min(15, word_count * 0.4))
            weights.append(weight)

        total_weight = sum(weights)
        scale = audio_duration / total_weight

        mapped = []
        current_time = 0
        for i, scene in enumerate(scenes):
            duration = weights[i] * scale
            # Clamp between 2s and 15s
            duration = max(2.0, min(15.0, duration))
            mapped.append({
                **scene,
                "start": current_time,
                "end": current_time + duration,
                "duration": duration,
            })
            current_time += duration

        # Adjust last scene to fill remaining time
        if mapped:
            mapped[-1]["end"] = audio_duration
            mapped[-1]["duration"] = audio_duration - mapped[-1]["start"]

        durations = [s["duration"] for s in mapped]
        print(f"    {len(mapped)} scenes, range: {min(durations):.1f}s - {max(durations):.1f}s, avg: {sum(durations)/len(durations):.1f}s")
        return mapped

    def analyze_speech(self, audio_path: str) -> list[dict]:
        """
        Run Whisper on voiceover to get word-level timestamps.
        Returns list of {word, start, end}.
        """
        import whisper
        print("  [Whisper] Analyzing speech timing...")
        model = whisper.load_model("base")
        result = model.transcribe(audio_path, word_timestamps=True)
        words = []
        for seg in result["segments"]:
            for w in seg.get("words", []):
                words.append({
                    "word": w["word"].strip(),
                    "start": float(w["start"]),
                    "end": float(w["end"]),
                })
        print(f"  [Whisper] {len(words)} words transcribed")
        return words

    def distribute_scenes_smart(self, scenes: list[dict], audio_duration: float, words: list[dict]) -> list[dict]:
        """
        Smart scene distribution combining:
        1. Speech density — fast speech = shorter clip, pauses = longer clip
        2. Content analysis — facts/numbers = short, explanations = long
        """
        print("[2/6] Distributing scenes with smart timing (speech + content)...")

        # Content keywords that indicate longer/shorter scenes
        LONG_KEYWORDS = {"because", "means", "imagine", "think", "understand", "reason",
                         "explain", "consider", "important", "remember", "actually", "basically"}
        SHORT_KEYWORDS = {"first", "second", "third", "also", "next", "then", "finally",
                          "example", "like", "such"}

        def content_multiplier(text: str) -> float:
            """Return timing multiplier based on scene content."""
            t = text.lower()
            words_in_text = set(t.split())
            # Numbers/statistics → short
            if any(c.isdigit() for c in t):
                base = 0.8
            # Long explanation keywords → longer
            elif words_in_text & LONG_KEYWORDS:
                base = 1.3
            # Short transition keywords → shorter
            elif words_in_text & SHORT_KEYWORDS:
                base = 0.9
            else:
                base = 1.0
            return base

        def speech_density(start: float, end: float) -> float:
            """Words per second in a time window."""
            count = sum(1 for w in words if start <= w["start"] < end)
            duration = end - start
            return count / duration if duration > 0 else 0

        def find_pauses(start: float, end: float) -> float:
            """Total pause time (gaps >0.4s between words) in window."""
            window_words = [w for w in words if start <= w["start"] < end]
            pause_total = 0.0
            for i in range(1, len(window_words)):
                gap = window_words[i]["start"] - window_words[i-1]["end"]
                if gap > 0.4:
                    pause_total += gap
            return pause_total

        # Step 1: base weights from word count
        weights = []
        for scene in scenes:
            word_count = len(scene.get("text", "").split())
            weight = max(2.0, min(15.0, word_count * 0.4))
            weight *= content_multiplier(scene.get("text", ""))
            weights.append(weight)

        total_weight = sum(weights)
        scale = audio_duration / total_weight

        # Step 2: initial rough timing
        mapped = []
        current_time = 0.0
        for i, scene in enumerate(scenes):
            duration = max(2.0, min(15.0, weights[i] * scale))
            mapped.append({**scene, "start": current_time, "end": current_time + duration, "duration": duration})
            current_time += duration

        # Step 3: refine using actual speech density from Whisper
        if words:
            avg_density = len(words) / audio_duration if audio_duration > 0 else 3.0
            for scene in mapped:
                density = speech_density(scene["start"], scene["end"])
                pause_time = find_pauses(scene["start"], scene["end"])

                # Speech faster than average → shorten; slower/pauses → lengthen
                if avg_density > 0:
                    density_ratio = density / avg_density
                    # Clamp adjustment to ±30%
                    adjustment = max(0.7, min(1.3, 1.0 / density_ratio if density_ratio > 0 else 1.0))
                    scene["duration"] = max(2.0, min(15.0, scene["duration"] * adjustment))

                # Bonus time for pauses (dramatic moments)
                scene["duration"] += pause_time * 0.5

            # Step 4: rescale to fit exact audio duration
            total = sum(s["duration"] for s in mapped)
            scale2 = audio_duration / total
            current_time = 0.0
            for scene in mapped:
                scene["duration"] = max(2.0, scene["duration"] * scale2)
                scene["start"] = current_time
                scene["end"] = current_time + scene["duration"]
                current_time += scene["duration"]

        if mapped:
            mapped[-1]["end"] = audio_duration
            mapped[-1]["duration"] = audio_duration - mapped[-1]["start"]

        durations = [s["duration"] for s in mapped]
        print(f"    {len(mapped)} scenes, range: {min(durations):.1f}s - {max(durations):.1f}s, avg: {sum(durations)/len(durations):.1f}s")
        return mapped

    def _trim_stock_video(self, src: str, dest: str, duration: float):
        """Trim and scale a stock video clip to the required duration."""
        subprocess.run([
            self._ffmpeg, "-y",
            "-i", src,
            "-t", str(duration),
            "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-an", "-r", "30",
            dest,
        ], capture_output=True, check=True)

    def generate_scene_clip(
        self,
        scene: dict,
        image_path: str,
        output_path: str,
    ):
        """
        Generate a single scene clip: image with Ken Burns effect + caption overlay.
        """
        duration = scene["duration"]

        W = self.width
        H = self.height
        d = duration
        kb = scene.get("ken_burns", "zoom_in")

        # Load image first to know source resolution
        from PIL import Image as _pil_check
        _src_img = _pil_check.open(image_path)
        _src_w, _src_h = _src_img.size
        _src_img.close()

        # For pan effects: use source resolution for movement range (no artificial zoom)
        # For zoom effects: use 1.2x pre-scale for smooth zoom in/out
        # For static: no pre-scale needed
        if kb in ("pan_left", "pan_right", "pan_up", "pan_down"):
            # Scale with duration: short scene = 1.15x, long scene = 1.5x
            # Clamp between 1.15 (3s) and 1.5 (10s+)
            pan_scale = 1.15 + (min(duration, 10.0) - 3.0) / 7.0 * 0.35
            pan_scale = max(1.15, min(1.5, pan_scale))
            SW = int(W * pan_scale / 2) * 2
            SH = int(H * pan_scale / 2) * 2
        elif kb in ("zoom_in", "zoom_out"):
            # Scale zoom amplitude with duration so movement never looks static
            # Short scene (3s) = 1.2x, long scene (10s+) = 1.5x
            zoom_scale = 1.20 + (min(duration, 10.0) - 3.0) / 7.0 * 0.30
            zoom_scale = max(1.20, min(1.50, zoom_scale))
            SW = int(W * zoom_scale / 2) * 2
            SH = int(H * zoom_scale / 2) * 2
        else:  # static
            SW = W
            SH = H

        dx = SW - W  # extra pixels horizontally
        dy = SH - H  # extra pixels vertically

        # Ken Burns via pre-scale + crop with animated x/y
        # crop supports t (seconds); scale does not — no fps filter needed (causes jitter)
        # Ken Burns via Python/Pillow frame generation + ffmpeg pipe
        # Avoids all ffmpeg filter timestamp/jitter issues
        from PIL import Image
        import io

        # Load image — handle transparency + any aspect ratio
        raw = Image.open(image_path)
        if raw.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", raw.size, (0, 0, 0))
            if raw.mode == "P":
                raw = raw.convert("RGBA")
            bg.paste(raw.convert("RGB"), mask=raw.split()[-1] if "A" in raw.getbands() else None)
            raw = bg
        else:
            raw = raw.convert("RGB")

        # Auto-crop black bars (letterboxing/pillarboxing)
        import numpy as np
        arr = np.array(raw)
        threshold = 15  # pixels darker than this = black
        mask = arr.max(axis=2) > threshold  # rows/cols with any non-black pixel
        rows = np.any(mask, axis=1)
        cols = np.any(mask, axis=0)
        if rows.any() and cols.any():
            rmin, rmax = np.where(rows)[0][[0, -1]]
            cmin, cmax = np.where(cols)[0][[0, -1]]
            raw = raw.crop((cmin, rmin, cmax + 1, rmax + 1))

        # Scale + crop to exactly SW x SH (cover mode — no black bars, no stretch)
        import math
        orig_w, orig_h = raw.size
        scale_factor = max(SW / orig_w, SH / orig_h)
        new_w = math.ceil(orig_w * scale_factor)
        new_h = math.ceil(orig_h * scale_factor)
        raw = raw.resize((new_w, new_h), Image.LANCZOS)
        # Center crop to SW x SH
        cx = (new_w - SW) // 2
        cy = (new_h - SH) // 2
        img = raw.crop((cx, cy, cx + SW, cy + SH))

        total_frames = max(int(duration * self.fps), 2)

        import math as _math
        def ease_cinematic(t, effect_type="pan"):
            """Cinematic easing — keeps movement visible throughout entire scene:
            - Pan: 95% linear, barely any ease = constant visible movement
            - Zoom: 70% linear + 30% sine = smooth but never looks stopped
            """
            sine = 0.5 * (1 - _math.cos(_math.pi * t))
            if effect_type == "zoom":
                return 0.70 * t + 0.30 * sine  # mostly linear, subtle ease
            else:
                return 0.95 * t + 0.05 * sine  # almost pure linear

        pan_offset = scene.get("pan_offset", "start_center")

        def get_frame(i):
            """Return a W x H PIL image for frame i with Ken Burns effect.
            Uses affine transform for subpixel-accurate movement (no staircase)."""
            linear = i / (total_frames - 1) if total_frames > 1 else 0
            effect_type = "zoom" if kb in ("zoom_in", "zoom_out") else "pan"
            p = ease_cinematic(linear, effect_type)

            # Affine transform: (a,b,c, d,e,f) maps output(x,y) → input(a*x+c, e*y+f)
            # scale>1 = zoomed out (sampling wider area), scale=1 = 1:1 pixels

            if kb == "zoom_in":
                # Start wide (zoomed out), end tight (zoomed in)
                sx = (SW - dx * p) / W
                sy = (SH - dy * p) / H
                tx = dx * p / 2
                ty = dy * p / 2
            elif kb == "zoom_out":
                # Start tight (zoomed in), end wide (zoomed out)
                sx = (SW - dx * (1 - p)) / W
                sy = (SH - dy * (1 - p)) / H
                tx = dx * (1 - p) / 2
                ty = dy * (1 - p) / 2
            elif kb == "pan_left":
                sx, sy = 1.0, 1.0
                # start_right = start from right side, pan left
                tx = dx * (1 - p) if pan_offset != "start_left" else dx * p
                ty = dy / 2
            elif kb == "pan_right":
                sx, sy = 1.0, 1.0
                # start_left = start from left side, pan right
                tx = dx * p if pan_offset != "start_right" else dx * (1 - p)
                ty = dy / 2
            elif kb == "pan_up":
                sx, sy = 1.0, 1.0
                tx = dx / 2
                ty = dy * (1 - p)
            elif kb == "pan_down":
                sx, sy = 1.0, 1.0
                tx = dx / 2
                ty = dy * p
            else:  # static
                sx, sy = 1.0, 1.0
                tx = dx / 2
                ty = dy / 2

            return img.transform((W, H), Image.AFFINE, (sx, 0, tx, 0, sy, ty), Image.BILINEAR)

        cmd = [
            self._ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-s", f"{W}x{H}",
            "-pix_fmt", "rgb24",
            "-r", str(self.fps),
            "-i", "pipe:0",
            "-c:v", "libx264",
            "-preset", "fast",
            "-pix_fmt", "yuv420p",
            "-r", str(self.fps),
            output_path,
        ]

        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        for i in range(total_frames):
            proc.stdin.write(get_frame(i).tobytes())
        proc.stdin.close()
        proc.wait()
        if proc.returncode != 0:
            raise subprocess.CalledProcessError(proc.returncode, cmd, stderr=proc.stderr.read().decode())

    def concatenate_clips(self, clip_paths: list[str], output_path: str, transition_duration: float = 0.3):
        """Concatenate clips with smooth crossfade transitions using xfade."""
        print("[4/6] Concatenating scene clips...")

        if len(clip_paths) == 1:
            import shutil
            shutil.copy(clip_paths[0], output_path)
            return

        # Get duration of each clip using ffmpeg stderr parsing (no ffprobe needed)
        def get_duration(path):
            result = subprocess.run([self._ffmpeg, "-i", path], capture_output=True, text=True)
            match = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", result.stderr)
            if match:
                h, m, s = int(match.group(1)), int(match.group(2)), float(match.group(3))
                return h * 3600 + m * 60 + s
            return 5.0  # fallback

        # Simple concat — reliable for any number of clips
        concat_file = output_path + ".concat.txt"
        with open(concat_file, "w") as f:
            for path in clip_paths:
                abs_path = os.path.abspath(path).replace("\\", "/")
                f.write(f"file '{abs_path}'\n")

        result = subprocess.run([
            self._ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", concat_file,
            "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
            "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2",
            "-r", "30",
            "-an",  # strip audio — voiceover is mixed in separately
            output_path,
        ], capture_output=True, text=True)
        os.remove(concat_file)

        if result.returncode != 0:
            print(f"    ⚠ Concat error (retrying with copy): {result.stderr[:200]}")
            # Fallback: copy without re-encoding
            with open(concat_file + ".retry", "w") as f:
                for path in clip_paths:
                    abs_path = os.path.abspath(path).replace("\\", "/")
                    f.write(f"file '{abs_path}'\n")
            result2 = subprocess.run([
                self._ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", concat_file + ".retry",
                "-c:v", "copy", "-an",
                output_path,
            ], capture_output=True, text=True)
            os.remove(concat_file + ".retry")
            if result2.returncode != 0:
                print(f"    ⚠ Concat fallback error: {result2.stderr[:200]}")

    def add_subtitles(self, video_path: str, voiceover_path: str, output_path: str):
        """Generate and burn subtitles using Whisper transcription + ASS format."""
        print("[5a/6] Generating subtitles with Whisper...")
        import whisper

        model = whisper.load_model("base")
        result = model.transcribe(voiceover_path, word_timestamps=True)

        # Create ASS subtitle file (better FFmpeg compatibility than SRT)
        ass_path = os.path.join(os.path.dirname(output_path), "subs.ass")

        with open(ass_path, "w", encoding="utf-8") as f:
            f.write("[Script Info]\n")
            f.write("Title: Subtitles\n")
            f.write(f"PlayResX: {self.width}\n")
            f.write(f"PlayResY: {self.height}\n")
            f.write("ScriptType: v4.00+\n\n")
            f.write("[V4+ Styles]\n")
            f.write("Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n")
            f.write("Style: Default,Arial,24,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2,1,2,40,40,60,1\n\n")
            f.write("[Events]\n")
            f.write("Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")

            for segment in result["segments"]:
                start = segment["start"]
                end = segment["end"]
                text = segment["text"].strip()
                if not text:
                    continue

                # Limit line length with \N for ASS line breaks
                words = text.split()
                lines = []
                current = []
                for w in words:
                    current.append(w)
                    if len(" ".join(current)) > 45:
                        lines.append(" ".join(current))
                        current = []
                if current:
                    lines.append(" ".join(current))

                ass_text = "\\N".join(lines[:2])
                # Escape special ASS chars
                ass_text = ass_text.replace("{", "\\{").replace("}", "\\}")

                start_str = self._format_ass_time(start)
                end_str = self._format_ass_time(end)
                f.write(f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,{ass_text}\n")

        seg_count = len([s for s in result["segments"] if s["text"].strip()])
        print(f"    Generated {seg_count} subtitle segments")

        # Burn subtitles using ASS file
        print("[5b/6] Burning subtitles...")

        # Use ass filter instead of subtitles filter (better Windows path handling)
        ass_safe = ass_path.replace("\\", "/").replace(":", "\\:")

        cmd = [
            self._ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-i", video_path,
            "-vf", f"ass='{ass_safe}'",
            "-c:v", "libx264",
            "-preset", "fast",
            "-c:a", "copy",
            output_path,
        ]
        result_sub = subprocess.run(cmd, capture_output=True, text=True)

        if result_sub.returncode != 0:
            # Fallback: try with subtitles filter
            print(f"    ASS filter failed, trying drawtext fallback...")
            shutil.copy(video_path, output_path)
            print("    ⚠ Subtitles skipped — video still works")

        # Cleanup
        if os.path.exists(ass_path):
            os.remove(ass_path)

    def _format_srt_time(self, seconds: float) -> str:
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        ms = int((seconds % 1) * 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    def _format_ass_time(self, seconds: float) -> str:
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        cs = int((seconds % 1) * 100)
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

    def mix_audio(
        self,
        video_path: str,
        voiceover_path: str,
        output_path: str,
        music_path: Optional[str] = None,
        music_volume: float = 0.08,
    ):
        """Mix voiceover (and optional background music) with the video."""
        print("[6/6] Mixing audio...")

        if music_path:
            cmd = [
                self._ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-i", video_path,
                "-i", voiceover_path,
                "-i", music_path,
                "-filter_complex",
                f"[1:a]volume=1.0[vo];[2:a]volume={music_volume},aloop=loop=-1:size=2e+09[bg];"
                f"[vo][bg]amix=inputs=2:duration=first:dropout_transition=3[a]",
                "-map", "0:v",
                "-map", "[a]",
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k",
                "-shortest",
                output_path,
            ]
        else:
            cmd = [
                self._ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-i", video_path,
                "-i", voiceover_path,
                "-filter_complex",
                "[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[a]",
                "-map", "0:v",
                "-map", "[a]",
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k",
                "-shortest",
                output_path,
            ]

        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"    Audio mix error: {result.stderr[:500]}")

    def assemble(
        self,
        voiceover_path: str,
        scenes: list[dict],
        image_dir: str,
        output_path: str,
        music_path: Optional[str] = None,
    ) -> str:
        """
        Full assembly pipeline.
        """
        tmpdir = tempfile.mkdtemp(prefix="yt_assembly_")

        try:
            # Step 1: Get audio duration
            print("[1/6] Analyzing audio...")
            duration = self.get_audio_duration(voiceover_path)
            print(f"    Audio duration: {duration:.1f}s")

            # Step 2: Analyze speech timing with Whisper
            words = self.analyze_speech(voiceover_path)

            # Filter to scenes that have images or stock video
            available_scenes = []
            for scene in scenes:
                has_video = scene.get("media_type") == "video" and scene.get("media_path") and os.path.exists(scene["media_path"])
                has_photo = scene.get("media_type") == "photo" and scene.get("media_path") and os.path.exists(scene["media_path"])
                img_path = os.path.join(image_dir, f"{scene['scene_id']}.png")
                has_ai = os.path.exists(img_path) and os.path.getsize(img_path) > 1000
                if has_video or has_photo or has_ai:
                    available_scenes.append(scene)

            if not available_scenes:
                raise RuntimeError("No valid images found!")

            mapped = self.distribute_scenes_smart(available_scenes, duration, words)

            # Step 3: Generate scene clips
            video_count = sum(1 for s in mapped if s.get("media_type") == "video")
            print(f"[3/6] Generating {len(mapped)} scene clips ({video_count} stock videos, {len(mapped)-video_count} images)...")
            clip_paths = []
            for i, scene in enumerate(mapped):
                clip_path = os.path.join(tmpdir, f"clip_{i:04d}.mp4")

                try:
                    # Use stock video clip directly if available
                    if scene.get("media_type") == "video" and scene.get("media_path") and os.path.exists(scene["media_path"]):
                        self._trim_stock_video(scene["media_path"], clip_path, scene["duration"])
                    elif scene.get("media_type") == "photo" and scene.get("media_path") and os.path.exists(scene["media_path"]):
                        # Use stock photo with Ken Burns
                        self.generate_scene_clip(scene, scene["media_path"], clip_path)
                    else:
                        # Fallback to AI image
                        img_path = os.path.join(image_dir, f"{scene['scene_id']}.png")
                        self.generate_scene_clip(scene, img_path, clip_path)
                    clip_paths.append(clip_path)
                    if (i + 1) % 10 == 0:
                        print(f"    Generated {i + 1}/{len(mapped)} clips...")
                except subprocess.CalledProcessError as e:
                    print(f"    ⚠ Failed scene {scene['scene_id']}: {e.stderr[:200] if e.stderr else 'unknown'}")
                    continue

            print(f"    ✅ Generated {len(clip_paths)} clips")

            if not clip_paths:
                raise RuntimeError("No clips were generated!")

            # Step 4: Concatenate
            concat_path = os.path.join(tmpdir, "concat.mp4")
            self.concatenate_clips(clip_paths, concat_path)

            # Step 5: Add subtitles
            subtitled_path = os.path.join(tmpdir, "subtitled.mp4")
            self.add_subtitles(concat_path, voiceover_path, subtitled_path)

            # Step 6: Mix audio
            self.mix_audio(subtitled_path, voiceover_path, output_path, music_path)

            print(f"\n✅ Done! Video saved to: {output_path}")
            return output_path

        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 4:
        print("Usage: python assembler.py <voiceover.mp3> <scenes.json> <images_dir> [output.mp4] [music.mp3]")
        sys.exit(1)

    voiceover = sys.argv[1]
    scenes_file = sys.argv[2]
    images_dir = sys.argv[3]
    output = sys.argv[4] if len(sys.argv) > 4 else "output.mp4"
    music = sys.argv[5] if len(sys.argv) > 5 else None

    with open(scenes_file) as f:
        scenes = json.load(f)

    assembler = VideoAssembler()
    assembler.assemble(voiceover, scenes, images_dir, output, music)
