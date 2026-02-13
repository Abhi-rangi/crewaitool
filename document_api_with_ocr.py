"""
FastAPI service for document and image upload with OCR support.

This API provides endpoints to:
1. Upload PDFs, text files, or images
2. Extract text from PDFs and images within PDFs
3. Extract text from standalone images using OCR
4. Query documents/images using RAG Tool that includes all extracted text

Endpoints:
    POST /api/upload  -> upload a PDF/text/image file, extract text and images, run OCR on images
    GET  /api/files   -> list uploaded files with metadata
    POST /api/query    -> query a document/image (searches all extracted text)
    GET  /api/health   -> health check endpoint
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Dict, List, Tuple

from crewai import Agent, Crew, Process, Task
from crewai_tools import RagTool
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

try:
    import pdfplumber
    import fitz  # PyMuPDF (installed as pymupdf package, imported as fitz)
    from PIL import Image
    PDF_SUPPORT = True
except ImportError as e:
    PDF_SUPPORT = False
    print(f"Warning: PDF support disabled. Missing dependencies: {e}")
    print("Install with: pip install pdfplumber pymupdf pillow")

try:
    from document_comparison_rag import run_comparison
    COMPARISON_AVAILABLE = True
except ImportError:
    COMPARISON_AVAILABLE = False

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Store RAG tools for each document (in production, use a database)
DOCUMENT_RAG_STORE: Dict[str, RagTool] = {}

# Store extracted content metadata
DOCUMENT_CONTENT_STORE: Dict[str, Dict[str, object]] = {}

DEFAULT_MODEL = "gpt-4o-mini"

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".rtf", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff", ".tif"}
ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff", ".tif"}

load_dotenv()

app = FastAPI(title="Document API with OCR Support")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class QueryRequest(BaseModel):
    """Expected payload for /api/query."""

    file_id: str
    query: str
    model: str | None = None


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
        raise HTTPException(status_code=400, detail="Unsupported file type.")
    return path


def _file_metadata(path: Path) -> Dict[str, object]:
    """Return lightweight metadata for a stored file."""
    stat = path.stat()
    original = path.name.split("__", 1)[1] if "__" in path.name else path.name
    file_id = path.name
    
    content_info = DOCUMENT_CONTENT_STORE.get(file_id, {})
    
    return {
        "id": file_id,
        "original_name": original,
        "size_bytes": stat.st_size,
        "size_mb": round(stat.st_size / (1024 * 1024), 2),
        "extension": path.suffix.lower(),
        "uploaded_at": stat.st_mtime,
        "has_rag_index": file_id in DOCUMENT_RAG_STORE,
        "pdf_text_length": content_info.get("pdf_text_length", 0),
        "images_found": content_info.get("images_found", 0),
        "images_processed": content_info.get("images_processed", 0),
        "image_text_length": content_info.get("image_text_length", 0),
    }


def _list_uploaded_files() -> List[Dict[str, object]]:
    """List all uploaded files sorted by most recent."""
    files = []
    for path in UPLOAD_DIR.iterdir():
        if path.is_file() and not path.name.startswith(".") and path.suffix.lower() in ALLOWED_EXTENSIONS:
            files.append(_file_metadata(path))
    return sorted(files, key=lambda entry: entry["uploaded_at"], reverse=True)


def _extract_pdf_text(pdf_path: str) -> str:
    """Extract text from a PDF file."""
    if not PDF_SUPPORT:
        return ""
    
    text_parts = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text() or ""
                if page_text.strip():
                    text_parts.append(page_text.strip())
    except Exception as exc:
        print(f"Warning: Failed to extract text from PDF: {exc}")
    
    return "\n\n".join(text_parts)


def _extract_images_from_pdf(pdf_path: str) -> List[Tuple[int, str]]:
    """
    Extract images from a PDF file.
    Returns list of tuples: (page_number, image_path)
    """
    if not PDF_SUPPORT:
        return []
    
    images = []
    temp_dir = tempfile.mkdtemp()
    
    try:
        pdf_document = fitz.open(pdf_path)
        
        for page_num in range(len(pdf_document)):
            page = pdf_document[page_num]
            image_list = page.get_images()
            
            for img_index, img in enumerate(image_list):
                try:
                    xref = img[0]
                    base_image = pdf_document.extract_image(xref)
                    image_bytes = base_image["image"]
                    image_ext = base_image["ext"]
                    
                    # Save image to temp file
                    image_path = os.path.join(temp_dir, f"page_{page_num}_img_{img_index}.{image_ext}")
                    with open(image_path, "wb") as img_file:
                        img_file.write(image_bytes)
                    
                    images.append((page_num, image_path))
                except Exception as exc:
                    print(f"Warning: Failed to extract image {img_index} from page {page_num}: {exc}")
        
        pdf_document.close()
    except Exception as exc:
        print(f"Warning: Failed to extract images from PDF: {exc}")
    
    return images


def _extract_text_from_image(image_path: str, model: str) -> str:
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
        print("Warning: OpenAI package not available. Install with: pip install openai")
        return ""
    except Exception as exc:
        print(f"Warning: OCR failed for image {image_path}: {exc}")
        return ""


def _process_pdf_with_ocr(pdf_path: str, model: str) -> Dict[str, object]:
    """
    Process a PDF: extract text and images, run OCR on images.
    Returns metadata about the processing.
    """
    print(f"Processing PDF: {pdf_path}")
    
    # Extract PDF text
    pdf_text = _extract_pdf_text(pdf_path)
    pdf_text_length = len(pdf_text)
    
    # Extract images from PDF
    images = _extract_images_from_pdf(pdf_path)
    images_found = len(images)
    
    # Process images with OCR
    image_texts = []
    images_processed = 0
    temp_dir = None
    
    if images:
        print(f"Found {images_found} images in PDF, processing with OCR...")
        temp_dir = os.path.dirname(images[0][1]) if images else None
        
        for page_num, image_path in images:
            try:
                print(f"  Processing image from page {page_num + 1}...")
                image_text = _extract_text_from_image(image_path, model)
                if image_text.strip():
                    image_texts.append(f"[Image from page {page_num + 1}]\n{image_text}")
                    images_processed += 1
            except Exception as exc:
                print(f"  Warning: Failed to process image from page {page_num + 1}: {exc}")
    
    # Combine PDF text and image text
    all_text_parts = []
    if pdf_text.strip():
        all_text_parts.append(f"[PDF Text Content]\n{pdf_text}")
    
    if image_texts:
        all_text_parts.extend(image_texts)
    
    combined_text = "\n\n".join(all_text_parts)
    image_text_length = sum(len(text) for text in image_texts)
    
    # Clean up temp directory
    if temp_dir and os.path.exists(temp_dir):
        try:
            shutil.rmtree(temp_dir)
        except Exception:
            pass
    
    return {
        "pdf_text": pdf_text,
        "pdf_text_length": pdf_text_length,
        "images_found": images_found,
        "images_processed": images_processed,
        "image_texts": image_texts,
        "image_text_length": image_text_length,
        "combined_text": combined_text,
    }


def _process_text_file(file_path: str) -> Dict[str, object]:
    """Process a text file (non-PDF)."""
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
        
        return {
            "pdf_text": text,
            "pdf_text_length": len(text),
            "images_found": 0,
            "images_processed": 0,
            "image_texts": [],
            "image_text_length": 0,
            "combined_text": text,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to read text file: {exc}") from exc


def _process_image_file(image_path: str, model: str) -> Dict[str, object]:
    """
    Process an image file: extract text using OCR.
    Returns metadata about the processing.
    """
    print(f"Processing image: {image_path}")
    
    # Extract text from image using OCR
    image_text = _extract_text_from_image(image_path, model)
    image_text_length = len(image_text)
    
    return {
        "pdf_text": "",  # No PDF text for images
        "pdf_text_length": 0,
        "images_found": 1,  # The image itself
        "images_processed": 1 if image_text.strip() else 0,
        "image_texts": [f"[Image Content]\n{image_text}"] if image_text.strip() else [],
        "image_text_length": image_text_length,
        "combined_text": f"[Image Content]\n{image_text}" if image_text.strip() else "[Image Content]\nNo text found in image.",
    }


@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...), model: str | None = None) -> Dict[str, object]:
    """
    Upload a PDF/text/image file, extract text and images, run OCR on images.
    
    For PDFs:
    - Extracts text from PDF
    - Extracts images from PDF
    - Runs OCR on each image
    - Stores everything in a RAG Tool for querying
    
    For text files:
    - Extracts text content
    - Stores in RAG Tool for querying
    
    For image files:
    - Extracts text from image using OCR
    - Stores in RAG Tool for querying
    """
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
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {exc}") from exc
    finally:
        await file.close()

    # Process the file
    chosen_model = model or DEFAULT_MODEL
    is_pdf = extension == ".pdf"
    is_image = extension in ALLOWED_IMAGE_EXTENSIONS
    
    try:
        if is_pdf:
            if not PDF_SUPPORT:
                raise HTTPException(
                    status_code=500,
                    detail="PDF processing requires pdfplumber and PyMuPDF. Install with: pip install pdfplumber pymupdf pillow"
                )
            
            # Process PDF with OCR
            content_info = _process_pdf_with_ocr(str(destination), chosen_model)
        elif is_image:
            # Process image file with OCR
            content_info = _process_image_file(str(destination), chosen_model)
        else:
            # Process text file
            content_info = _process_text_file(str(destination))
        
        # Store content metadata
        DOCUMENT_CONTENT_STORE[file_id] = content_info
        
        # Create a fresh RAG Tool instance for this file to ensure isolation
        # Each file gets its own RagTool instance with a unique collection name
        # This prevents cross-contamination between different files
        unique_collection_name = f"doc_{file_id.replace('-', '_').replace('.', '_').replace(' ', '_')[:50]}"
        
        # Configure RagTool with a unique collection name for this file
        # This ensures each file's embeddings are stored separately in ChromaDB
        try:
            from crewai_tools.tools.rag import RagToolConfig, VectorDbConfig
            
            vectordb_config: VectorDbConfig = {
                "provider": "chroma",
                "config": {
                    "collection_name": unique_collection_name,
                    "persist_directory": str(Path("db").resolve())  # Use the db directory
                }
            }
            
            rag_config: RagToolConfig = {
                "vectordb": vectordb_config
            }
            
            rag_tool = RagTool(config=rag_config)
            print(f"Created RagTool with unique collection: {unique_collection_name}")
        except (ImportError, TypeError, AttributeError) as e:
            # Fallback: Create default RagTool (may share collection, but we'll add file context)
            print(f"Warning: Could not configure unique collection, using default: {e}")
            rag_tool = RagTool()
        
        # Add the combined text to RAG Tool
        # We'll add it as a text string that can be queried
        combined_text = content_info["combined_text"]
        
        # Save combined text to a temporary file for RAG Tool with unique name
        temp_text_file = destination.parent / f"{file_id}_content.txt"
        try:
            with open(temp_text_file, "w", encoding="utf-8") as f:
                f.write(combined_text)
            rag_tool.add(str(temp_text_file))
            print(f"Added content to RAG Tool with collection: {unique_collection_name}")
        finally:
            # Clean up temp file if it exists
            if temp_text_file.exists():
                try:
                    temp_text_file.unlink()
                except Exception:
                    pass
        
        # Store RAG tool
        DOCUMENT_RAG_STORE[file_id] = rag_tool
        print(f"Successfully processed and stored file {file_id} in RAG store")
        
    except HTTPException:
        raise
    except Exception as exc:
        print(f"Error processing file {file_id}: {exc}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to process file: {exc}") from exc

    return {
        "file": _file_metadata(destination),
        "processing_info": {
            "pdf_text_length": content_info["pdf_text_length"],
            "images_found": content_info["images_found"],
            "images_processed": content_info["images_processed"],
            "image_text_length": content_info["image_text_length"],
        },
        "model": chosen_model,
        "processed": True,
        "message": "File uploaded and processed successfully. Ready for querying."
    }


@app.get("/api/files")
async def list_files() -> Dict[str, object]:
    """Return all uploaded files with processing metadata."""
    return {"files": _list_uploaded_files()}


@app.get("/api/files/{file_id}/extracted-text")
async def get_extracted_text(file_id: str) -> Dict[str, object]:
    """
    Get the raw extracted text from a file (bypasses RAG Tool chunking).
    This is useful for images where you want ALL text, not just relevant chunks.
    """
    file_path = _file_path(file_id)
    file_id_name = file_path.name
    
    # Check if we have content for this file
    if file_id_name not in DOCUMENT_CONTENT_STORE:
        raise HTTPException(
            status_code=404,
            detail="File not processed yet. Please upload the file again to process it."
        )
    
    content_info = DOCUMENT_CONTENT_STORE[file_id_name]
    extracted_text = content_info.get("combined_text", "")
    
    # For images, get the raw OCR text
    is_image = file_path.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
    if is_image and content_info.get("image_texts"):
        # Get the raw image text without the "[Image Content]" wrapper
        image_texts = content_info.get("image_texts", [])
        if image_texts:
            # Extract just the text part (remove the wrapper)
            raw_text = "\n".join([text.replace("[Image Content]\n", "").replace("[Image from page", "").strip() for text in image_texts])
            extracted_text = raw_text
    
    return {
        "file_id": file_id_name,
        "extracted_text": extracted_text,
        "text_length": len(extracted_text),
        "is_image": is_image,
        "processing_info": {
            "pdf_text_length": content_info.get("pdf_text_length", 0),
            "images_found": content_info.get("images_found", 0),
            "images_processed": content_info.get("images_processed", 0),
            "image_text_length": content_info.get("image_text_length", 0),
        }
    }


@app.get("/api/files/{file_id}/status")
async def get_file_status(file_id: str) -> Dict[str, object]:
    """Check if a file has been processed and is ready for querying."""
    try:
        file_path = _file_path(file_id)
        file_id_name = file_path.name
        
        is_processed = file_id_name in DOCUMENT_RAG_STORE
        content_info = DOCUMENT_CONTENT_STORE.get(file_id_name, {})
        
        return {
            "file_id": file_id_name,
            "exists": True,
            "is_processed": is_processed,
            "has_rag_index": is_processed,
            "content_info": {
                "pdf_text_length": content_info.get("pdf_text_length", 0),
                "images_found": content_info.get("images_found", 0),
                "images_processed": content_info.get("images_processed", 0),
                "image_text_length": content_info.get("image_text_length", 0),
            },
            "message": "File is ready for querying" if is_processed else "File exists but not processed. It will be processed automatically on first query."
        }
    except HTTPException as e:
        return {
            "file_id": file_id,
            "exists": False,
            "is_processed": False,
            "error": str(e.detail)
        }


@app.post("/api/query")
async def query_document(request: QueryRequest) -> Dict[str, object]:
    """
    Query a document using RAG Tool.
    
    The query will search through both:
    - PDF text content
    - Text extracted from images within the PDF (via OCR)
    """
    file_path = _file_path(request.file_id)
    file_id = file_path.name
    
    # Check if we have a RAG tool for this document
    if file_id not in DOCUMENT_RAG_STORE:
        # Try to reprocess the file automatically
        print(f"File {file_id} not in RAG store, attempting to reprocess...")
        try:
            chosen_model = request.model or DEFAULT_MODEL
            extension = file_path.suffix.lower()
            is_pdf = extension == ".pdf"
            is_image = extension in ALLOWED_IMAGE_EXTENSIONS
            
            if is_pdf:
                if not PDF_SUPPORT:
                    raise HTTPException(
                        status_code=500,
                        detail="PDF processing requires pdfplumber and PyMuPDF. Install with: pip install pdfplumber pymupdf pillow"
                    )
                content_info = _process_pdf_with_ocr(str(file_path), chosen_model)
            elif is_image:
                content_info = _process_image_file(str(file_path), chosen_model)
            else:
                content_info = _process_text_file(str(file_path))
            
            # Store content metadata
            DOCUMENT_CONTENT_STORE[file_id] = content_info
            
            # Create a fresh RAG Tool instance for this file to ensure isolation
            unique_collection_name = f"doc_{file_id.replace('-', '_').replace('.', '_').replace(' ', '_')[:50]}"
            
            try:
                from crewai_tools.tools.rag import RagToolConfig, VectorDbConfig
                
                vectordb_config: VectorDbConfig = {
                    "provider": "chroma",
                    "config": {
                        "collection_name": unique_collection_name,
                        "persist_directory": str(Path("db").resolve())
                    }
                }
                
                rag_config: RagToolConfig = {
                    "vectordb": vectordb_config
                }
                
                rag_tool = RagTool(config=rag_config)
                print(f"Created RagTool with unique collection (reprocess): {unique_collection_name}")
            except (ImportError, TypeError, AttributeError) as e:
                print(f"Warning: Could not configure unique collection (reprocess), using default: {e}")
                rag_tool = RagTool()
            combined_text = content_info["combined_text"]
            
            # Save combined text to a temporary file for RAG Tool with unique name
            temp_text_file = file_path.parent / f"{file_id}_content.txt"
            try:
                with open(temp_text_file, "w", encoding="utf-8") as f:
                    f.write(combined_text)
                rag_tool.add(str(temp_text_file))
                print(f"Added content to RAG Tool with collection: {unique_collection_name}")
            finally:
                if temp_text_file.exists():
                    try:
                        temp_text_file.unlink()
                    except Exception:
                        pass
            
            # Store RAG tool
            DOCUMENT_RAG_STORE[file_id] = rag_tool
            print(f"Successfully reprocessed file {file_id}")
        except Exception as reprocess_exc:
            raise HTTPException(
                status_code=404,
                detail=f"Document not processed yet and reprocessing failed: {reprocess_exc}. Please upload the document again."
            ) from reprocess_exc
    
    if not request.query or not request.query.strip():
        raise HTTPException(status_code=400, detail="Query is required and cannot be empty.")
    
    model = request.model or DEFAULT_MODEL
    os.environ.setdefault("OPENAI_MODEL_NAME", model)
    
    rag_tool = DOCUMENT_RAG_STORE[file_id]
    content_info = DOCUMENT_CONTENT_STORE.get(file_id, {})
    
    # Determine if this is an image file
    is_image_file = file_path.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
    
    # Create an agent that can query the RAG Tool
    if is_image_file:
        analyst = Agent(
            role="Image Content Analyst",
            goal="Answer questions based on text extracted from images using OCR",
            backstory=(
                "You are an expert at analyzing content extracted from images using OCR. "
                "You can answer questions about what text is visible in images, describe image content, "
                "and provide insights based on the OCR-extracted text. "
                "Use the RAG tool to search through the extracted text from the image."
            ),
            tools=[rag_tool],
            verbose=False,
            allow_delegation=False,
        )
    else:
        analyst = Agent(
            role="Document Analyst",
            goal="Answer questions based on document content including text and images",
            backstory=(
                "You are an expert at analyzing documents. You can answer questions, "
                "summarize content, find specific details, and provide insights based on "
                "both the text content and information extracted from images within the document. "
                "Use the RAG tool to search through all available content."
            ),
            tools=[rag_tool],
            verbose=False,
            allow_delegation=False,
        )
    
    # Determine if this is an image file
    is_image_file = file_path.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
    
    # Get the file's extracted content for context
    file_content_preview = content_info.get("combined_text", "")[:500]  # First 500 chars for context
    
    # For images with "extract all text" queries, return raw text directly to avoid chunking issues
    is_extract_all_query = (
        is_image_file and 
        request.query.lower().strip() in [
            "extract all text from this image",
            "extract all text",
            "get all text",
            "show all text",
            "extract all text from the image",
            "extart all text from the image",  # Common typo
        ]
    )
    
    if is_extract_all_query:
        # Return raw extracted text directly, bypassing RAG Tool chunking
        raw_text = content_info.get("combined_text", "")
        # Clean up the wrapper text for images
        if "[Image Content]" in raw_text:
            raw_text = raw_text.replace("[Image Content]\n", "").strip()
        
        return {
            "answer": raw_text if raw_text else "No text was extracted from this image.",
            "query": request.query,
            "file": _file_metadata(file_path),
            "model": model,
            "content_sources": {
                "pdf_text_available": content_info.get("pdf_text_length", 0) > 0,
                "images_processed": content_info.get("images_processed", 0),
                "image_text_available": content_info.get("image_text_length", 0) > 0,
            },
            "is_direct_extraction": True,
        }
    
    # Create a task to answer the query with appropriate context
    if is_image_file:
        task_description = (
            f"Answer this question about THIS SPECIFIC IMAGE (file: {file_id}): {request.query}\n\n"
            f"IMPORTANT: Only use information from THIS image. Do not use information from other images or documents.\n\n"
            "The image content has been extracted using OCR (Optical Character Recognition). "
            "ALL text from the image has been extracted, including main content, UI elements, metadata, labels, and any other visible text.\n"
            "Use the RAG tool to search through ALL the extracted text from THIS image to answer the query.\n"
            "\n"
            "If the query asks to extract text or get all information from the image, provide ALL extracted text including:\n"
            "- Main content and documents\n"
            "- UI elements, buttons, labels\n"
            "- File names, dates, metadata\n"
            "- Any other text visible in the image\n"
            "\n"
            "If the query is about what the image shows or contains, describe everything based on the extracted text. "
            "If the information is not available in the extracted text, state that clearly.\n\n"
            f"File identifier: {file_id}\n"
            f"Content preview: {file_content_preview}..."
        )
    else:
        task_description = (
            f"Answer this question about THIS SPECIFIC DOCUMENT (file: {file_id}): {request.query}\n\n"
            f"IMPORTANT: Only use information from THIS document. Do not use information from other documents or images.\n\n"
            "The document contains both text content and information extracted from images. "
            "Use the RAG tool to search through ONLY the content from THIS document to provide a comprehensive answer. "
            "If the information is not available in this document, state that clearly.\n\n"
            f"File identifier: {file_id}\n"
            f"Content preview: {file_content_preview}..."
        )
    
    query_task = Task(
        description=task_description,
        agent=analyst,
        expected_output="A clear and accurate answer to the query based on all available content.",
    )
    
    # Create and run the crew
    crew = Crew(
        agents=[analyst],
        tasks=[query_task],
        process=Process.sequential,
        verbose=False,
    )
    
    try:
        result = crew.kickoff()
        
        # Extract the result
        if isinstance(result, str):
            answer = result
        else:
            answer = (
                getattr(result, "output", None)
                or getattr(result, "result", None)
                or getattr(result, "raw", None)
                or str(result)
            )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Query processing failed: {exc}") from exc

    return {
        "answer": answer,
        "query": request.query,
        "file": _file_metadata(file_path),
        "model": model,
        "content_sources": {
            "pdf_text_available": content_info.get("pdf_text_length", 0) > 0,
            "images_processed": content_info.get("images_processed", 0),
            "image_text_available": content_info.get("image_text_length", 0) > 0,
        },
    }


def _sse(event: str, data: Dict[str, object]) -> str:
    """Format a server-sent event message."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@app.post("/api/query/stream")
async def query_document_stream(request: QueryRequest) -> StreamingResponse:
    """
    Stream query processing status and final answer via Server-Sent Events (SSE).
    """
    file_path = _file_path(request.file_id)
    file_id = file_path.name
    
    if file_id not in DOCUMENT_RAG_STORE:
        # Try to reprocess the file automatically
        print(f"File {file_id} not in RAG store (streaming), attempting to reprocess...")
        try:
            chosen_model = request.model or DEFAULT_MODEL
            extension = file_path.suffix.lower()
            is_pdf = extension == ".pdf"
            is_image = extension in ALLOWED_IMAGE_EXTENSIONS
            
            if is_pdf:
                if not PDF_SUPPORT:
                    raise HTTPException(
                        status_code=500,
                        detail="PDF processing requires pdfplumber and PyMuPDF. Install with: pip install pdfplumber pymupdf pillow"
                    )
                content_info = _process_pdf_with_ocr(str(file_path), chosen_model)
            elif is_image:
                content_info = _process_image_file(str(file_path), chosen_model)
            else:
                content_info = _process_text_file(str(file_path))
            
            # Store content metadata
            DOCUMENT_CONTENT_STORE[file_id] = content_info
            
            # Create a fresh RAG Tool instance for this file to ensure isolation
            unique_collection_name = f"doc_{file_id.replace('-', '_').replace('.', '_').replace(' ', '_')[:50]}"
            
            try:
                from crewai_tools.tools.rag import RagToolConfig, VectorDbConfig
                
                vectordb_config: VectorDbConfig = {
                    "provider": "chroma",
                    "config": {
                        "collection_name": unique_collection_name,
                        "persist_directory": str(Path("db").resolve())
                    }
                }
                
                rag_config: RagToolConfig = {
                    "vectordb": vectordb_config
                }
                
                rag_tool = RagTool(config=rag_config)
                print(f"Created RagTool with unique collection (reprocess): {unique_collection_name}")
            except (ImportError, TypeError, AttributeError) as e:
                print(f"Warning: Could not configure unique collection (reprocess), using default: {e}")
                rag_tool = RagTool()
            combined_text = content_info["combined_text"]
            
            # Save combined text to a temporary file for RAG Tool with unique name
            temp_text_file = file_path.parent / f"{file_id}_content.txt"
            try:
                with open(temp_text_file, "w", encoding="utf-8") as f:
                    f.write(combined_text)
                rag_tool.add(str(temp_text_file))
                print(f"Added content to RAG Tool with collection: {unique_collection_name}")
            finally:
                if temp_text_file.exists():
                    try:
                        temp_text_file.unlink()
                    except Exception:
                        pass
            
            # Store RAG tool
            DOCUMENT_RAG_STORE[file_id] = rag_tool
            print(f"Successfully reprocessed file {file_id} (streaming)")
        except Exception as reprocess_exc:
            raise HTTPException(
                status_code=404,
                detail=f"Document not processed yet and reprocessing failed: {reprocess_exc}. Please upload the document again."
            ) from reprocess_exc
    
    if not request.query or not request.query.strip():
        raise HTTPException(status_code=400, detail="Query is required and cannot be empty.")
    
    model = request.model or DEFAULT_MODEL
    os.environ.setdefault("OPENAI_MODEL_NAME", model)
    
    rag_tool = DOCUMENT_RAG_STORE[file_id]
    content_info = DOCUMENT_CONTENT_STORE.get(file_id, {})
    
    # Determine if this is an image file
    is_image_file = file_path.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
    
    # Create agent and task (same as non-streaming version)
    if is_image_file:
        analyst = Agent(
            role="Image Content Analyst",
            goal="Answer questions based on text extracted from images using OCR",
            backstory=(
                "You are an expert at analyzing content extracted from images using OCR. "
                "You can answer questions about what text is visible in images, describe image content, "
                "and provide insights based on the OCR-extracted text. "
                "Use the RAG tool to search through the extracted text from the image."
            ),
            tools=[rag_tool],
            verbose=False,
            allow_delegation=False,
        )
    else:
        analyst = Agent(
            role="Document Analyst",
            goal="Answer questions based on document content including text and images",
            backstory=(
                "You are an expert at analyzing documents. You can answer questions, "
                "summarize content, find specific details, and provide insights based on "
                "both the text content and information extracted from images within the document. "
                "Use the RAG tool to search through all available content."
            ),
            tools=[rag_tool],
            verbose=False,
            allow_delegation=False,
        )
    
    # Get the file's extracted content for context
    file_content_preview = content_info.get("combined_text", "")[:500]  # First 500 chars for context
    
    # Create a task to answer the query with appropriate context
    if is_image_file:
        task_description = (
            f"Answer this question about THIS SPECIFIC IMAGE (file: {file_id}): {request.query}\n\n"
            f"IMPORTANT: Only use information from THIS image. Do not use information from other images or documents.\n\n"
            "The image content has been extracted using OCR (Optical Character Recognition). "
            "ALL text from the image has been extracted, including main content, UI elements, metadata, labels, and any other visible text.\n"
            "Use the RAG tool to search through ALL the extracted text from THIS image to answer the query.\n"
            "\n"
            "If the query asks to extract text or get all information from the image, provide ALL extracted text including:\n"
            "- Main content and documents\n"
            "- UI elements, buttons, labels\n"
            "- File names, dates, metadata\n"
            "- Any other text visible in the image\n"
            "\n"
            "If the query is about what the image shows or contains, describe everything based on the extracted text.\n\n"
            f"File identifier: {file_id}\n"
            f"Content preview: {file_content_preview}..."
        )
    else:
        task_description = (
            f"Answer this question about THIS SPECIFIC DOCUMENT (file: {file_id}): {request.query}\n\n"
            f"IMPORTANT: Only use information from THIS document. Do not use information from other documents or images.\n\n"
            "The document contains both text content and information extracted from images. "
            "Use the RAG tool to search through ONLY the content from THIS document to provide a comprehensive answer.\n\n"
            f"File identifier: {file_id}\n"
            f"Content preview: {file_content_preview}..."
        )
    
    query_task = Task(
        description=task_description,
        agent=analyst,
        expected_output="A clear and accurate answer to the query based on all available content.",
    )
    
    crew = Crew(
        agents=[analyst],
        tasks=[query_task],
        process=Process.sequential,
        verbose=False,
    )
    
    async def event_stream():
        start_time = asyncio.get_event_loop().time()
        yield _sse("status", {"message": "Processing query...", "step": "queued"})
        
        loop = asyncio.get_running_loop()
        future = loop.run_in_executor(None, crew.kickoff)
        
        try:
            while True:
                try:
                    result = await asyncio.wait_for(future, timeout=1.2)
                    break
                except asyncio.TimeoutError:
                    elapsed = int((asyncio.get_event_loop().time() - start_time) * 1000)
                    yield _sse(
                        "status",
                        {"message": "Searching document content...", "step": "running", "elapsed_ms": elapsed},
                    )
            
            if isinstance(result, str):
                answer = result
            else:
                answer = (
                    getattr(result, "output", None)
                    or getattr(result, "result", None)
                    or getattr(result, "raw", None)
                    or str(result)
                )
            
            elapsed_total = int((asyncio.get_event_loop().time() - start_time) * 1000)
            yield _sse(
                "result",
                {
                    "answer": answer,
                    "query": request.query,
                    "file": _file_metadata(file_path),
                    "model": model,
                    "content_sources": {
                        "pdf_text_available": content_info.get("pdf_text_length", 0) > 0,
                        "images_processed": content_info.get("images_processed", 0),
                        "image_text_available": content_info.get("image_text_length", 0) > 0,
                    },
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


@app.post("/api/compare")
async def compare_documents(request: CompareRequest) -> Dict[str, object]:
    """Run the document comparison crew for two uploaded files using RAG Tool."""
    if not COMPARISON_AVAILABLE:
        raise HTTPException(
            status_code=501,
            detail="Document comparison not available. Ensure document_comparison_rag.py is available."
        )
    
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
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Comparison failed: {exc}") from exc

    return {
        "markdown": markdown_output,
        "file_a": _file_metadata(path_a),
        "file_b": _file_metadata(path_b),
        "model": model,
    }


@app.get("/api/health")
async def healthcheck() -> Dict[str, str]:
    """Lightweight readiness check."""
    pdf_support_status = "enabled" if PDF_SUPPORT else "disabled (install pdfplumber pymupdf pillow)"
    comparison_status = "enabled" if COMPARISON_AVAILABLE else "disabled"
    return {
        "status": "ok",
        "pdf_support": pdf_support_status,
        "comparison_available": comparison_status,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("document_api_with_ocr:app", host="0.0.0.0", port=8000, reload=True)

