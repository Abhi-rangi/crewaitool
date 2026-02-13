#!/usr/bin/env python3
"""
Quick test script to upload an image and query it.

Usage:
    poetry run python test_image_upload.py /path/to/image.png
"""

import requests
import sys
from pathlib import Path

BASE_URL = "http://localhost:8000"


def test_image_upload(image_path: str):
    """Test uploading an image and querying it."""
    print(f"\n📤 Testing image upload: {image_path}")
    print("=" * 70)
    
    # Check if server is running
    try:
        response = requests.get(f"{BASE_URL}/api/health", timeout=2)
        if response.status_code != 200:
            print("❌ Server is not responding correctly")
            return
    except requests.exceptions.RequestException:
        print(f"❌ Cannot connect to server at {BASE_URL}")
        print("   Please start the server first: poetry run python document_api_with_ocr.py")
        return
    
    print("✅ Server is running!")
    
    # Upload image
    print(f"\n📤 Uploading image...")
    with open(image_path, "rb") as f:
        files = {"file": (Path(image_path).name, f, "image/png")}
        response = requests.post(f"{BASE_URL}/api/upload", files=files)
    
    if response.status_code == 200:
        data = response.json()
        print(f"✅ Image uploaded successfully!")
        print(f"   File ID: {data['file']['id']}")
        print(f"   Images processed: {data['processing_info']['images_processed']}")
        print(f"   Image text length: {data['processing_info']['image_text_length']} characters")
        
        file_id = data['file']['id']
        
        # Query the image
        print(f"\n❓ Querying image...")
        query = "What text is in this image?"
        payload = {
            "file_id": file_id,
            "query": query
        }
        response = requests.post(f"{BASE_URL}/api/query", json=payload)
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Query successful!")
            print(f"\n💬 Answer:")
            print("-" * 70)
            print(result['answer'])
        else:
            print(f"❌ Query failed: {response.status_code} - {response.text}")
    else:
        print(f"❌ Upload failed: {response.status_code} - {response.text}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python test_image_upload.py /path/to/image.png")
        sys.exit(1)
    
    image_path = sys.argv[1]
    if not Path(image_path).exists():
        print(f"❌ Image file not found: {image_path}")
        sys.exit(1)
    
    test_image_upload(image_path)

