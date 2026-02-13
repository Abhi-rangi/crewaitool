# Using RAG Tool API Backend

## Overview

The `document_api_rag.py` provides a FastAPI backend that uses CrewAI's RAG Tool for document comparison. It's a drop-in replacement for `document_api.py` with enhanced semantic search capabilities.

## Features

- **Same API endpoints** as the original `document_api.py`
- **RAG Tool integration** for better document analysis
- **Semantic search** capabilities for more accurate comparisons
- **SSE streaming** support for real-time progress updates
- **Full compatibility** with the existing Angular UI

## API Endpoints

All endpoints match the original API:

- `POST /api/upload` - Upload a document
- `GET /api/files` - List all uploaded files
- `POST /api/compare` - Compare two documents (uses RAG Tool)
- `GET /api/compare/stream` - Stream comparison progress via SSE
- `GET /api/health` - Health check

## Running the Backend

### Option 1: Direct Python execution
```bash
poetry run python document_api_rag.py
```

### Option 2: Using uvicorn directly
```bash
poetry run uvicorn document_api_rag:app --host 0.0.0.0 --port 8000 --reload
```

### Option 3: Replace the original API
If you want to use the RAG Tool version as your default backend, you can:
1. Rename `document_api.py` to `document_api_original.py` (backup)
2. Rename `document_api_rag.py` to `document_api.py`

## Differences from Original API

### Performance
- **Initial load**: Slightly slower on first run as documents are embedded
- **Subsequent queries**: Faster semantic search once embeddings are cached
- **Large documents**: Better handling through automatic chunking

### Capabilities
- **Semantic search**: Agents can query documents with natural language
- **Better accuracy**: More intelligent similarity detection
- **Dynamic querying**: Agents can ask follow-up questions

### Response Format
The response format is identical to the original API, so the Angular UI works without any changes.

## Configuration

The API uses the same environment variables as the original:
- `OPENAI_MODEL_NAME` - Default model (defaults to "gpt-4o-mini")
- Other CrewAI environment variables as needed

## Testing

1. Start the backend:
   ```bash
   poetry run python document_api_rag.py
   ```

2. The Angular UI should connect automatically via the proxy configuration

3. Upload two documents and compare them - the RAG Tool will be used automatically

## Troubleshooting

### If embeddings take too long
- This is normal for large documents on first run
- Subsequent comparisons will be faster as embeddings are cached

### If you see import errors
- Make sure `crewai-tools` is installed: `poetry install`
- Verify Python version is 3.10-3.12: `poetry env use python3.12`

### If the UI doesn't connect
- Check that the backend is running on port 8000
- Verify the proxy configuration in `document-compare-ui/proxy.conf.json`
- Check CORS settings if accessing from a different origin

## Switching Between APIs

You can run both APIs on different ports for comparison:

```bash
# Original API on port 8000
poetry run uvicorn document_api:app --port 8000

# RAG Tool API on port 8001
poetry run uvicorn document_api_rag:app --port 8001
```

Then update the Angular proxy config to point to the desired port.

