#!/usr/bin/env python3
"""
Example script demonstrating how to use the Document API with OCR support.

This script shows how to:
1. Upload a PDF (which extracts text and images, runs OCR on images)
2. Query the document (searches both PDF text and image-extracted text)

Usage:
    poetry run python document_query_example.py /path/to/document.pdf
"""

import requests
import sys
from pathlib import Path

# Base URL for the API
BASE_URL = "http://localhost:8000"


def upload_document(file_path: str, model: str = None) -> dict:
    """Upload a document and process it (extract text and images, run OCR)."""
    print(f"\n📤 Uploading document: {file_path}")
    print("=" * 70)
    
    with open(file_path, "rb") as f:
        files = {"file": (Path(file_path).name, f, "application/pdf")}
        data = {"model": model} if model else {}
        response = requests.post(f"{BASE_URL}/api/upload", files=files, data=data)
    
    if response.status_code == 200:
        data = response.json()
        print(f"✅ Document uploaded and processed successfully!")
        print(f"   File ID: {data['file']['id']}")
        print(f"   PDF text length: {data['processing_info']['pdf_text_length']} characters")
        print(f"   Images found: {data['processing_info']['images_found']}")
        print(f"   Images processed: {data['processing_info']['images_processed']}")
        print(f"   Image text length: {data['processing_info']['image_text_length']} characters")
        return data
    else:
        print(f"❌ Error: {response.status_code} - {response.text}")
        return None


def query_document(file_id: str, query: str, model: str = None) -> dict:
    """Query a document (searches both PDF text and image-extracted text)."""
    print(f"\n❓ Querying document: {file_id}")
    print(f"   Query: {query}")
    print("=" * 70)
    
    payload = {
        "file_id": file_id,
        "query": query
    }
    if model:
        payload["model"] = model
    
    response = requests.post(f"{BASE_URL}/api/query", json=payload)
    
    if response.status_code == 200:
        data = response.json()
        print(f"✅ Query processed successfully!")
        print(f"\n💬 Answer:")
        print("-" * 70)
        print(data['answer'])
        print(f"\n📊 Content sources used:")
        print(f"   - PDF text: {'Yes' if data['content_sources']['pdf_text_available'] else 'No'}")
        print(f"   - Images processed: {data['content_sources']['images_processed']}")
        print(f"   - Image text: {'Yes' if data['content_sources']['image_text_available'] else 'No'}")
        return data
    else:
        print(f"❌ Error: {response.status_code} - {response.text}")
        return None


def list_documents() -> dict:
    """List all uploaded documents."""
    print(f"\n📋 Listing uploaded documents...")
    print("=" * 70)
    
    response = requests.get(f"{BASE_URL}/api/files")
    
    if response.status_code == 200:
        data = response.json()
        files = data.get('files', [])
        print(f"✅ Found {len(files)} uploaded document(s)")
        for file_info in files:
            print(f"   - {file_info['original_name']} (ID: {file_info['id']})")
            print(f"     PDF text: {file_info.get('pdf_text_length', 0)} chars, "
                  f"Images: {file_info.get('images_processed', 0)}/{file_info.get('images_found', 0)}")
        return data
    else:
        print(f"❌ Error: {response.status_code} - {response.text}")
        return None


def main():
    """Main function demonstrating document API usage."""
    print("📄 Document API with OCR Support - Example")
    print("=" * 70)
    print("Make sure the API server is running:")
    print("  poetry run python document_api_with_ocr.py")
    print("=" * 70)
    
    # Check if server is running
    try:
        response = requests.get(f"{BASE_URL}/api/health", timeout=2)
        if response.status_code != 200:
            print(f"❌ Server is not responding correctly")
            sys.exit(1)
        health_data = response.json()
        print(f"✅ Server is running!")
        print(f"   PDF support: {health_data.get('pdf_support', 'unknown')}")
    except requests.exceptions.RequestException:
        print(f"❌ Cannot connect to server at {BASE_URL}")
        print("   Please start the server first: poetry run python document_api_with_ocr.py")
        sys.exit(1)
    
    # Example: Upload and query a document (if provided)
    if len(sys.argv) > 1:
        file_path = sys.argv[1]
        if Path(file_path).exists():
            # Upload document
            result = upload_document(file_path)
            if result:
                file_id = result['file']['id']
                
                # Example queries
                queries = [
                    "What is this document about?",
                    "Are there any images or charts in this document? What information do they contain?",
                    "Summarize the key points from this document.",
                ]
                
                for query in queries:
                    query_document(file_id, query)
                    print()
        else:
            print(f"❌ File not found: {file_path}")
    else:
        print("Usage: python document_query_example.py /path/to/document.pdf")
        print("\nExample queries you can try:")
        print("  - What is this document about?")
        print("  - What information is in the images/charts?")
        print("  - Summarize the key points")
    
    # List all documents
    list_documents()
    
    print("\n" + "=" * 70)
    print("✨ Examples completed!")
    print("=" * 70)


if __name__ == "__main__":
    main()

