#!/usr/bin/env python3
"""
Example script demonstrating how to use the OCR API endpoints.

This script shows how to:
1. Upload an image and extract text
2. Query the extracted text
3. Process an image from URL
4. Query an image URL directly

Usage:
    poetry run python ocr_api_example.py
"""

import requests
import sys
from pathlib import Path

# Base URL for the API
BASE_URL = "http://localhost:8000"


def upload_image(image_path: str) -> dict:
    """Upload an image file and extract text."""
    print(f"\n📤 Uploading image: {image_path}")
    print("=" * 70)
    
    with open(image_path, "rb") as f:
        files = {"file": (Path(image_path).name, f, "image/png")}
        response = requests.post(f"{BASE_URL}/api/ocr/upload", files=files)
    
    if response.status_code == 200:
        data = response.json()
        print(f"✅ Image uploaded successfully!")
        print(f"   Image ID: {data['image']['id']}")
        print(f"   Extracted text length: {data['image']['extracted_text_length']} characters")
        print(f"\n📝 Extracted text preview (first 200 chars):")
        print("-" * 70)
        print(data['extracted_text'][:200] + "..." if len(data['extracted_text']) > 200 else data['extracted_text'])
        return data
    else:
        print(f"❌ Error: {response.status_code} - {response.text}")
        return None


def query_image(image_id: str, query: str) -> dict:
    """Query the extracted text from an uploaded image."""
    print(f"\n❓ Querying image: {image_id}")
    print(f"   Query: {query}")
    print("=" * 70)
    
    payload = {
        "image_id": image_id,
        "query": query
    }
    response = requests.post(f"{BASE_URL}/api/ocr/query", json=payload)
    
    if response.status_code == 200:
        data = response.json()
        print(f"✅ Query processed successfully!")
        print(f"\n💬 Answer:")
        print("-" * 70)
        print(data['answer'])
        return data
    else:
        print(f"❌ Error: {response.status_code} - {response.text}")
        return None


def process_image_url(image_url: str) -> dict:
    """Process an image from a URL and extract text."""
    print(f"\n🌐 Processing image from URL: {image_url}")
    print("=" * 70)
    
    payload = {
        "image_url": image_url
    }
    response = requests.post(f"{BASE_URL}/api/ocr/process-url", json=payload)
    
    if response.status_code == 200:
        data = response.json()
        print(f"✅ Image processed successfully!")
        print(f"   Extracted text length: {len(data['extracted_text'])} characters")
        print(f"\n📝 Extracted text preview (first 200 chars):")
        print("-" * 70)
        print(data['extracted_text'][:200] + "..." if len(data['extracted_text']) > 200 else data['extracted_text'])
        return data
    else:
        print(f"❌ Error: {response.status_code} - {response.text}")
        return None


def query_image_url(image_url: str, query: str) -> dict:
    """Extract text from an image URL and query it in one step."""
    print(f"\n🌐 Querying image from URL: {image_url}")
    print(f"   Query: {query}")
    print("=" * 70)
    
    payload = {
        "image_url": image_url,
        "query": query
    }
    response = requests.post(f"{BASE_URL}/api/ocr/query-url", json=payload)
    
    if response.status_code == 200:
        data = response.json()
        print(f"✅ Query processed successfully!")
        print(f"\n💬 Answer:")
        print("-" * 70)
        print(data['answer'])
        print(f"\n📝 Extracted text preview (first 200 chars):")
        print("-" * 70)
        print(data['extracted_text'][:200] + "..." if len(data['extracted_text']) > 200 else data['extracted_text'])
        return data
    else:
        print(f"❌ Error: {response.status_code} - {response.text}")
        return None


def list_images() -> dict:
    """List all uploaded images."""
    print(f"\n📋 Listing uploaded images...")
    print("=" * 70)
    
    response = requests.get(f"{BASE_URL}/api/ocr/images")
    
    if response.status_code == 200:
        data = response.json()
        images = data.get('images', [])
        print(f"✅ Found {len(images)} uploaded image(s)")
        for img in images:
            print(f"   - {img['original_name']} (ID: {img['id']})")
        return data
    else:
        print(f"❌ Error: {response.status_code} - {response.text}")
        return None


def main():
    """Main function demonstrating OCR API usage."""
    print("🔍 OCR API Example")
    print("=" * 70)
    print("Make sure the OCR API server is running:")
    print("  poetry run python document_api_ocr.py")
    print("=" * 70)
    
    # Check if server is running
    try:
        response = requests.get(f"{BASE_URL}/api/health", timeout=2)
        if response.status_code != 200:
            print(f"❌ Server is not responding correctly")
            sys.exit(1)
    except requests.exceptions.RequestException:
        print(f"❌ Cannot connect to server at {BASE_URL}")
        print("   Please start the server first: poetry run python document_api_ocr.py")
        sys.exit(1)
    
    print("✅ Server is running!")
    
    # Example 1: Upload and query a local image (if provided)
    if len(sys.argv) > 1:
        image_path = sys.argv[1]
        if Path(image_path).exists():
            result = upload_image(image_path)
            if result:
                image_id = result['image']['id']
                # Example query
                query_image(image_id, "What is the main content of this image?")
        else:
            print(f"❌ Image file not found: {image_path}")
    
    # Example 2: Process image from URL
    # Uncomment and provide a valid image URL to test
    # process_image_url("https://example.com/image.png")
    
    # Example 3: Query image URL directly
    # Uncomment and provide a valid image URL and query to test
    # query_image_url("https://example.com/receipt.png", "What is the total amount?")
    
    # List all uploaded images
    list_images()
    
    print("\n" + "=" * 70)
    print("✨ Examples completed!")
    print("=" * 70)


if __name__ == "__main__":
    main()

