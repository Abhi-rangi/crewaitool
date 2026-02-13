#!/usr/bin/env python3
"""
Test script for MongoDB Report Consolidation with Very Large Strings
This script demonstrates potential issues and solutions for handling large strings
"""

import os
import sys
from dotenv import load_dotenv
import time

# Add the project root to the Python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from tools.mongodb_report_tool import MongoDBReportManager

# Load environment variables
load_dotenv()

def generate_large_string(size_kb):
    """Generate a large string of specified size in KB"""
    # Create a pattern that makes sense but is repetitive
    base_text = "This is a large document containing important business information about customer engagement, market analysis, operational efficiency, revenue optimization, and strategic planning initiatives. "
    
    # Calculate how many repetitions we need
    target_size = size_kb * 1024  # Convert KB to bytes
    repetitions = target_size // len(base_text) + 1
    
    large_string = (base_text * repetitions)[:target_size]
    return large_string

def test_current_limitations():
    """Test the current implementation with increasingly large strings"""
    print("🧪 Testing Current Implementation with Large Strings")
    print("=" * 60)
    
    # Test with different string sizes
    test_sizes = [1, 10, 100, 500, 1000]  # KB sizes
    
    for i, size_kb in enumerate(test_sizes, 1):
        print(f"\n📊 Test {i}: {size_kb}KB strings")
        print("-" * 30)
        
        try:
            # Generate sample large strings
            large_strings = [
                f"Large business report {j+1}: " + generate_large_string(size_kb)
                for j in range(3)  # 3 large strings
            ]
            
            print(f"✅ Generated {len(large_strings)} strings of ~{size_kb}KB each")
            print(f"📏 Total content size: ~{size_kb * len(large_strings)}KB")
            
            # Test MongoDB storage
            start_time = time.time()
            
            mongo_manager = MongoDBReportManager()
            
            # Test keyword extraction (this might be slow)
            keywords = []
            for text in large_strings:
                # Only process first 1000 characters for keyword extraction
                sample_text = text[:1000]
                words = [word.strip().lower() for word in sample_text.split() 
                        if len(word.strip()) > 3 and word.strip().isalpha()]
                keywords.extend(words[:3])
            
            keywords = list(set(keywords))[:10]
            
            # Test report storage
            report_data = {
                "title": f"Large String Test Report - {size_kb}KB",
                "source_strings": large_strings,  # This could be problematic for very large strings
                "summary": f"Test report with {len(large_strings)} strings of {size_kb}KB each",
                "keywords": keywords,
                "similar_reports_count": 0,
                "insights_from_knowledge_base": "Test data - no insights available"
            }
            
            # Calculate approximate document size
            import json
            doc_size_bytes = len(json.dumps(report_data, default=str))
            doc_size_mb = doc_size_bytes / (1024 * 1024)
            
            print(f"📦 Estimated document size: {doc_size_mb:.2f}MB")
            
            if doc_size_mb > 16:
                print("⚠️  WARNING: Document size exceeds MongoDB 16MB limit!")
                mongo_manager.close_connection()
                continue
            
            # Try to store the report
            report_id = mongo_manager.store_report(report_data)
            mongo_manager.close_connection()
            
            end_time = time.time()
            processing_time = end_time - start_time
            
            print(f"✅ Successfully stored report: {report_id}")
            print(f"⏱️  Processing time: {processing_time:.2f} seconds")
            
            # Memory usage check (simplified)
            print(f"🧠 Approximate memory usage: {doc_size_mb:.2f}MB")
            
        except Exception as e:
            print(f"❌ Failed at {size_kb}KB: {str(e)}")
            if "too large" in str(e).lower() or "16777216" in str(e):
                print("💡 This is likely due to MongoDB's 16MB document size limit")
            break
    
    return True

def test_optimized_approach():
    """Test an optimized approach for handling large strings"""
    print("\n\n🚀 Testing Optimized Approach for Large Strings")
    print("=" * 60)
    
    # Generate very large strings (2MB each)
    large_strings = [
        f"Optimized test document {i+1}: " + generate_large_string(2048)  # 2MB each
        for i in range(2)
    ]
    
    print(f"📊 Generated {len(large_strings)} strings of ~2MB each")
    print(f"📏 Total content size: ~{2048 * len(large_strings) / 1024}MB")
    
    try:
        mongo_manager = MongoDBReportManager()
        
        # Optimized approach: Store metadata and truncated content
        truncated_strings = []
        string_metadata = []
        
        for i, string in enumerate(large_strings):
            # Store metadata about each string
            metadata = {
                "index": i,
                "original_length": len(string),
                "preview": string[:500],  # Store larger preview
                "keywords": [word.strip().lower() for word in string[:1000].split() 
                           if len(word.strip()) > 3 and word.strip().isalpha()][:10],
                "truncated": len(string) > 500
            }
            string_metadata.append(metadata)
            
            # Store truncated version for the report
            if len(string) > 1000:
                truncated = string[:800] + f"... [TRUNCATED - Original length: {len(string)} characters]"
            else:
                truncated = string
            truncated_strings.append(truncated)
        
        # Create optimized report data
        optimized_report_data = {
            "title": "Optimized Large String Report",
            "string_count": len(large_strings),
            "string_metadata": string_metadata,
            "source_strings_preview": truncated_strings,  # Truncated versions
            "total_original_size": sum(len(s) for s in large_strings),
            "summary": "Optimized handling of large strings with metadata approach",
            "keywords": [],
            "similar_reports_count": 0,
            "insights_from_knowledge_base": "Optimized approach - large strings handled efficiently"
        }
        
        # Extract keywords from previews only
        all_previews = " ".join([meta["preview"] for meta in string_metadata])
        words = [word.strip().lower() for word in all_previews.split() 
                if len(word.strip()) > 3 and word.strip().isalpha()]
        optimized_report_data["keywords"] = list(set(words))[:10]
        
        # Calculate document size
        import json
        doc_size_bytes = len(json.dumps(optimized_report_data, default=str))
        doc_size_mb = doc_size_bytes / (1024 * 1024)
        
        print(f"📦 Optimized document size: {doc_size_mb:.2f}MB")
        
        # Store the optimized report
        start_time = time.time()
        report_id = mongo_manager.store_report(optimized_report_data)
        end_time = time.time()
        
        mongo_manager.close_connection()
        
        print(f"✅ Successfully stored optimized report: {report_id}")
        print(f"⏱️  Processing time: {end_time - start_time:.2f} seconds")
        print(f"💾 Size reduction: ~{((sum(len(s) for s in large_strings) / (1024*1024)) - doc_size_mb):.2f}MB saved")
        
        # Display sample output
        print("\n📋 Sample Optimized Report Structure:")
        print("-" * 40)
        print(f"Title: {optimized_report_data['title']}")
        print(f"String Count: {optimized_report_data['string_count']}")
        print(f"Total Original Size: {optimized_report_data['total_original_size'] / (1024*1024):.2f}MB")
        print(f"Keywords: {', '.join(optimized_report_data['keywords'][:5])}")
        
        print("\n📄 String Metadata Sample:")
        for i, meta in enumerate(optimized_report_data['string_metadata'][:2]):
            print(f"  {i+1}. Length: {meta['original_length']:,} chars, "
                  f"Preview: {meta['preview'][:100]}...")
        
        return True
        
    except Exception as e:
        print(f"❌ Optimized approach failed: {str(e)}")
        return False

def main():
    """Run all large string tests"""
    print("🚀 Large String Handling Test Suite")
    print("=" * 70)
    
    print("This test demonstrates:")
    print("1. Current limitations with very large strings")
    print("2. MongoDB document size constraints (16MB limit)")
    print("3. Memory and performance implications")
    print("4. Optimized approach for handling large content")
    
    try:
        # Test current implementation
        test_current_limitations()
        
        # Test optimized approach
        test_optimized_approach()
        
        print("\n" + "=" * 70)
        print("📋 Summary and Recommendations")
        print("=" * 70)
        print("🔍 Key Issues Identified:")
        print("  1. MongoDB 16MB document size limit")
        print("  2. Memory usage with large string concatenation")
        print("  3. Processing time increases with string size")
        print("  4. Full strings stored even when only previews are displayed")
        
        print("\n💡 Recommended Solutions:")
        print("  1. Implement string truncation with metadata storage")
        print("  2. Store large content separately (e.g., GridFS)")
        print("  3. Use streaming processing for keyword extraction")
        print("  4. Implement configurable size limits")
        print("  5. Add compression for large text content")
        
        return True
        
    except Exception as e:
        print(f"❌ Test suite failed: {str(e)}")
        return False

if __name__ == "__main__":
    success = main()
    print(f"\n{'🎉 All tests completed!' if success else '⚠️ Tests completed with issues.'}")
    sys.exit(0 if success else 1) 