# RAG Tool Integration Guide

## Overview

Yes, you can definitely use CrewAI's RAG Tool for document comparison! I've created an example implementation (`document_comparison_rag.py`) that demonstrates how to integrate it.

## Benefits of Using RAG Tool

### 1. **Semantic Search Capabilities**
   - Agents can query documents with natural language questions
   - Better understanding of context and relationships
   - No need to manually extract previews or truncate content

### 2. **Handles Large Documents Better**
   - Automatic chunking and embedding
   - Efficient retrieval of relevant sections
   - No character limits on document size

### 3. **Dynamic Querying**
   - Agents can ask follow-up questions
   - Can find related concepts across documents
   - More flexible than static previews

### 4. **Better Comparison Accuracy**
   - Can search for specific concepts in both documents
   - Find similar wording or clauses across documents
   - Identify unique sections more effectively

## Key Differences from Current Implementation

### Current Approach (`document_comparison.py`)
- Manually loads documents with `pdfplumber`
- Creates static previews (limited to ~20k chars)
- Passes previews directly in task descriptions
- Uses simple keyword matching for similarity

### RAG Tool Approach (`document_comparison_rag.py`)
- Uses CrewAI's built-in RAG system
- Documents are embedded and chunked automatically
- Agents query documents dynamically using semantic search
- Better handling of large documents
- More intelligent similarity detection

## How It Works

1. **Initialize RAG Tools**: Create separate `RagTool` instances for each document
2. **Load Documents**: Use `rag_tool.add(file_path)` to load PDFs (pass the path directly as the first argument)
3. **Agent Queries**: Agents can query the knowledge base with questions like:
   - "What are the main sections in this document?"
   - "What are the key financial numbers mentioned?"
   - "Find clauses related to liability"
4. **Comparison**: The comparison agent has access to both RAG tools and can query them to find similarities and differences

## Usage

```bash
# Install dependencies (if not already installed)
poetry install

# Run with RAG Tool
poetry run python document_comparison_rag.py doc_a.pdf doc_b.pdf

# Or with a specific model
poetry run python document_comparison_rag.py doc_a.pdf doc_b.pdf --model gpt-4o
```

## Configuration Options

The RAG Tool supports various configuration options:

### Custom Embedding Models
```python
from crewai_tools import RagTool
from crewai_tools.tools.rag import RagToolConfig, VectorDbConfig, ProviderSpec

config: RagToolConfig = {
    "embedding_model": {
        "provider": "openai",
        "config": {
            "model_name": "text-embedding-3-small"
        }
    }
}

rag_tool = RagTool(config=config)
```

### Vector Database Configuration
```python
vectordb: VectorDbConfig = {
    "provider": "qdrant",
    "config": {
        "collection_name": "my-collection"
    }
}

config: RagToolConfig = {
    "vectordb": vectordb
}

rag_tool = RagTool(config=config)
```

## Migration Path

To migrate from the current implementation:

1. **Keep both versions**: Use `document_comparison.py` for quick comparisons, `document_comparison_rag.py` for deeper analysis
2. **Gradual migration**: Test RAG Tool version with your documents first
3. **Update API**: Modify `document_api.py` to use the RAG version if desired

## Example Agent Queries

With RAG Tool, agents can ask questions like:

- "What is the purpose of this document?"
- "What are the key financial metrics mentioned?"
- "Find all clauses related to termination"
- "What are the obligations of each party?"
- "Compare the liability sections between both documents"

The RAG system will retrieve the most relevant chunks from the documents based on semantic similarity.

## Performance Considerations

- **Initial Setup**: First run will be slower as documents are embedded
- **Subsequent Queries**: Much faster as embeddings are cached
- **Memory**: RAG Tool uses more memory for embeddings, but handles larger documents better
- **API Costs**: May use more API calls if agents make multiple queries

## Next Steps

1. Test the RAG Tool version with your documents
2. Compare results with the current implementation
3. Consider hybrid approach: use RAG for deep analysis, current method for quick previews
4. Customize RAG configuration based on your needs

## References

- [CrewAI RAG Tool Documentation](https://docs.crewai.com/en/tools/ai-ml/ragtool)
- [Supported Data Sources](https://docs.crewai.com/en/tools/ai-ml/ragtool#supported-data-sources)

