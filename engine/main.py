from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from .engine import run_pipeline

BASE = Path("data").resolve()
UPLOADS = BASE / "uploads"
JOBS = BASE / "jobs"
UPLOADS.mkdir(parents=True, exist_ok=True)
JOBS.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="GuitarHero Analyzer Engine", version="0.1.0")
_state: dict[str, dict[str, Any]] = {}
_lock = Lock()
ALLOWED = {".mp3", ".wav", ".flac", ".m4a", ".ogg"}


def set_job(job_id: str, **values):
    with _lock:
        _state.setdefault(job_id, {}).update(values)


def process_job(job_id: str, audio_path: Path):
    job_dir = JOBS / job_id
    try:
        set_job(job_id, status="running", progress="queued")
        result = run_pipeline(
            audio_path,
            job_dir,
            device="cpu",
            progress=lambda phase: set_job(job_id, progress=phase),
        )
        set_job(job_id, status="completed", progress="completed", result=result)
    except Exception as exc:
        set_job(job_id, status="failed", progress="failed", error=str(exc))


@app.get("/health")
def health():
    return {"status": "ok", "service": "guitarhero-analyzer-engine"}


@app.post("/analyze", status_code=202)
async def analyze(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(400, f"Unsupported audio format: {suffix}")

    job_id = uuid.uuid4().hex
    audio_path = UPLOADS / f"{job_id}{suffix}"

    with audio_path.open("wb") as destination:
        shutil.copyfileobj(file.file, destination)

    set_job(
        job_id,
        status="queued",
        progress="queued",
        filename=Path(file.filename or "audio").name,
    )
    background_tasks.add_task(process_job, job_id, audio_path)
    return {"job_id": job_id, "status": "queued"}


@app.get("/jobs/{job_id}")
def job_status(job_id: str):
    with _lock:
        job = _state.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found (or server restarted).")
    return {"job_id": job_id, **job}


@app.get("/charts/{job_id}")
def get_chart(job_id: str):
    with _lock:
        job = _state.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    if job.get("status") != "completed":
        raise HTTPException(409, f"Job is {job.get('status', 'unknown')}.")
    chart_path = Path(job["result"]["chart_path"])
    if not chart_path.exists():
        raise HTTPException(404, "Chart file not found.")
    return FileResponse(
        chart_path,
        media_type="application/json",
        filename=f"{job_id}_chart.json",
    )
