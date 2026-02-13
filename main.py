#!/usr/bin/env python3
"""
Crew AI Addition Tool Demo
A simple demonstration of Crew AI with a custom addition tool and MongoDB report consolidation
"""

import os
from dotenv import load_dotenv
from crewai import Agent, Task, Crew, Process
from tools.addition_tool import add_numbers, add_two_numbers
from tools.mongodb_report_tool import consolidate_strings_report, search_knowledge_base

# Load environment variables
load_dotenv()

def main():
    """Main function to run the Crew AI demo with multiple agents and tasks"""
    
    # Create a mathematical agent with addition tools
    calculator = Agent(
        role='Mathematical Calculator',
        goal='Perform mathematical calculations and provide accurate numerical results',
        backstory="""You are a precise mathematical calculator with expertise in 
        performing various mathematical operations. You have access to tools for 
        addition and can handle both simple and complex calculations.""",
        tools=[add_numbers, add_two_numbers],
        verbose=False ,
        allow_delegation=False
    )
    
    # Create a report consolidation agent with MongoDB tools
    report_analyst = Agent(
        role='Report Analyst',
        goal='Consolidate multiple text inputs into comprehensive reports using knowledge base insights',
        backstory="""You are an expert analyst specializing in information consolidation 
        and report generation. You have access to a MongoDB knowledge base that contains 
        historical reports and insights. Your role is to take multiple text inputs and 
        create coherent, comprehensive reports that leverage both the input data and 
        existing knowledge base information.""",
        tools=[consolidate_strings_report, search_knowledge_base],
        verbose=False ,
        allow_delegation=False
    )
    
    # Create a mathematical calculation task
    calculation_task = Task(
        description="""Perform various addition calculations to demonstrate the 
        mathematical capabilities. 
        
        1. Calculate the sum of the list [10, 20, 30, 40, 50]
        2. Add the numbers 123 and 456 together
        3. Calculate the sum of [1.5, 2.5, 3.5, 4.5, 5.5]
        4. Add 1000 and 2000 together
        
        Provide both results with clear explanations for each calculation.""",
        agent=calculator,
        expected_output="Results of addition calculations with explanations for each step."
    )
    
    # Create a report consolidation task
    report_task = Task(
        description="""Consolidate the following list of strings into a comprehensive report 
        using the MongoDB knowledge base:
        
        String inputs to consolidate:
        [
            "Customer satisfaction survey results showing 85% satisfaction rate with recent product updates",
            "Sales team reported 15% increase in Q4 revenue compared to previous quarter",
            "Technical support tickets decreased by 20% after implementing new help documentation",
            "User engagement metrics indicate 30% more time spent on platform features",
            "Marketing campaign generated 500 new leads with 12% conversion rate"
        ]
        
        Create a comprehensive business performance report that consolidates these insights 
        and leverages any similar reports from the knowledge base.""",
        agent=report_analyst,
        expected_output="A consolidated business performance report with insights from knowledge base and clear analysis."
    )
    
    # Create crew with both agents
    crew = Crew(
        agents=[calculator, report_analyst],
        tasks=[calculation_task, report_task],
        verbose=False ,
        process=Process.sequential
    )
    
    # Execute the crew
    print("🧮 Starting Crew AI Demo with Addition and Report Consolidation...")
    print("=" * 70)
    
    result = crew.kickoff()
    
    print("\n" + "=" * 70)
    print("📋 Final Results:")
    print("=" * 70)
    print(result)
    
    return result

def demo_report_consolidation():
    """Standalone demo function for report consolidation functionality"""
    
    print("📊 MongoDB Report Consolidation Demo")
    print("=" * 50)
    
    # Create only the report analyst agent
    report_analyst = Agent(
        role='Report Analyst',
        goal='Consolidate multiple text inputs into comprehensive reports using knowledge base insights',
        backstory="""You are an expert analyst specializing in information consolidation 
        and report generation. You have access to a MongoDB knowledge base that contains 
        historical reports and insights.""",
        tools=[consolidate_strings_report, search_knowledge_base],
        verbose=False ,
        allow_delegation=False
    )
    
    # Sample data for demonstration
    sample_strings = [
        "Market research indicates strong demand for sustainable products in urban areas",
        "Competitor analysis reveals pricing strategies 10-15% above our current rates",
        "Customer feedback highlights need for improved mobile app functionality",
        "Supply chain optimization reduced delivery times by 25% in test markets",
        "Brand awareness campaign increased recognition by 40% in target demographics"
    ]
    
    # Create report consolidation task
    report_task = Task(
        description=f"""Consolidate the following business intelligence data into a 
        comprehensive strategic report:
        
        Data inputs: {sample_strings}
        
        Generate a report that includes market insights, competitive positioning, 
        and strategic recommendations based on the data and knowledge base insights.""",
        agent=report_analyst,
        expected_output="Strategic business intelligence report with actionable insights."
    )
    
    # Create crew with only the report analyst
    crew = Crew(
        agents=[report_analyst],
        tasks=[report_task],
        verbose=False ,
        process=Process.sequential
    )
    
    result = crew.kickoff()
    
    print("\n" + "=" * 50)
    print("📋 Report Consolidation Result:")
    print("=" * 50)
    print(result)
    
    return result

if __name__ == "__main__":
    # You can run either the full demo or just the report consolidation demo
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "--report-only":
        demo_report_consolidation()
    else:
        main() 