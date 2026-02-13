# File and Embedding Storage Information

## Storage Locations

### 1. Physical Files Storage
**Location:** `uploads/` directory (currently ~6.0M)

Files uploaded through the API are stored here with unique IDs:
- Format: `{uuid}__{original_filename}`
- Example: `0bff384f48f34f578393a8601f938488__Screenshot 2025-11-10 at 18.12.12.png`

**What's stored:**
- Original PDF files
- Original image files (PNG, JPG, etc.)
- Original text files

### 2. Embeddings/Vector Storage
**Location:** `db/` directory (currently ~22M)

This is where ChromaDB stores vector embeddings for semantic search:

- **`chroma.sqlite3`** (16M): Main ChromaDB database containing:
  - Text chunks from documents/images
  - Vector embeddings (numerical representations of text)
  - Metadata about each chunk
  - Collection information

- **UUID directories** (e.g., `8a3f9f54-8ded-40b5-b320-39aa289ee803/`):
  - HNSW index files for fast similarity search
  - Binary index files: `data_level0.bin`, `header.bin`, `length.bin`, `link_lists.bin`

## How Embeddings Work

1. **Upload**: File is saved to `uploads/` directory
2. **Text Extraction**: 
   - PDFs: Text extracted from pages + images extracted and OCR'd
   - Images: Text extracted via OCR
   - Text files: Content read directly
3. **Chunking**: Text is split into smaller chunks (for better search)
4. **Embedding**: Each chunk is converted to a vector embedding using an embedding model
5. **Storage**: Embeddings stored in ChromaDB in `db/` directory
6. **Query**: When you query, your question is also embedded and matched against stored embeddings

## The Cross-Contamination Issue

**Problem:** If all files use the same ChromaDB collection, queries can return results from other files.

**Solution:** Each file now gets its own unique collection name:
- Format: `doc_{file_id}` (sanitized)
- Example: `doc_0bff384f48f34f578393a8601f938488__Screenshot_2025_11_10_at_18_12_12_png`

## Storage Size

- **uploads/**: ~6.0M (original files)
- **db/**: ~22M (embeddings and indexes)
  - `chroma.sqlite3`: 16M (main database)
  - Index files: ~6M (for fast search)

## Cleaning Up

To clear all data:
```bash
# Remove uploaded files
rm -rf uploads/*

# Remove embeddings (WARNING: This deletes all search indexes)
rm -rf db/*
```

**Note:** After clearing `db/`, you'll need to re-upload files to rebuild embeddings.

## Production Considerations

For production, consider:
1. **Persistent storage**: Use a proper database instead of in-memory dictionaries
2. **Separate storage**: Store files in cloud storage (S3, etc.)
3. **Database**: Use a proper vector database (Pinecone, Weaviate, etc.) instead of local ChromaDB
4. **Backup**: Regularly backup both `uploads/` and `db/` directories

