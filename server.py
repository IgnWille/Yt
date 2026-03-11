"""
API Server for YouTube Automation Pipeline
============================================
Simple Flask API that n8n can call via HTTP Request nodes.

Endpoints:
  POST /generate         - Run full pipeline (topic → video)
  POST /research         - Research only
  POST /script           - Script generation only
  POST /voiceover        - Voiceover generation only
  POST /images           - Image generation only
  POST /assemble         - Video assembly only
  GET  /status/<id>      - Check pipeline status
  GET  /health           - Health check

Start: python server.py
Default: http://localhost:5555
"""

import os
import json
import threading
from flask import Flask, request, jsonify, send_file
from dotenv import load_dotenv

load_dotenv("config.env")

app = Flask(__name__)

# Store running jobs
jobs = {}


def run_pipeline_async(job_id: str, topic: str, duration: int, music_path: str = None):
    """Run pipeline in background thread."""
    from pipeline import YouTubePipeline

    jobs[job_id] = {"status": "running", "step": "starting", "topic": topic}

    try:
        pipeline = YouTubePipeline()
        result = pipeline.run(topic, duration, music_path)
        jobs[job_id] = {"status": "complete", "result": result}
    except Exception as e:
        jobs[job_id] = {"status": "error", "error": str(e)}


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": "youtube-automation"})


@app.route("/generate", methods=["POST"])
def generate():
    """
    Start full pipeline.
    Body: {"topic": "...", "duration_min": 40, "music_path": null}
    Returns: {"job_id": "...", "status": "started"}
    """
    data = request.json
    topic = data.get("topic")
    duration = data.get("duration_min", 40)
    music = data.get("music_path")

    if not topic:
        return jsonify({"error": "topic is required"}), 400

    import hashlib, time
    job_id = hashlib.md5(f"{topic}_{time.time()}".encode()).hexdigest()[:8]

    thread = threading.Thread(
        target=run_pipeline_async,
        args=(job_id, topic, duration, music),
        daemon=True,
    )
    thread.start()

    return jsonify({"job_id": job_id, "status": "started"})


@app.route("/generate-sync", methods=["POST"])
def generate_sync():
    """
    Run full pipeline synchronously (blocks until done).
    Useful for n8n with long timeout.
    Body: {"topic": "...", "duration_min": 40}
    """
    data = request.json
    topic = data.get("topic")
    duration = data.get("duration_min", 40)
    music = data.get("music_path")

    if not topic:
        return jsonify({"error": "topic is required"}), 400

    from pipeline import YouTubePipeline
    pipeline = YouTubePipeline()

    try:
        result = pipeline.run(topic, duration, music)
        return jsonify({"status": "complete", "result": result})
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 500


@app.route("/status/<job_id>", methods=["GET"])
def status(job_id):
    """Check job status."""
    job = jobs.get(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404
    return jsonify(job)


@app.route("/research", methods=["POST"])
def research_only():
    """Run research step only."""
    data = request.json
    topic = data.get("topic")
    if not topic:
        return jsonify({"error": "topic is required"}), 400

    from pipeline import YouTubePipeline
    pipeline = YouTubePipeline()
    brief = pipeline.research(topic)
    return jsonify({"topic": topic, "research": brief})


@app.route("/script", methods=["POST"])
def script_only():
    """Run script generation only."""
    data = request.json
    topic = data.get("topic")
    research = data.get("research", "")
    duration = data.get("duration_min", 40)

    if not topic:
        return jsonify({"error": "topic is required"}), 400

    from pipeline import YouTubePipeline
    pipeline = YouTubePipeline()

    if not research:
        research = pipeline.research(topic)

    script = pipeline.generate_script(topic, research, duration)
    return jsonify({"topic": topic, "script": script})


@app.route("/download/<job_id>", methods=["GET"])
def download(job_id):
    """Download the finished video."""
    job = jobs.get(job_id)
    if not job or job.get("status") != "complete":
        return jsonify({"error": "Job not complete"}), 404

    video_path = job["result"]["video_path"]
    if os.path.exists(video_path):
        return send_file(video_path, mimetype="video/mp4")
    return jsonify({"error": "Video file not found"}), 404


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5555))
    print(f"🚀 YouTube Automation API running on http://localhost:{port}")
    print(f"   POST /generate      → Start full pipeline")
    print(f"   POST /generate-sync → Run pipeline (blocks)")
    print(f"   GET  /status/<id>   → Check job status")
    print(f"   GET  /health        → Health check")
    app.run(host="0.0.0.0", port=port, debug=False)
