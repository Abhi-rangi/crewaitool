# Crew AI Tool Demo

A comprehensive demonstration of Crew AI with custom tools including mathematical calculations and MongoDB-powered report consolidation.

## Features

### 🧮 Mathematical Calculator Agent

- Performs addition operations on numbers and lists
- Handles both integers and floating-point numbers
- Provides detailed explanations for each calculation

### 📑 Document Comparison Crew

- Compares two documents (PDF or text) up to ~10MB each
- Uses two analyst agents plus a comparison lead with gpt-4o-mini
- Extracts previews safely to avoid overloading context windows
- Surfaces similarities, differences, risks, and follow-up questions

### 📊 Report Consolidation Agent

- Consolidates multiple text strings into comprehensive reports
- Uses MongoDB as a knowledge base for historical insights
- Provides intelligent analysis with contextual information
- Stores reports for future reference and pattern recognition

## Installation

1. **Clone the repository:**

   ```bash
   git clone <repository-url>
   cd creaitool
   ```

2. **Install dependencies using Poetry:**

   ```bash
   poetry install
   ```

3. **Set up environment variables:**

   ```bash
   cp env_example.txt .env
   ```

   Edit the `.env` file with your actual configuration:

   ```env
   # OpenAI API Configuration (required)
   OPENAI_API_KEY=your_openai_api_key_here

   # MongoDB Configuration (for report consolidation)
   MONGODB_URI=mongodb://localhost:27017/
   MONGODB_DB_NAME=creaitool_reports
   MONGODB_COLLECTION_NAME=consolidated_reports
   ```

4. **Set up MongoDB:**

   **Option A: Local MongoDB**

   - Install MongoDB locally
   - Start MongoDB service: `mongod`
   - Use default connection: `mongodb://localhost:27017/`

   **Option B: MongoDB Atlas (Cloud)**

   - Create a free MongoDB Atlas account
   - Get your connection string from the Atlas dashboard
   - Update `MONGODB_URI` in your `.env` file:
     ```env
     MONGODB_URI=mongodb+srv://username:password@cluster.mongodb.net/
     ```

## Usage

### Run Full Demo (Math + Report Consolidation)

```bash
poetry run python main.py
```

### Compare Two Documents (PDF/Text)

```bash
poetry run python document_comparison.py /path/to/doc_a.pdf /path/to/doc_b.pdf
```

This spins up a three-agent crew (two analysts + a comparison lead) using `gpt-4o-mini` by default. It reads document previews safely (works well for 200KB–10MB PDFs) and returns similarities, differences, risks, and follow-ups. Override the model if needed:

```bash
poetry run python document_comparison.py doc_a.pdf doc_b.pdf --model gpt-4o
```

### Run Report Consolidation Only

```bash
poetry run python main.py --report-only
```

### Test MongoDB Report Tool

```bash
poetry run python test_mongodb_report_tool.py
```

### Test Addition Tool

```bash
poetry run python test_addition_tool.py
```

### Run SQL Agent (standalone)

```bash
# Info about DB connection
poetry run python sql_agent_demo.py info

# List tables
poetry run python sql_agent_demo.py list

# Describe table
poetry run python sql_agent_demo.py describe users

# Sample rows
poetry run python sql_agent_demo.py sample users 10

# Run custom query
poetry run python sql_agent_demo.py query "SELECT COUNT(*) FROM users"
```

## Angular Document Comparison UI

Run a small FastAPI wrapper plus an Angular client to compare uploaded documents:

1. Install Python deps (adds FastAPI + uvicorn):
   ```bash
   poetry install  # run `poetry lock` first if you want to refresh the lockfile
   ```
2. Start the API (serves uploads + comparison):
   ```bash
   poetry run uvicorn document_api:app --reload --port 8000
   ```
3. In a new shell, install and launch the Angular app:
   ```bash
   cd document-compare-ui
   npm install
   npm start
   ```
4. Open http://localhost:4200/ and:
   - Upload PDF or text files (saved under `uploads/`)
   - Pick any two uploaded files
   - Click **Compare now** to generate a markdown report
   - Download the output as `.md` or `.pdf`

API endpoints exposed:

- `POST /api/upload` — upload a PDF/text file
- `GET /api/files` — list uploaded files
- `POST /api/compare` — run the CrewAI comparison on two uploaded files (by id)
- `GET /api/health` — readiness probe

## Document API with OCR Support (PDF Image Extraction)

The Document API with OCR support extracts text from PDFs AND images within PDFs, allowing you to query both sources of information.

### Starting the Document API with OCR Server

```bash
poetry run python document_api_with_ocr.py
```

The server will start on `http://localhost:8000`

**Note:** This requires additional dependencies. Install them with:
```bash
poetry add pdfplumber pymupdf pillow
```

### Document API with OCR Endpoints

1. **Upload PDF and Process (Extract Text + Images + OCR)**
   - `POST /api/upload` — Upload a PDF/text file
   - For PDFs: Extracts text, extracts images, runs OCRTool on images
   - For text files: Extracts text content
   - Stores everything in RAG Tool for querying
   - Returns: File metadata and processing info
   - Example:
     ```bash
     curl -X POST "http://localhost:8000/api/upload" \
          -F "file=@document.pdf" \
          -F "model=gpt-4o-mini"
     ```

2. **List Uploaded Documents**
   - `GET /api/files` — List all uploaded documents with processing metadata
   - Shows: PDF text length, images found, images processed, image text length
   - Example:
     ```bash
     curl "http://localhost:8000/api/files"
     ```

3. **Query Document (Searches PDF Text + Image Text)**
   - `POST /api/query` — Query a document using RAG Tool
   - Searches through both PDF text content AND text extracted from images
   - Request body:
     ```json
     {
       "file_id": "abc123__document.pdf",
       "query": "What information is in the charts?",
       "model": "gpt-4o-mini"
     }
     ```
   - Example:
     ```bash
     curl -X POST "http://localhost:8000/api/query" \
          -H "Content-Type: application/json" \
          -d '{"file_id": "abc123__document.pdf", "query": "What information is in the charts?"}'
     ```

4. **Stream Query Results**
   - `POST /api/query/stream` — Stream query processing via Server-Sent Events (SSE)
   - Same request body as `/api/query`
   - Returns: SSE events with status updates and final answer

### Using the Document Query Example Script

A Python example script is provided to demonstrate usage:

```bash
# Upload and query a PDF
poetry run python document_query_example.py /path/to/document.pdf
```

### How It Works

1. **Upload**: When you upload a PDF:
   - Extracts text from PDF pages using `pdfplumber`
   - Extracts images from PDF pages using `PyMuPDF`
   - Runs `OCRTool` on each extracted image
   - Combines PDF text + image-extracted text
   - Stores everything in a `RagTool` for semantic search backed by ChromaDB (persisted under the `db/` directory, e.g. `db/chroma.sqlite3`, which is git-ignored)

2. **Query**: When you query a document:
   - Uses RAG Tool to search through all content
   - Finds relevant information from both PDF text and image text
   - Provides comprehensive answers based on all available content

### Example Use Cases

- **Financial Reports**: Extract data from charts and tables in PDF reports
- **Research Papers**: Get information from figures, diagrams, and text
- **Invoices/Receipts**: Extract text from scanned documents with images
- **Technical Documentation**: Query both text and diagrams/screenshots

## OCR API (Image Text Extraction)

The OCR API uses CrewAI's OCRTool to extract text from standalone images and answer queries based on the extracted content.

The OCR API uses CrewAI's OCRTool to extract text from images and answer queries based on the extracted content.

### Starting the OCR API Server

```bash
poetry run python document_api_ocr.py
```

The server will start on `http://localhost:8000`

### OCR API Endpoints

1. **Upload Image and Extract Text**
   - `POST /api/ocr/upload` — Upload an image file (PNG, JPG, JPEG, GIF, BMP, WEBP, TIFF)
   - Returns: Image metadata and extracted text
   - Example:
     ```bash
     curl -X POST "http://localhost:8000/api/ocr/upload" \
          -F "file=@receipt.png" \
          -F "model=gpt-4o-mini"
     ```

2. **List Uploaded Images**
   - `GET /api/ocr/images` — List all uploaded images with metadata
   - Example:
     ```bash
     curl "http://localhost:8000/api/ocr/images"
     ```

3. **Query Extracted Text**
   - `POST /api/ocr/query` — Query the extracted text from an uploaded image
   - Request body:
     ```json
     {
       "image_id": "abc123__receipt.png",
       "query": "What is the total amount?",
       "model": "gpt-4o-mini"
     }
     ```
   - Example:
     ```bash
     curl -X POST "http://localhost:8000/api/ocr/query" \
          -H "Content-Type: application/json" \
          -d '{"image_id": "abc123__receipt.png", "query": "What is the total amount?"}'
     ```

4. **Process Image from URL**
   - `POST /api/ocr/process-url` — Extract text from an image URL (without uploading)
   - Request body:
     ```json
     {
       "image_url": "https://example.com/receipt.png",
       "model": "gpt-4o-mini"
     }
     ```
   - Example:
     ```bash
     curl -X POST "http://localhost:8000/api/ocr/process-url" \
          -H "Content-Type: application/json" \
          -d '{"image_url": "https://example.com/receipt.png"}'
     ```

5. **Query Image URL Directly**
   - `POST /api/ocr/query-url` — Extract text from URL and query it in one step
   - Request body:
     ```json
     {
       "image_url": "https://example.com/receipt.png",
       "query": "What is the total amount?",
       "model": "gpt-4o-mini"
     }
     ```
   - Example:
     ```bash
     curl -X POST "http://localhost:8000/api/ocr/query-url" \
          -H "Content-Type: application/json" \
          -d '{"image_url": "https://example.com/receipt.png", "query": "What is the total amount?"}'
     ```

6. **Stream Query Results**
   - `POST /api/ocr/query/stream` — Stream query processing via Server-Sent Events (SSE)
   - Same request body as `/api/ocr/query`
   - Returns: SSE events with status updates and final answer

### Using the OCR API Example Script

A Python example script is provided to demonstrate usage:

```bash
# Upload and query a local image
poetry run python ocr_api_example.py /path/to/image.png
```

### Supported Image Formats

- PNG (`.png`)
- JPEG (`.jpg`, `.jpeg`)
- GIF (`.gif`)
- BMP (`.bmp`)
- WEBP (`.webp`)
- TIFF (`.tiff`, `.tif`)

### Notes

- The OCRTool requires a vision-capable LLM (e.g., `gpt-4o`, `gpt-4o-mini`)
- Extracted text is stored in memory (for production, consider using a database)
- Large images may take longer to process
- Image URLs must be publicly accessible (HTTP/HTTPS)

## Using the local SQL MCP server

This project includes CrewAI tools to talk to your local MCP SQL server over stdio.

1. Ensure your server script exists:

`/Users/abhishek/Documents/antrhopic/sql-mcp-server/server.py`

It should expose tools named `execute_query`, `list_tables`, `describe_table`, `get_table_sample`, and `get_database_info` (as in the provided example).

2. Set DB environment variables as needed (defaults are MySQL on host.docker.internal):

```bash
export DB_TYPE=mysql            # sqlite | postgresql | mysql
export DB_PATH=/path/to.db      # for sqlite
export DB_HOST=host.docker.internal
export DB_PORT=3306
export DB_NAME=mcp_server
export DB_USER=root
export DB_PASSWORD=yourpassword
```

3. Use the CrewAI SQL tools in code:

```python
from tools.sql_mcp_tool import (
  mcp_sql_execute,
  mcp_sql_list_tables,
  mcp_sql_describe_table,
  mcp_sql_get_table_sample,
  mcp_sql_get_database_info,
)

# Add any of these to your Agent's tools list
```

These tools launch the server via stdio on demand and pass DB\_\* env vars to it for each call.

## MongoDB Report Consolidation Features

### 🔧 Available Tools

1. **Consolidate Strings into Report**

   - Takes a list of strings as input
   - Generates comprehensive reports with summaries
   - Searches knowledge base for similar reports
   - Stores new reports for future reference

2. **Search Knowledge Base**
   - Search existing reports by keywords
   - Retrieve historical insights and patterns
   - Support for flexible keyword matching

### 📊 Report Structure

Generated reports include:

- **Summary**: Consolidated analysis of input strings
- **Source Inputs**: Original strings with previews
- **Knowledge Base Insights**: Related historical reports
- **Key Themes**: Extracted keywords and topics
- **Metadata**: Creation date, report ID, and metrics

### 🗄️ Data Storage

Reports are stored in MongoDB with the following structure:

```json
{
  "_id": "unique_report_id",
  "title": "Report Title",
  "source_strings": ["input1", "input2", "..."],
  "summary": "Consolidated summary text",
  "keywords": ["keyword1", "keyword2", "..."],
  "similar_reports_count": 3,
  "insights_from_knowledge_base": "Analysis text...",
  "created_at": "2024-01-01T12:00:00Z",
  "updated_at": "2024-01-01T12:00:00Z"
}
```

## Example Usage

### Mathematical Calculations

The calculator agent can perform operations like:

- Sum of lists: `[10, 20, 30, 40, 50]` → `150`
- Two number addition: `123 + 456` → `579`
- Decimal calculations: `[1.5, 2.5, 3.5]` → `7.5`

### Report Consolidation

Input strings like:

```python
[
    "Customer satisfaction increased by 15% this quarter",
    "Sales revenue grew by 22% compared to last year",
    "Support ticket resolution time improved by 30%"
]
```

Generate reports with:

- Consolidated business insights
- Historical pattern analysis
- Key performance indicators
- Strategic recommendations

## Configuration Options

### Environment Variables

| Variable                  | Description                       | Default                      | Required |
| ------------------------- | --------------------------------- | ---------------------------- | -------- |
| `OPENAI_API_KEY`          | OpenAI API key for LLM operations | -                            | ✅       |
| `MONGODB_URI`             | MongoDB connection string         | `mongodb://localhost:27017/` | ✅       |
| `MONGODB_DB_NAME`         | Database name                     | `creaitool_reports`          | ❌       |
| `MONGODB_COLLECTION_NAME` | Collection name                   | `consolidated_reports`       | ❌       |
| `OPENAI_MODEL_NAME`       | Specific OpenAI model             | `gpt-4-turbo-preview`        | ❌       |

### MongoDB Setup Options

1. **Local Development**

   ```env
   MONGODB_URI=mongodb://localhost:27017/
   ```

2. **MongoDB Atlas Cloud**

   ```env
   MONGODB_URI=mongodb+srv://user:pass@cluster.mongodb.net/
   ```

3. **Custom MongoDB Instance**
   ```env
   MONGODB_URI=mongodb://host:port/database
   ```

## Testing

### Run All Tests

```bash
# Test MongoDB report consolidation
poetry run python test_mongodb_report_tool.py

# Test addition functionality
poetry run python test_addition_tool.py
```

### Test Coverage

- ✅ String consolidation with various input types
- ✅ Knowledge base search functionality
- ✅ MongoDB connection and data storage
- ✅ Error handling and edge cases
- ✅ Mathematical operations and calculations

## Architecture

### Agent Structure

```
Crew AI Demo
├── Mathematical Calculator Agent
│   ├── add_numbers tool
│   └── add_two_numbers tool
└── Report Analyst Agent
    ├── consolidate_strings_report tool
    └── search_knowledge_base tool
```

### Data Flow

1. **Input Processing**: Validate and process string inputs
2. **Knowledge Search**: Query MongoDB for similar reports
3. **Report Generation**: Create consolidated analysis
4. **Storage**: Save report to MongoDB for future reference
5. **Output**: Return formatted report with insights

## Troubleshooting

### Common Issues

1. **MongoDB Connection Failed**

   - Ensure MongoDB is running
   - Check connection string in `.env`
   - Verify network connectivity

2. **OpenAI API Errors**

   - Verify API key is correct
   - Check API quota and billing
   - Ensure model access permissions

3. **Import Errors**
   - Run `poetry install` to install dependencies
   - Check Python version (≥3.10, <3.14)
   - Verify virtual environment activation

### Getting Help

- Check the test files for usage examples
- Review error messages for specific guidance
- Ensure all environment variables are properly set

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests for new functionality
5. Submit a pull request

## License

This project is for demonstration purposes. See LICENSE file for details.
