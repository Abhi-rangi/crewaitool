#!/usr/bin/env python3
"""
Test script for the Addition Tool
Demonstrates the functionality of the custom addition tools
"""

from tools.addition_tool import add_numbers, add_two_numbers


def test_addition_functions():
    """Test the addition functions directly"""
    print("🧮 Testing Addition Tool Functions")
    print("=" * 40)
    
    # Test add_numbers function
    print("\n1. Testing add_numbers function:")
    test_cases = [
        [1, 2, 3, 4, 5],
        [10.5, 20.5, 30.5],
        [100, 200, 300, 400, 500],
        []
    ]
    
    for numbers in test_cases:
        result = add_numbers.func(numbers)
        print(f"   Input: {numbers} -> Result: {result}")
    
    # Test add_two_numbers function
    print("\n2. Testing add_two_numbers function:")
    test_pairs = [
        (5, 3),
        (10.5, 20.5),
        (100, 200),
        (0, 0)
    ]
    
    for a, b in test_pairs:
        result = add_two_numbers.func(a, b)
        print(f"   Input: {a} + {b} -> Result: {result}")
    
    # Test error handling
    print("\n3. Testing error handling:")
    try:
        result = add_numbers.func("not a list")
        print(f"   Invalid input test: {result}")
    except Exception as e:
        print(f"   Error caught: {e}")


def test_crew_tools():
    """Test the Crew AI Tool instances"""
    print("\n🔧 Testing Crew AI Tool Instances")
    print("=" * 40)
    
    # Test add_numbers function
    print("\n1. Testing add_numbers tool:")
    test_list = [1, 2, 3, 4, 5]
    result = add_numbers.func(test_list)
    print(f"   Tool: {add_numbers.name}")
    print(f"   Description: {add_numbers.description}")
    print(f"   Input: {test_list} -> Result: {result}")
    
    # Test add_two_numbers function
    print("\n2. Testing add_two_numbers tool:")
    a, b = 15, 25
    result = add_two_numbers.func(a, b)
    print(f"   Tool: {add_two_numbers.name}")
    print(f"   Description: {add_two_numbers.description}")
    print(f"   Input: {a} + {b} -> Result: {result}")


if __name__ == "__main__":
    test_addition_functions()
    test_crew_tools()
    print("\n✅ All tests completed!") 