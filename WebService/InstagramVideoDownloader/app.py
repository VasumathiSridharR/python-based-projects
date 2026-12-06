import base64
import os
import shutil
import tempfile
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse
from flask import Flask, jsonify, request, send_from_directory
import yt_dlp

BASE_DIR = Path(__file__).resolve().parent
app = Flask(__name__, static_folder=None)

DOWNLOAD_DIR = Path(os.environ.get("DOWNLOAD_DIR", BASE_DIR / "downloads"))
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

MAX_CONCURRENT_JOBS = int(os.environ.get("MAX_CONCURRENT_JOBS", "3"))
FILE_TTL_SECONDS = int(os.environ.get("FILE_TTL_SECONDS", "900"))  # 15 minutes

YTDL_COOKIES_FILE = os.environ.get("YTDL_COOKIES_FILE", "").strip()
YTDL_COOKIES_B64 = os.environ.get("YTDL_COOKIES_B64", "").strip()
YTDL_PROXY = os.environ.get("YTDL_PROXY", "").strip()

job_semaphore = threading.Semaphore(MAX_CONCURRENT_JOBS)
jobs: dict[str, dict] = {}
jobs_lock = threading.Lock()
_cookie_lock = threading.Lock()
_temp_cookie_path: str | None = None


def is_valid_http_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    except Exception:
        return False


def get_cookiefile_path() -> str | None:
    global _temp_cookie_path
    if YTDL_COOKIES_FILE and Path(YTDL_COOKIES_FILE).is_file():
        return YTDL_COOKIES_FILE

    if YTDL_COOKIES_B64:
        with _cookie_lock:
            if _temp_cookie_path and Path(_temp_cookie_path).is_file():
                return _temp_cookie_path
            try:
                raw = base64.b64decode(YTDL_COOKIES_B64)
                fd, path = tempfile.mkstemp(prefix="igcookies_", suffix=".txt")
                with os.fdopen(fd, "wb") as f:
                    f.write(raw)
                _temp_cookie_path = path
                return _temp_cookie_path
            except Exception:
                return None
    return None


def build_base_ydl_opts() -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "source_address": "0.0.0.0",
    }
    if YTDL_PROXY:
        opts["proxy"] = YTDL_PROXY
    cookie_path = get_cookiefile_path()
    if cookie_path:
        opts["cookiefile"] = cookie_path
    return opts


def cleanup_old_jobs():
    now = time.time()
    stale_ids = []
    with jobs_lock:
        for jid, job in jobs.items():
            if now - job.get("created_at", now) > FILE_TTL_SECONDS:
                stale_ids.append(jid)
        for jid in stale_ids:
            jobs.pop(jid, None)

    for folder in DOWNLOAD_DIR.iterdir():
        if folder.is_dir():
            try:
                if now - folder.stat().st_mtime > FILE_TTL_SECONDS:
                    shutil.rmtree(folder, ignore_errors=True)
            except OSError:
                pass


def update_job(job_id: str, **kwargs):
    with jobs_lock:
        if job_id in jobs:
            jobs[job_id].update(kwargs)


@app.route("/healthz")
def healthz():
    return jsonify({"status": "ok"}), 200


@app.route("/", methods=["GET", "HEAD"])
def index():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/api/formats", methods=["POST"])
def get_formats():
    cleanup_old_jobs()
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    if not is_valid_http_url(url):
        return jsonify({"error": "Please enter a valid http or https Instagram link."}), 400

    try:
        ydl_opts = build_base_ydl_opts()
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

        heights = sorted(
            {
                f["height"]
                for f in info.get("formats", [])
                if f.get("vcodec") not in (None, "none") and f.get("height")
            },
            reverse=True,
        )
        return jsonify({
            "title": info.get("title") or info.get("description") or "Instagram Video",
            "heights": heights,
        })
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400


def run_download_job(job_id: str, url: str, mode: str, resolution: str):
    cleanup_old_jobs()
    job_folder = DOWNLOAD_DIR / job_id
    job_folder.mkdir(parents=True, exist_ok=True)

    update_job(job_id, status="downloading", progress=2, message="Waiting for worker slot...")
    with job_semaphore:
        def progress_hook(d: dict):
            status = d.get("status")
            if status == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes", 0)
                pct = round((downloaded / total) * 100, 1) if total > 0 else 0.0
                speed = d.get("_speed_str", "").strip()
                eta = d.get("_eta_str", "").strip()
                update_job(
                    job_id,
                    status="downloading",
                    progress=pct,
                    message=f"Downloading: {pct}%  |  Speed: {speed}  |  ETA: {eta}",
                )
            elif status == "finished":
                update_job(
                    job_id,
                    status="processing",
                    progress=98,
                    message="Processing video file...",
                )

        ydl_opts = build_base_ydl_opts()
        ydl_opts.update({
            "outtmpl": str(job_folder / "%(title)s.%(ext)s"),
            "progress_hooks": [progress_hook],
            "restrictfilenames": True,
        })

        if mode == "audio":
            ydl_opts.update({
                "format": "bestaudio/best",
                "postprocessors": [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": "192",
                    }
                ],
            })
        else:
            if resolution == "best":
                fmt = "bv*+ba/b"
            else:
                try:
                    cap = int(resolution)
                    fmt = f"bv*[height<={cap}]+ba/b[height<={cap}]/b"
                except ValueError:
                    fmt = "bv*+ba/b"

            ydl_opts.update({
                "format": fmt,
                "merge_output_format": "mp4",
            })

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])

            files = [f for f in job_folder.iterdir() if f.is_file()]
            if not files:
                raise RuntimeError("Download completed, but no output file was found.")

            output_file = max(files, key=lambda p: p.stat().st_mtime)
            rel_name = f"{job_id}/{output_file.name}"
            update_job(
                job_id,
                status="done",
                progress=100,
                message="Done! Click Save Video below.",
                filename=rel_name,
            )
        except Exception as exc:
            shutil.rmtree(job_folder, ignore_errors=True)
            update_job(job_id, status="error", message=str(exc))


@app.route("/api/download", methods=["POST"])
def start_download():
    cleanup_old_jobs()
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    mode = (data.get("mode") or "video").strip().lower()
    resolution = str(data.get("resolution") or "best").strip()

    if not is_valid_http_url(url):
        return jsonify({"error": "Please enter a valid http or https Instagram link."}), 400
    if mode not in {"video", "audio"}:
        return jsonify({"error": "Mode must be 'video' or 'audio'."}), 400

    job_id = uuid.uuid4().hex[:12]
    with jobs_lock:
        jobs[job_id] = {
            "status": "queued",
            "progress": 0,
            "message": "Queued...",
            "filename": None,
            "created_at": time.time(),
        }

    threading.Thread(
        target=run_download_job,
        args=(job_id, url, mode, resolution),
        daemon=True,
    ).start()

    return jsonify({"job_id": job_id})


@app.route("/api/status/<job_id>")
def job_status(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
    if not job:
        return jsonify({"error": "Job not found or expired."}), 404
    return jsonify(job)


@app.route("/files/<path:filepath>")
def serve_file(filepath: str):
    safe_path = (DOWNLOAD_DIR / filepath).resolve()
    if not str(safe_path).startswith(str(DOWNLOAD_DIR.resolve())) or not safe_path.is_file():
        return jsonify({"error": "File not found."}), 404
    return send_from_directory(safe_path.parent, safe_path.name, as_attachment=True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
