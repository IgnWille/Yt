"""
CapCut-style word-by-word highlight captions.
Burns captions directly into the video with current word highlighted.
"""
import os
import sys
import subprocess
import shutil
import whisper

# Config
WORDS_PER_GROUP = 4  # How many words shown at once
FONT = "Arial"
FONT_SIZE = 28
PRIMARY_COLOR = "&H00FFFFFF"   # White (unhighlighted words)
HIGHLIGHT_COLOR = "&H0000FFFF" # Yellow (current word)
OUTLINE_COLOR = "&H00000000"   # Black outline
BG_COLOR = "&H80000000"        # Semi-transparent black background


def transcribe(audio_path):
    """Get word-level timestamps from Whisper."""
    print("Transcribing with Whisper (word-level)...")
    model = whisper.load_model("base")
    result = model.transcribe(audio_path, word_timestamps=True)

    words = []
    for seg in result["segments"]:
        for w in seg.get("words", []):
            words.append({
                "word": w["word"].strip(),
                "start": w["start"],
                "end": w["end"],
            })

    print(f"  {len(words)} words transcribed")
    return words


def format_ass_time(seconds):
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int((seconds % 1) * 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def create_ass(words, ass_path, width=1920, height=1080):
    """
    Create ASS subtitle file with word-by-word highlighting.
    Shows WORDS_PER_GROUP words at a time, highlights current word.
    """
    print("Creating CapCut-style ASS subtitles...")

    # Group words
    groups = []
    for i in range(0, len(words), WORDS_PER_GROUP):
        group = words[i:i + WORDS_PER_GROUP]
        groups.append(group)

    with open(ass_path, "w", encoding="utf-8") as f:
        # Header
        f.write("[Script Info]\n")
        f.write("Title: CapCut Style Captions\n")
        f.write(f"PlayResX: {width}\n")
        f.write(f"PlayResY: {height}\n")
        f.write("ScriptType: v4.00+\n")
        f.write("WrapStyle: 0\n\n")

        # Styles
        f.write("[V4+ Styles]\n")
        f.write("Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n")
        f.write(f"Style: Default,{FONT},{FONT_SIZE},{PRIMARY_COLOR},&H000000FF,{OUTLINE_COLOR},{BG_COLOR},-1,0,0,0,100,100,0,0,3,2,0,2,40,40,60,1\n\n")

        # Events
        f.write("[Events]\n")
        f.write("Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")

        for group in groups:
            group_start = group[0]["start"]
            group_end = group[-1]["end"]

            # For each word in the group, create a line where THAT word is highlighted
            for wi, current_word in enumerate(group):
                word_start = current_word["start"]
                word_end = current_word["end"]

                # Build text with current word highlighted
                parts = []
                for wj, w in enumerate(group):
                    if wj == wi:
                        # Highlighted word - yellow, slightly bigger
                        parts.append(f"{{\\c{HIGHLIGHT_COLOR}\\fscx110\\fscy110\\b1}}{w['word']}{{\\c{PRIMARY_COLOR}\\fscx100\\fscy100\\b0}}")
                    else:
                        parts.append(w["word"])

                text = " ".join(parts)
                start_str = format_ass_time(word_start)
                end_str = format_ass_time(word_end)

                f.write(f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,{text}\n")

    print(f"  Created {sum(len(g) for g in groups)} caption events in {len(groups)} groups")


def burn_subtitles(video_path, ass_path, output_path):
    """Burn ASS subtitles into video."""
    print("Burning captions into video...")

    ass_safe = ass_path.replace("\\", "/").replace(":", "\\:")

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", video_path,
        "-vf", f"ass='{ass_safe}'",
        "-c:v", "libx264",
        "-preset", "fast",
        "-c:a", "copy",
        output_path,
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  ASS burn failed: {result.stderr[:500]}")
        print("  Trying subtitles filter instead...")

        # Fallback: convert ASS to SRT-style
        cmd2 = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", video_path,
            "-vf", f"subtitles='{ass_safe}'",
            "-c:v", "libx264",
            "-preset", "fast",
            "-c:a", "copy",
            output_path,
        ]
        result2 = subprocess.run(cmd2, capture_output=True, text=True)
        if result2.returncode != 0:
            print(f"  Fallback also failed: {result2.stderr[:300]}")
            print("  Saving without captions...")
            shutil.copy(video_path, output_path)
            return False

    print("  ✅ Captions burned!")
    return True


def main():
    if len(sys.argv) < 2:
        print("Usage: python add_captions.py <project_dir>")
        print("Example: python add_captions.py ./output/779ad37d")
        sys.exit(1)

    project = sys.argv[1]
    # Prefer final_v2 (latest assembly) over final
    video_path = os.path.join(project, "final_v2.mp4")
    if not os.path.exists(video_path):
        video_path = os.path.join(project, "final.mp4")
    print(f"Using video: {video_path}")

    voiceover = os.path.join(project, "voiceover.mp3")
    output_path = os.path.join(project, "final_captioned.mp4")
    ass_path = os.path.join(project, "captions.ass")

    if not os.path.exists(video_path):
        print(f"Video not found: {video_path}")
        sys.exit(1)

    # Step 1: Transcribe
    words = transcribe(voiceover)

    # Step 2: Create ASS
    create_ass(words, ass_path)

    # Step 3: Burn into video
    success = burn_subtitles(video_path, ass_path, output_path)

    if success:
        print(f"\n🎉 Done! Video with captions: {output_path}")
    else:
        print(f"\n⚠ Video saved without captions: {output_path}")


if __name__ == "__main__":
    main()
