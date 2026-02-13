"""
FastAPI service for OCR (Optical Character Recognition) using CrewAI's OCRTool.

This API provides endpoints to:
1. Upload images and extract text using OCRTool
2. Query the extracted text using an AI agent

Endpoints:
    POST /api/ocr/upload  -> upload an image, extract text using OCRTool, and return its id + extracted text
    GET  /api/ocr/images   -> list uploaded images with metadata
    POST /api/ocr/query    -> query the extracted text from an image using an AI agent
    GET  /api/health       -> health check endpoint
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import uuid
from pathlib import Path
from typing import Dict, List

from crewai import Agent, Crew, Process, Task
# OCRTool not available in this version, using OpenAI vision API directly
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Store extracted text in memory (in production, use a database)
EXTRACTED_TEXT_STORE: Dict[str, str] = {}

DEFAULT_MODEL = "gpt-4o-mini"

# Common image extensions
ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff", ".tif"}

load_dotenv()

app = FastAPI(title="OCR API with CrewAI")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class QueryRequest(BaseModel):
    """Expected payload for /api/ocr/query."""

    image_id: str
    query: str
    model: str | None = None


class ProcessImageUrlRequest(BaseModel):
    """Expected payload for /api/ocr/process-url."""

    image_url: str
    model: str | None = None


class QueryImageUrlRequest(BaseModel):
    """Expected payload for /api/ocr/query-url."""

    image_url: str
    query: str
    model: str | None = None


def _safe_name(filename: str) -> str:
    """Remove characters that could break filesystem operations."""
    cleaned = re.sub(r"[^A-Za-z0-9_.\- ]+", "_", filename).strip()
    return cleaned or "upload"


def _image_path(image_id: str) -> Path:
    """Resolve an image id back to the uploads directory safely."""
    path = (UPLOAD_DIR / image_id).resolve()
    if not str(path).startswith(str(UPLOAD_DIR.resolve())):
        raise HTTPException(status_code=400, detail="Invalid image id provided.")
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Image not found: {image_id}")
    if path.suffix.lower() not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Unsupported file type for OCR.")
    return path


def _image_metadata(path: Path) -> Dict[str, object]:
    """Return lightweight metadata for a stored image."""
    stat = path.stat()
    original = path.name.split("__", 1)[1] if "__" in path.name else path.name
    image_id = path.name
    extracted_text = EXTRACTED_TEXT_STORE.get(image_id, "")
    
    return {
        "id": image_id,
        "original_name": original,
        "size_bytes": stat.st_size,
        "size_mb": round(stat.st_size / (1024 * 1024), 2),
        "extension": path.suffix.lower(),
        "uploaded_at": stat.st_mtime,
        "has_extracted_text": image_id in EXTRACTED_TEXT_STORE,
        "extracted_text_length": len(extracted_text),
    }


def _list_uploaded_images() -> List[Dict[str, object]]:
    """List all uploaded images sorted by most recent."""
    images = []
    for path in UPLOAD_DIR.iterdir():
        if path.is_file() and not path.name.startswith(".") and path.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS:
            images.append(_image_metadata(path))
    return sorted(images, key=lambda entry: entry["uploaded_at"], reverse=True)


def _extract_text_with_ocr(image_path: str, model: str) -> str:
    """Extract text from an image using OpenAI's vision API."""
    os.environ.setdefault("OPENAI_MODEL_NAME", model)
    
    try:
        from openai import OpenAI
        import base64
        
        client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        
        # Determine if image_path is a local file or URL
        is_url = image_path.startswith("http://") or image_path.startswith("https://")
        
        if is_url:
            # Use URL directly
            image_url = image_path
        else:
            # Read local file and encode as base64
            if not os.path.exists(image_path):
                raise FileNotFoundError(f"Image file not found: {image_path}")
            
            with open(image_path, "rb") as image_file:
                image_data = base64.b64encode(image_file.read()).decode('utf-8')
                # Determine image format from extension
                ext = Path(image_path).suffix.lower().lstrip('.')
                if ext in ['jpg', 'jpeg']:
                    mime_type = 'image/jpeg'
                elif ext == 'png':
                    mime_type = 'image/png'
                elif ext == 'gif':
                    mime_type = 'image/gif'
                elif ext == 'webp':
                    mime_type = 'image/webp'
                else:
                    mime_type = f'image/{ext}'
                image_url = f"data:{mime_type};base64,{image_data}"
        
        # Call OpenAI vision API to extract ALL text from the image
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                "Extract ALL text visible in this image. Include everything: "
                                "main content, UI elements, labels, buttons, metadata, file names, "
                                "dates, numbers, and any other text that appears in the image. "
                                "Preserve the structure and context of the text as much as possible. "
                                "Return all extracted text in a clear, organized format. "
                                "If there is no text, return an empty string."
                            )
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": image_url
                            }
                        }
                    ]
                }
            ],
            max_tokens=4000
        )
        
        extracted_text = response.choices[0].message.content or ""
        return extracted_text.strip()
        
    except ImportError:
        raise HTTPException(
            status_code=500,
            detail="OpenAI package not available. Install with: pip install openai"
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"OCR extraction failed: {exc}"
        ) from exc


def _query_extracted_text(extracted_text: str, query: str, model: str) -> str:
    """Query the extracted text using a CrewAI agent."""
    os.environ.setdefault("OPENAI_MODEL_NAME", model)
    
    # Create an agent that can analyze the extracted text
    analyst = Agent(
        role="Text Analyst",
        goal="Answer questions based on extracted text from images",
        backstory=(
            "You are an expert at analyzing and extracting information from text. "
            "You can answer questions, summarize content, find specific details, "
            "and provide insights based on the text provided to you."
        ),
        verbose=False,
        allow_delegation=False,
    )
    
    # Create a task to answer the query
    query_task = Task(
        description=(
            f"Based on the following text extracted from an image, answer this question: {query}\n\n"
            f"Extracted text from image:\n{extracted_text}\n\n"
            "Provide a clear, accurate answer based on the extracted text. "
            "If the information is not available in the text, state that clearly."
        ),
        agent=analyst,
        expected_output="A clear and accurate answer to the query based on the extracted text.",
    )
    
    # Create and run the crew
    crew = Crew(
        agents=[analyst],
        tasks=[query_task],
        process=Process.sequential,
        verbose=False,
    )
    
    result = crew.kickoff()
    
    # Extract the result
    if isinstance(result, str):
        return result
    else:
        return (
            getattr(result, "output", None)
            or getattr(result, "result", None)
            or getattr(result, "raw", None)
            or str(result)
        )


@app.post("/api/ocr/upload")
async def upload_image(file: UploadFile = File(...), model: str | None = None) -> Dict[str, object]:
    """
    Upload an image file, extract text using OCRTool, and return its id + extracted text.
    
    The image is saved to the uploads directory and text is extracted using CrewAI's OCRTool.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required.")

    extension = Path(file.filename).suffix.lower()
    if extension not in ALLOWED_IMAGE_EXTENSIONS:
        allowed_str = ", ".join(sorted(ALLOWED_IMAGE_EXTENSIONS))
        raise HTTPException(status_code=400, detail=f"Unsupported file type. Allowed: {allowed_str}")

    safe_original = _safe_name(file.filename)
    image_id = f"{uuid.uuid4().hex}__{safe_original}"
    destination = UPLOAD_DIR / image_id

    try:
        with destination.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to save image: {exc}") from exc
    finally:
        await file.close()

    # Extract text using OCRTool
    chosen_model = model or DEFAULT_MODEL
    try:
        extracted_text = _extract_text_with_ocr(str(destination), chosen_model)
        # Store the extracted text
        EXTRACTED_TEXT_STORE[image_id] = extracted_text
    except Exception as exc:
        # Still return the image metadata even if OCR fails
        raise HTTPException(
            status_code=500,
            detail=f"Image uploaded but OCR extraction failed: {exc}"
        ) from exc

    return {
        "image": _image_metadata(destination),
        "extracted_text": extracted_text,
        "model": chosen_model,
    }


@app.post("/api/ocr/process-url")
async def process_image_url(request: ProcessImageUrlRequest) -> Dict[str, object]:
    """
    Process an image from a URL, extract text using OCRTool, and return the extracted text.
    
    This endpoint accepts an image URL (HTTP/HTTPS) and extracts text without storing the image locally.
    """
    if not request.image_url or not request.image_url.strip():
        raise HTTPException(status_code=400, detail="Image URL is required.")
    
    # Validate URL format
    if not (request.image_url.startswith("http://") or request.image_url.startswith("https://")):
        raise HTTPException(status_code=400, detail="Invalid URL format. Must start with http:// or https://")
    
    chosen_model = request.model or DEFAULT_MODEL
    
    try:
        extracted_text = _extract_text_with_ocr(request.image_url, chosen_model)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"OCR extraction failed: {exc}"
        ) from exc
    
    return {
        "image_url": request.image_url,
        "extracted_text": extracted_text,
        "model": chosen_model,
    }


@app.get("/api/ocr/images")
async def list_images() -> Dict[str, object]:
    """Return all uploaded images with their metadata."""
    return {"images": _list_uploaded_images()}


@app.post("/api/ocr/query")
async def query_image_text(request: QueryRequest) -> Dict[str, object]:
    """
    Query the extracted text from an uploaded image using an AI agent.
    
    The agent will analyze the extracted text and provide an answer to your query.
    """
    image_path = _image_path(request.image_id)
    image_id = image_path.name
    
    # Check if we have extracted text for this image
    if image_id not in EXTRACTED_TEXT_STORE:
        raise HTTPException(
            status_code=404,
            detail="No extracted text found for this image. Please upload the image again to extract text."
        )
    
    extracted_text = EXTRACTED_TEXT_STORE[image_id]
    model = request.model or DEFAULT_MODEL
    
    if not request.query or not request.query.strip():
        raise HTTPException(status_code=400, detail="Query is required and cannot be empty.")
    
    try:
        answer = _query_extracted_text(extracted_text, request.query, model)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Query processing failed: {exc}") from exc

    return {
        "answer": answer,
        "query": request.query,
        "image": _image_metadata(image_path),
        "model": model,
    }


def _sse(event: str, data: Dict[str, object]) -> str:
    """Format a server-sent event message."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@app.post("/api/ocr/query-url")
async def query_image_url(request: QueryImageUrlRequest) -> Dict[str, object]:
    """
    Extract text from an image URL and query it in one step.
    
    This endpoint processes an image URL, extracts text using OCRTool, and then
    answers your query based on the extracted text.
    """
    if not request.image_url or not request.image_url.strip():
        raise HTTPException(status_code=400, detail="Image URL is required.")
    
    if not request.query or not request.query.strip():
        raise HTTPException(status_code=400, detail="Query is required and cannot be empty.")
    
    # Validate URL format
    if not (request.image_url.startswith("http://") or request.image_url.startswith("https://")):
        raise HTTPException(status_code=400, detail="Invalid URL format. Must start with http:// or https://")
    
    model = request.model or DEFAULT_MODEL
    
    try:
        # Extract text first
        extracted_text = _extract_text_with_ocr(request.image_url, model)
        # Then query it
        answer = _query_extracted_text(extracted_text, request.query, model)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Processing failed: {exc}") from exc
    
    return {
        "answer": answer,
        "query": request.query,
        "image_url": request.image_url,
        "extracted_text": extracted_text,
        "model": model,
    }


@app.post("/api/ocr/query/stream")
async def query_image_text_stream(request: QueryRequest) -> StreamingResponse:
    """
    Stream query processing status and final answer via Server-Sent Events (SSE).
    
    Clients receive events:
        - status: intermediate updates
        - result: final answer + metadata
        - done: completion marker
        - error: error detail if something fails
    """
    image_path = _image_path(request.image_id)
    image_id = image_path.name
    
    # Check if we have extracted text for this image
    if image_id not in EXTRACTED_TEXT_STORE:
        raise HTTPException(
            status_code=404,
            detail="No extracted text found for this image. Please upload the image again to extract text."
        )
    
    extracted_text = EXTRACTED_TEXT_STORE[image_id]
    model = request.model or DEFAULT_MODEL
    
    if not request.query or not request.query.strip():
        raise HTTPException(status_code=400, detail="Query is required and cannot be empty.")
    
    async def event_stream():
        start_time = asyncio.get_event_loop().time()
        yield _sse("status", {"message": "Processing query...", "step": "queued"})
        
        loop = asyncio.get_running_loop()
        future = loop.run_in_executor(None, _query_extracted_text, extracted_text, request.query, model)
        
        try:
            while True:
                try:
                    answer = await asyncio.wait_for(future, timeout=1.2)
                    break
                except asyncio.TimeoutError:
                    elapsed = int((asyncio.get_event_loop().time() - start_time) * 1000)
                    yield _sse(
                        "status",
                        {"message": "Analyzing text and generating answer...", "step": "running", "elapsed_ms": elapsed},
                    )
            
            elapsed_total = int((asyncio.get_event_loop().time() - start_time) * 1000)
            yield _sse(
                "result",
                {
                    "answer": answer,
                    "query": request.query,
                    "image": _image_metadata(image_path),
                    "model": model,
                    "elapsed_ms": elapsed_total,
                },
            )
            yield _sse("done", {"message": "Completed", "elapsed_ms": elapsed_total})
        except Exception as exc:
            yield _sse("error", {"message": f"Query processing failed: {exc}"})
    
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

    uvicorn.run("document_api_ocr:app", host="0.0.0.0", port=8000, reload=True)

