"""
Addition Tool for Crew AI
A custom tool that performs mathematical addition operations
"""

from crewai.tools import tool
from typing import List, Union


@tool("Add Numbers")
def add_numbers(numbers: List[Union[int, float]]) -> float:
    """
    Add a list of numbers together.
    
    Args:
        numbers: A list of numbers (integers or floats) to add
        
    Returns:
        float: The sum of all numbers
        
    Raises:
        ValueError: If the input is not a list or contains non-numeric values
    """
    try:
        if not isinstance(numbers, list):
            raise ValueError("Input must be a list of numbers")
        
        if not numbers:
            return 0.0
            
        # Validate that all items are numbers
        for num in numbers:
            if not isinstance(num, (int, float)):
                raise ValueError(f"All items must be numbers, got {type(num)} for value {num}")
        
        return sum(numbers)
        
    except Exception as e:
        return f"Error: {str(e)}"


@tool("Add Two Numbers")
def add_two_numbers(a: Union[int, float], b: Union[int, float]) -> float:
    """
    Add two numbers together.
    
    Args:
        a: First number
        b: Second number
        
    Returns:
        float: The sum of a and b
    """
    try:
        if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
            raise ValueError("Both inputs must be numbers")
        
        return float(a + b)
        
    except Exception as e:
        return f"Error: {str(e)}" 