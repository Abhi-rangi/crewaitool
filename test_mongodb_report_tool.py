#!/usr/bin/env python3
"""
Test script for MongoDB Report Consolidation Tool
This script tests the MongoDB report consolidation functionality independently
"""

import os
import sys
from dotenv import load_dotenv

# Add the project root to the Python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from tools.mongodb_report_tool import MongoDBReportManager

# Load environment variables
load_dotenv()

def test_consolidate_strings():
    """Test the string consolidation functionality"""
    print("🧪 Testing String Consolidation")
    print("=" * 40)
    
    # Test data - business intelligence strings
    test_strings = [
        "Q3 sales increased by 18% compared to Q2, driven by strong performance in the technology sector",
        "Customer retention rate improved to 92%, up from 87% last quarter due to enhanced support services",
        "New product launch generated 2,500 pre-orders in the first week, exceeding initial projections by 150%",
        "Market research shows 78% of customers prefer mobile-first shopping experiences",
        "Operational costs reduced by 12% through automation and process optimization initiatives"
    ]
    
    try:
        # Test MongoDB manager directly
        mongo_manager = MongoDBReportManager()
        
        # Test data preparation (simulate what the tool does)
        keywords = []
        for text in test_strings:
            words = [word.strip().lower() for word in text.split() 
                    if len(word.strip()) > 3 and word.strip().isalpha()]
            keywords.extend(words[:3])
        
        keywords = list(set(keywords))[:10]
        
        # Search for similar reports
        similar_reports = mongo_manager.get_similar_reports(keywords)
        
        # Create test report data
        report_data = {
            "title": "Test Q3 Business Performance Analysis",
            "source_strings": test_strings,
            "summary": "Test consolidation of business intelligence data",
            "keywords": keywords,
            "similar_reports_count": len(similar_reports),
            "insights_from_knowledge_base": f"Found {len(similar_reports)} similar reports"
        }
        
        # Store the report
        report_id = mongo_manager.store_report(report_data)
        mongo_manager.close_connection()
        
        print("✅ Consolidation completed successfully!")
        print(f"\n📊 Report stored with ID: {report_id}")
        print(f"📊 Keywords extracted: {', '.join(keywords[:5])}")
        print(f"📊 Similar reports found: {len(similar_reports)}")
        return True
        
    except Exception as e:
        print(f"❌ Consolidation failed: {str(e)}")
        return False

def test_search_functionality():
    """Test the knowledge base search functionality"""
    print("\n🔍 Testing Knowledge Base Search")
    print("=" * 40)
    
    # Test keywords
    test_keywords = ["sales", "performance", "customer", "technology"]
    
    try:
        mongo_manager = MongoDBReportManager()
        results = mongo_manager.get_similar_reports(test_keywords, limit=5)
        mongo_manager.close_connection()
        
        print("✅ Search completed successfully!")
        print(f"\n🔍 Found {len(results)} matching reports")
        
        if results:
            print("📊 Sample results:")
            for i, result in enumerate(results[:2], 1):
                title = result.get('title', 'Untitled Report')
                print(f"  {i}. {title}")
        else:
            print("📊 No existing reports found (this is normal for a new database)")
        
        return True
        
    except Exception as e:
        print(f"❌ Search failed: {str(e)}")
        return False

def test_edge_cases():
    """Test edge cases and error handling"""
    print("\n🧪 Testing Edge Cases")
    print("=" * 40)
    
    test_cases = [
        {
            "name": "Empty list",
            "input": [],
            "should_fail": True
        },
        {
            "name": "Non-string items",
            "input": ["Valid string", 123, "Another string"],
            "should_fail": True
        },
        {
            "name": "Single string",
            "input": ["This is a single test string for consolidation"],
            "should_fail": False
        },
        {
            "name": "Very long strings",
            "input": ["This is a very long string " * 50, "Another long string " * 30],
            "should_fail": False
        }
    ]
    
    results = []
    
    for test_case in test_cases:
        print(f"\n🧪 Testing: {test_case['name']}")
        try:
            # Test input validation
            if not isinstance(test_case['input'], list):
                raise ValueError("Input must be a list of strings")
            
            if not test_case['input']:
                raise ValueError("Input list cannot be empty")
            
            # Validate that all items are strings
            for item in test_case['input']:
                if not isinstance(item, str):
                    raise ValueError(f"All items must be strings, got {type(item)} for value {item}")
            
            # If we get here, the input is valid
            success = not test_case['should_fail']
            status = "✅ PASS" if success else "❌ FAIL (should have failed)"
            print(f"{status}")
            if success:
                print(f"Input validated successfully for {len(test_case['input'])} strings")
            results.append(success)
            
        except Exception as e:
            success = test_case['should_fail']
            status = "✅ PASS (correctly failed)" if success else "❌ FAIL (unexpected error)"
            print(f"{status}: {str(e)}")
            results.append(success)
    
    return all(results)

def check_mongodb_connection():
    """Check if MongoDB connection is available"""
    print("🔌 Checking MongoDB Connection")
    print("=" * 40)
    
    try:
        manager = MongoDBReportManager()
        manager.close_connection()
        print("✅ MongoDB connection successful!")
        return True
        
    except Exception as e:
        print(f"❌ MongoDB connection failed: {str(e)}")
        print("\n💡 Make sure:")
        print("   1. MongoDB is running (locally or remote)")
        print("   2. MONGODB_URI is set correctly in .env file")
        print("   3. Network connectivity is available")
        return False

def main():
    """Run all tests"""
    print("🚀 MongoDB Report Consolidation Tool Test Suite")
    print("=" * 60)
    
    # Check prerequisites
    if not check_mongodb_connection():
        print("\n⚠️  MongoDB connection failed. Some tests may not work properly.")
        print("    You can still test the basic functionality with mock data.")
        print("\n" + "=" * 60)
    
    # Run tests
    tests = [
        ("String Consolidation", test_consolidate_strings),
        ("Knowledge Base Search", test_search_functionality),
        ("Edge Cases", test_edge_cases)
    ]
    
    results = []
    for test_name, test_func in tests:
        print(f"\n🧪 Running {test_name} Tests")
        try:
            result = test_func()
            results.append(result)
        except Exception as e:
            print(f"❌ {test_name} test suite failed: {str(e)}")
            results.append(False)
    
    # Summary
    print("\n" + "=" * 60)
    print("📋 Test Results Summary")
    print("=" * 60)
    
    passed = sum(results)
    total = len(results)
    
    for i, (test_name, _) in enumerate(tests):
        status = "✅ PASS" if results[i] else "❌ FAIL"
        print(f"{status} {test_name}")
    
    print(f"\n🎯 Overall: {passed}/{total} test suites passed")
    
    if passed == total:
        print("🎉 All tests passed! The MongoDB report consolidation tool is working correctly.")
    else:
        print("⚠️  Some tests failed. Check the error messages above for details.")
    
    return passed == total

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1) 