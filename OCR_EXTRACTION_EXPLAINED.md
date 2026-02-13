# How Text Extraction from Images Works

## Overview

The system uses **OpenAI's Vision API** (GPT-4o or GPT-4o-mini) to extract text from images. This is a vision-capable language model that can "see" and read text from images.

## Step-by-Step Process

### 1. Image Upload

```
User uploads image → Saved to uploads/ directory
Example: uploads/0bff384f48f34f578393a8601f938488__Screenshot.png
```

### 2. Image Encoding

The image file is read and converted to base64 format:

```python
# Read the image file
with open(image_path, "rb") as image_file:
    # Convert binary image data to base64 string
    image_data = base64.b64encode(image_file.read()).decode('utf-8')

    # Create data URL
    image_url = f"data:image/png;base64,{image_data}"
```

**What happens:**

- Image file (binary) → Base64 string (text representation)
- Format: `data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAA...`
- This allows sending the image in a JSON API request

### 3. OpenAI Vision API Call

The encoded image is sent to OpenAI's Vision API with a specific prompt:

```python
response = client.chat.completions.create(
    model="gpt-4o-mini",  # or "gpt-4o" - vision-capable model
    messages=[
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": "Extract ALL text visible in this image. Include everything: main content, UI elements, labels, buttons, metadata, file names, dates, numbers, and any other text that appears in the image. Preserve the structure and context of the text as much as possible. Return all extracted text in a clear, organized format. If there is no text, return an empty string."
                },
                {
                    "type": "image_url",
                    "image_url": {
                        "url": image_url  # The base64-encoded image
                    }
                }
            ]
        }
    ],
    max_tokens=4000  # Maximum text length to return
)
```

**What happens:**

1. OpenAI's vision model receives the image
2. The model "sees" the image and identifies all text
3. The model reads and extracts all visible text
4. Returns the extracted text as a string

### 4. Text Processing

The extracted text is cleaned and stored:

```python
# Get the response text
extracted_text = response.choices[0].message.content

# Store it with metadata
content_info = {
    "image_texts": [f"[Image Content]\n{extracted_text}"],
    "image_text_length": len(extracted_text),
    "combined_text": f"[Image Content]\n{extracted_text}"
}
```

### 5. Storage

The extracted text is stored in two places:

1. **In-Memory Dictionary** (`DOCUMENT_CONTENT_STORE`):

   - Fast access
   - Contains raw extracted text
   - Used by `/api/files/{id}/extracted-text` endpoint

2. **RAG Tool / ChromaDB** (`DOCUMENT_RAG_STORE`):
   - For semantic search
   - Text is chunked and embedded
   - Used by `/api/query` endpoint

## Technical Details

### Vision Model Capabilities

**OpenAI's GPT-4o / GPT-4o-mini:**

- Can process images up to certain resolution limits
- Understands text in various fonts, sizes, orientations
- Can read text in different languages
- Handles both printed and handwritten text (to some extent)
- Can understand context (e.g., UI elements vs. content)

### Image Format Support

The system supports:

- PNG (`.png`)
- JPEG (`.jpg`, `.jpeg`)
- GIF (`.gif`)
- BMP (`.bmp`)
- WEBP (`.webp`)
- TIFF (`.tiff`, `.tif`)

### Base64 Encoding

**Why Base64?**

- JSON/HTTP APIs can't send binary data directly
- Base64 converts binary → text
- Safe to transmit over HTTP
- Standard encoding format

**Example:**

```
Original: Binary image data (cannot be sent in JSON)
Encoded:  data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAA...
          ↑ This can be sent in JSON
```

### Token Limits

- `max_tokens=4000`: Maximum characters the API will return
- If image has more text, it might be truncated
- For very text-heavy images, consider using `gpt-4o` (higher limits)

## Complete Flow Diagram

```
┌─────────────┐
│ User uploads│
│   image     │
└──────┬──────┘
       │
       ▼
┌─────────────────┐
│ Save to uploads/│
│   directory     │
└──────┬──────────┘
       │
       ▼
┌──────────────────┐
│ Read image file  │
│ (binary data)    │
└──────┬───────────┘
       │
       ▼
┌──────────────────┐
│ Encode to base64 │
│ (text format)    │
└──────┬───────────┘
       │
       ▼
┌──────────────────────────┐
│ Send to OpenAI Vision API│
│ - Image (base64)         │
│ - Prompt: "Extract all   │
│   text..."               │
└──────┬───────────────────┘
       │
       ▼
┌──────────────────┐
│ OpenAI processes │
│ - "Sees" image   │
│ - Identifies text│
│ - Extracts text  │
└──────┬───────────┘
       │
       ▼
┌──────────────────┐
│ Return extracted │
│ text (string)    │
└──────┬───────────┘
       │
       ▼
┌──────────────────┐
│ Store text in    │
│ - Memory store   │
│ - RAG Tool       │
└──────────────────┘
```

## Example

**Input Image:**

```
┌─────────────────────────────┐
│ Screenshot.png              │
│                             │
│  Hello World                │
│  Created: 2025-01-01       │
│  Size: 1.2 MB              │
└─────────────────────────────┘
```

**API Call:**

```python
# Image encoded as base64
image_url = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAA..."

# Sent to OpenAI
response = openai.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{
        "role": "user",
        "content": [
            {"type": "text", "text": "Extract ALL text..."},
            {"type": "image_url", "image_url": {"url": image_url}}
        ]
    }]
)
```

**Output:**

```
"Hello World\nCreated: 2025-01-01\nSize: 1.2 MB"
```

## Advantages of This Approach

1. **No OCR Libraries Needed**: Uses OpenAI's advanced vision model
2. **High Accuracy**: GPT-4o models are very good at reading text
3. **Context Understanding**: Can distinguish content from UI elements
4. **Multi-language**: Supports many languages
5. **Handles Various Formats**: Works with screenshots, photos, scanned documents

## Limitations

1. **API Costs**: Each extraction costs API tokens
2. **Rate Limits**: Subject to OpenAI's rate limits
3. **Token Limits**: `max_tokens=4000` might truncate very long text
4. **Internet Required**: Needs connection to OpenAI API
5. **Processing Time**: API calls take a few seconds

## Alternative Approaches (Not Used)

- **Tesseract OCR**: Traditional OCR library (would require installation)
- **EasyOCR**: Python OCR library (would require installation)
- **Google Vision API**: Alternative cloud OCR service
- **Azure Computer Vision**: Microsoft's OCR service

We use OpenAI because:

- Already integrated with CrewAI
- High accuracy
- No additional dependencies
- Works well with the existing LLM infrastructure
