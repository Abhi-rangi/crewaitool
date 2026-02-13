"""
FastAPI service to wrap the document comparison crew using RAG Tool.

This API provides the same endpoints as document_api.py but uses the RAG Tool
implementation for better semantic document analysis and comparison.

Endpoints:
    POST /api/upload  -> upload a PDF/text file and return its id + metadata
    GET  /api/files   -> list uploaded files with metadata
    POST /api/compare -> run the CrewAI comparison on two uploaded files using RAG Tool
    GET  /api/compare/stream -> stream comparison progress via SSE
    GET  /api/health  -> health check endpoint

The Angular client can call these endpoints to manage uploads, trigger a comparison,
and render the markdown response.
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import uuid
from pathlib import Path
from typing import Dict, List

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from document_comparison_rag import run_comparison


UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_MODEL = "gpt-4o-mini"

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".rtf"}

load_dotenv()

app = FastAPI(title="Document Comparison API (RAG Tool)")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class CompareRequest(BaseModel):
    """Expected payload for /api/compare."""

    file_a_id: str
    file_b_id: str
    model: str | None = None


def _safe_name(filename: str) -> str:
    """Remove characters that could break filesystem operations."""
    cleaned = re.sub(r"[^A-Za-z0-9_.\- ]+", "_", filename).strip()
    return cleaned or "upload"


def _file_path(file_id: str) -> Path:
    """Resolve a file id back to the uploads directory safely."""
    path = (UPLOAD_DIR / file_id).resolve()
    if not str(path).startswith(str(UPLOAD_DIR.resolve())):
        raise HTTPException(status_code=400, detail="Invalid file id provided.")
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"File not found: {file_id}")
    if path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Unsupported file type for comparison.")
    return path


def _file_metadata(path: Path) -> Dict[str, object]:
    """Return lightweight metadata for a stored file."""
    stat = path.stat()
    original = path.name.split("__", 1)[1] if "__" in path.name else path.name
    return {
        "id": path.name,
        "original_name": original,
        "size_bytes": stat.st_size,
        "size_mb": round(stat.st_size / (1024 * 1024), 2),
        "extension": path.suffix.lower(),
        "uploaded_at": stat.st_mtime,
    }


def _list_uploaded_files() -> List[Dict[str, object]]:
    """List all uploaded files sorted by most recent."""
    files = []
    for path in UPLOAD_DIR.iterdir():
        if path.is_file() and not path.name.startswith(".") and path.suffix.lower() in ALLOWED_EXTENSIONS:
            files.append(_file_metadata(path))
    return sorted(files, key=lambda entry: entry["uploaded_at"], reverse=True)


@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)) -> Dict[str, object]:
    """Upload a PDF/text file to the server."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required.")

    extension = Path(file.filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        allowed_str = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise HTTPException(status_code=400, detail=f"Unsupported file type. Allowed: {allowed_str}")

    safe_original = _safe_name(file.filename)
    file_id = f"{uuid.uuid4().hex}__{safe_original}"
    destination = UPLOAD_DIR / file_id

    try:
        with destination.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as exc:  # pragma: no cover - defensive
        raise HTTPException(status_code=500, detail=f"Failed to save file: {exc}") from exc
    finally:
        await file.close()

    return {"file": _file_metadata(destination)}


@app.get("/api/files")
async def list_files() -> Dict[str, object]:
    """Return all uploaded files."""
    return {"files": _list_uploaded_files()}


@app.post("/api/compare")
async def compare_documents(request: CompareRequest) -> Dict[str, object]:
    """Run the document comparison crew for two uploaded files using RAG Tool."""
    if request.file_a_id == request.file_b_id:
        raise HTTPException(status_code=400, detail="Select two different files to compare.")

    path_a = _file_path(request.file_a_id)
    path_b = _file_path(request.file_b_id)
    model = request.model or DEFAULT_MODEL

    try:
        markdown_output = run_comparison(str(path_a), str(path_b), model)
        if not isinstance(markdown_output, str):
            markdown_output = (
                getattr(markdown_output, "output", None)
                or getattr(markdown_output, "result", None)
                or getattr(markdown_output, "raw", None)
                or str(markdown_output)
            )
    except Exception as exc:  # pragma: no cover - error bubble
        raise HTTPException(status_code=500, detail=f"Comparison failed: {exc}") from exc

    return {
        "markdown": markdown_output,
        "file_a": _file_metadata(path_a),
        "file_b": _file_metadata(path_b),
        "model": model,
    }


def _sse(event: str, data: Dict[str, object]) -> str:
    """Format a server-sent event message."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@app.get("/api/compare/stream")
async def compare_stream(file_a_id: str, file_b_id: str, model: str | None = None) -> StreamingResponse:
    """
    Stream comparison status and final markdown via Server-Sent Events (SSE).

    Clients receive events:
        - status: intermediate updates
        - result: final markdown + metadata
        - done: completion marker
        - error: error detail if something fails
    """
    if file_a_id == file_b_id:
        raise HTTPException(status_code=400, detail="Select two different files to compare.")

    path_a = _file_path(file_a_id)
    path_b = _file_path(file_b_id)
    chosen_model = model or DEFAULT_MODEL

    async def event_stream():
        start_time = asyncio.get_event_loop().time()
        yield _sse("status", {"message": "Initializing RAG tools for both documents...", "step": "queued"})
        
        loop = asyncio.get_running_loop()
        future = loop.run_in_executor(None, run_comparison, str(path_a), str(path_b), chosen_model)

        try:
            while True:
                try:
                    result = await asyncio.wait_for(future, timeout=1.2)
                    break
                except asyncio.TimeoutError:
                    elapsed = int((asyncio.get_event_loop().time() - start_time) * 1000)
                    yield _sse(
                        "status",
                        {
                            "message": "Analyzing documents with RAG Tool (this may take longer for large documents)...",
                            "step": "running",
                            "elapsed_ms": elapsed,
                        },
                    )

            markdown_output = (
                result
                if isinstance(result, str)
                else getattr(result, "output", None)
                or getattr(result, "result", None)
                or getattr(result, "raw", None)
                or str(result)
            )
            elapsed_total = int((asyncio.get_event_loop().time() - start_time) * 1000)
            yield _sse(
                "result",
                {
                    "markdown": markdown_output,
                    "file_a": _file_metadata(path_a),
                    "file_b": _file_metadata(path_b),
                    "model": chosen_model,
                    "elapsed_ms": elapsed_total,
                },
            )
            yield _sse("done", {"message": "Completed", "elapsed_ms": elapsed_total})
        except Exception as exc:  # pragma: no cover - runtime safety
            yield _sse("error", {"message": f"Comparison failed: {exc}"})

    headers = {
        "Cache-Control": "no-cache",
        "Content-Type": "text/event-stream",
        "Connection": "keep-alive",
    }
    return StreamingResponse(event_stream(), media_type="text/event-stream", headers=headers)


@app.get("/api/health")
async def healthcheck() -> Dict[str, str]:
    """Lightweight readiness check."""
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("document_api_rag:app", host="0.0.0.0", port=8000, reload=True)

