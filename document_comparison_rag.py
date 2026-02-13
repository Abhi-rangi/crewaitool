#!/usr/bin/env python3
"""
Crew AI document comparison using RAG Tool from crewai-tools.

This version uses CrewAI's RagTool for semantic document analysis and comparison.
The RAG Tool provides better handling of large documents through chunking and embeddings,
allowing agents to query documents dynamically rather than working with static previews.

Usage:
    poetry run python document_comparison_rag.py doc_a.pdf doc_b.pdf
"""

import argparse
import os
from typing import Tuple

from crewai import Agent, Crew, Process, Task
from crewai_tools import RagTool
from dotenv import load_dotenv


def build_agents(rag_tool_a: RagTool, rag_tool_b: RagTool) -> Tuple[Agent, Agent, Agent]:
    """Create agents for document analysis and comparison with RAG tools."""
    analyst_backstory = (
        "You excel at analyzing documents using semantic search. "
        "Use the RAG tool to query the document for specific information, sections, "
        "numbers, clauses, and key concepts. Ask targeted questions to extract relevant details."
    )

    doc_analyst_a = Agent(
        role="Document Analyst A",
        goal="Analyze Document A using semantic search to extract key structure, numbers, and clauses.",
        backstory=analyst_backstory,
        tools=[rag_tool_a],
        verbose=False,
        allow_delegation=False,
    )

    doc_analyst_b = Agent(
        role="Document Analyst B",
        goal="Analyze Document B using semantic search to extract key structure, numbers, and clauses.",
        backstory=analyst_backstory,
        tools=[rag_tool_b],
        verbose=False,
        allow_delegation=False,
    )

    comparison_lead = Agent(
        role="Comparison Lead",
        goal="Contrast both documents and explain where they align, diverge, or create risk.",
        backstory=(
            "You are a pragmatic reviewer who can synthesize analyses from multiple sources. "
            "You have access to both document knowledge bases and can query them to find "
            "specific similarities, differences, and discrepancies. Use semantic search to "
            "find related concepts across both documents."
        ),
        tools=[rag_tool_a, rag_tool_b],
        verbose=False,
        allow_delegation=False,
    )

    return doc_analyst_a, doc_analyst_b, comparison_lead


def run_comparison(doc_a: str, doc_b: str, model_name: str) -> str:
    """Run the Crew to compare two documents using RAG Tool."""
    os.environ.setdefault("OPENAI_MODEL_NAME", model_name)

    print("Initializing RAG tools for both documents...")
    print("=" * 70)
    
    # Create separate RAG tools for each document
    # This allows agents to query each document independently
    rag_tool_a = RagTool()
    rag_tool_b = RagTool()
    
    # Add documents to their respective RAG tools
    # The add() method expects the file path as the first positional argument
    print(f"Loading Document A: {doc_a}")
    rag_tool_a.add(doc_a)
    
    print(f"Loading Document B: {doc_b}")
    rag_tool_b.add(doc_b)
    
    print("Documents loaded into RAG knowledge bases.")
    print("=" * 70)

    agent_a, agent_b, lead = build_agents(rag_tool_a, rag_tool_b)

    # Task for analyzing Document A using RAG
    summary_task_a = Task(
        description=(
            f"Analyze Document A at `{doc_a}` using the RAG tool.\n"
            "- Query the document knowledge base to understand its purpose, structure, and key content.\n"
            "- Ask specific questions about: main sections, key numbers/dates, obligations, definitions, "
            "and notable clauses.\n"
            "- Return a concise summary (≤350 words) covering all these aspects.\n"
            "- Include a short bullet list of standout quotes or clauses you discover.\n"
            "- Use the RAG tool multiple times if needed to gather comprehensive information."
        ),
        agent=agent_a,
        expected_output="Structured summary of Document A with bullets for sections, numbers, and standout items.",
    )

    # Task for analyzing Document B using RAG
    summary_task_b = Task(
        description=(
            f"Analyze Document B at `{doc_b}` using the RAG tool.\n"
            "- Query the document knowledge base to understand its purpose, structure, and key content.\n"
            "- Ask specific questions about: main sections, key numbers/dates, obligations, definitions, "
            "and notable clauses.\n"
            "- Return a concise summary (≤350 words) covering all these aspects.\n"
            "- Include a short bullet list of standout quotes or clauses you discover.\n"
            "- Use the RAG tool multiple times if needed to gather comprehensive information."
        ),
        agent=agent_b,
        expected_output="Structured summary of Document B with bullets for sections, numbers, and standout items.",
    )

    # Run both analysis tasks (can be done concurrently if needed)
    print("Running document analyses with RAG tools...")
    print("=" * 70)
    
    crew_analysis = Crew(
        agents=[agent_a, agent_b],
        tasks=[summary_task_a, summary_task_b],
        process=Process.sequential,
        verbose=False,
    )
    
    analysis_result = crew_analysis.kickoff()
    
    # Extract summaries from the analysis result
    def _extract_summary(result, agent_role: str) -> str:
        """Extract summary text from crew result."""
        if isinstance(result, str):
            return result
        # Try to find the relevant agent's output
        if hasattr(result, "tasks_output"):
            for task_output in result.tasks_output:
                if agent_role in str(task_output).lower():
                    return str(task_output)
        # Fallback to common attributes
        for attr in ("output", "result", "raw"):
            value = getattr(result, attr, None)
            if value:
                return str(value)
        return str(result)

    summary_a = _extract_summary(analysis_result, "analyst a")
    summary_b = _extract_summary(analysis_result, "analyst b")

    # Comparison task that can query both RAG tools
    comparison_task = Task(
        description=(
            "Compare Document A and Document B using the summaries below and the RAG tools.\n\n"
            "You have access to both document knowledge bases. Use them to:\n"
            "- Find specific similarities in wording, numbers, and concepts\n"
            "- Identify key differences and discrepancies\n"
            "- Discover sections that exist in one document but not the other\n"
            "- Query for related concepts across both documents\n\n"
            "Deliver a concise report with sections:\n"
            "1. Similarities - What aligns between the documents\n"
            "2. Key Differences - Specific wording changes, numbers, missing sections\n"
            "3. Risk/Impact - Potential issues or concerns\n"
            "4. Items Unique to Each Document - What's only in A or only in B\n"
            "5. Follow-up Questions - What needs clarification\n\n"
            "Use the RAG tools to find specific examples and evidence for your comparison.\n\n"
            f"Document A path: {doc_a}\n"
            f"Document B path: {doc_b}\n\n"
            "--- Summary of Document A ---\n"
            f"{summary_a}\n\n"
            "--- Summary of Document B ---\n"
            f"{summary_b}\n"
        ),
        agent=lead,
        expected_output=(
            "Comprehensive comparison report covering similarities, differences, risks, "
            "unique items, and follow-ups with specific examples from the documents."
        ),
    )

    comparison_crew = Crew(
        agents=[lead],
        tasks=[comparison_task],
        process=Process.sequential,
        verbose=False,
    )

    print("\nRunning document comparison with RAG tools...")
    print("=" * 70)
    result = comparison_crew.kickoff()
    
    print("\n" + "=" * 70)
    print("Final comparison result:")
    print("=" * 70)
    
    # Extract final result
    if isinstance(result, str):
        final_result = result
    else:
        final_result = (
            getattr(result, "output", None)
            or getattr(result, "result", None)
            or getattr(result, "raw", None)
            or str(result)
        )
    
    print(final_result)
    return final_result


def validate_path(path: str) -> str:
    """Ensure the provided path exists before starting the crew."""
    if not os.path.exists(path):
        raise argparse.ArgumentTypeError(f"File not found: {path}")
    return path


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="Compare two documents (PDF or text) using CrewAI RAG Tool and semantic search."
    )
    parser.add_argument("doc_a", type=validate_path, help="Path to the first document.")
    parser.add_argument("doc_b", type=validate_path, help="Path to the second document.")
    parser.add_argument(
        "--model",
        default="gpt-4o-mini",
        help="OpenAI model name to use (defaults to gpt-4o-mini).",
    )
    args = parser.parse_args()

    run_comparison(args.doc_a, args.doc_b, args.model)


if __name__ == "__main__":
    main()

