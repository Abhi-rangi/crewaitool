#!/usr/bin/env python3
"""
Crew AI document comparison using gpt-4o-mini.

Usage:
    poetry run python document_comparison.py doc_a.pdf doc_b.pdf
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import difflib
import os
from typing import Tuple
import traceback

from crewai import Agent, Crew, Process, Task
from dotenv import load_dotenv

from tools.document_compare_tool import _load_document_text, _top_keywords


def _build_preview(file_path: str, max_chars: int = 20_000) -> str:
    """Lightweight version of the extract tool that never goes through the Tool wrapper."""
    text, metadata = _load_document_text(file_path, max_chars=max_chars)
    keywords = _top_keywords(text, limit=18)
    preview = text[:1_600]

    details = [
        f"File: {metadata['file_name']} ({metadata['size_mb']} MB, ext={metadata['extension']})",
    ]
    if metadata.get("page_count") is not None:
        details.append(f"   Pages: {metadata['page_count']}")
    details.append(f"   Characters captured: {metadata['chars_captured']}")
    details.append(f"   Truncated: {'yes' if metadata['truncated'] else 'no'} (limit {metadata['max_chars']} chars)")
    details.append(f"   Top keywords: {', '.join(keywords) if keywords else 'n/a'}")
    details.append("")
    details.append("Preview (first ~1600 chars):")
    details.append(preview)
    return "\n".join(details)


def _compute_similarity(file_path_a: str, file_path_b: str, max_chars_per_doc: int = 20_000) -> str:
    """Lightweight version of the similarity tool that never goes through the Tool wrapper."""
    text_a, meta_a = _load_document_text(file_path_a, max_chars=max_chars_per_doc)
    text_b, meta_b = _load_document_text(file_path_b, max_chars=max_chars_per_doc)

    keywords_a = _top_keywords(text_a, limit=25)
    keywords_b = _top_keywords(text_b, limit=25)
    shared_keywords = sorted(set(keywords_a).intersection(keywords_b))

    slice_len = min(len(text_a), len(text_b), 8_000)
    overlap_ratio = 0.0 if slice_len == 0 else difflib.SequenceMatcher(None, text_a[:slice_len], text_b[:slice_len]).ratio()

    stats = [
        "Document similarity signals",
        f"A: {meta_a['file_name']} ({meta_a['size_mb']} MB, {len(keywords_a)} keywords, chars={meta_a['chars_captured']})",
        f"B: {meta_b['file_name']} ({meta_b['size_mb']} MB, {len(keywords_b)} keywords, chars={meta_b['chars_captured']})",
        f"Sequence overlap (first {slice_len} chars): {overlap_ratio:.2f}",
        f"Shared keywords ({len(shared_keywords)}): {', '.join(shared_keywords[:15]) if shared_keywords else 'none'}",
        f"Unique to A (sample): {', '.join([kw for kw in keywords_a if kw not in keywords_b][:10]) or 'n/a'}",
        f"Unique to B (sample): {', '.join([kw for kw in keywords_b if kw not in keywords_a][:10]) or 'n/a'}",
    ]
    return "\n".join(stats)


def build_agents() -> Tuple[Agent, Agent, Agent]:
    """Create agents for document analysis and comparison."""
    analyst_backstory = (
        "You excel at quickly reading documents, spotting structure, numbers, and clauses. "
        "Use the provided tools to pull previews so you can summarize without overloading context."
    )

    doc_analyst_a = Agent(
        role="Document Analyst A",
        goal="Read Document A and extract the key structure, numbers, and clauses.",
        backstory=analyst_backstory,
        tools=[],
        verbose=False,
        allow_delegation=False,
    )

    doc_analyst_b = Agent(
        role="Document Analyst B",
        goal="Read Document B and extract the key structure, numbers, and clauses.",
        backstory=analyst_backstory,
        tools=[],
        verbose=False,
        allow_delegation=False,
    )

    comparison_lead = Agent(
        role="Comparison Lead",
        goal="Contrast both documents and explain where they align, diverge, or create risk.",
        backstory=(
            "You are a pragmatic reviewer who can synthesize prior analyses and quick similarity metrics. "
            "Use the similarity tool to ground your judgement in measurable signals."
        ),
        tools=[],
        verbose=False,
        allow_delegation=False,
    )

    return doc_analyst_a, doc_analyst_b, comparison_lead


def run_comparison(doc_a: str, doc_b: str, model_name: str) -> str:
    """Run the Crew to compare two documents."""
    os.environ.setdefault("OPENAI_MODEL_NAME", model_name)

    agent_a, agent_b, lead = build_agents()

    print("Preloading document previews and similarity signals...")
    print("=" * 70)
    try:
        preview_a = _build_preview(doc_a, max_chars=20_000)
        preview_b = _build_preview(doc_b, max_chars=20_000)
        similarity_signals = _compute_similarity(doc_a, doc_b, max_chars_per_doc=20_000)
    except Exception as exc:  # pragma: no cover - debug guard
        print("Error while preloading previews/similarity:")
        traceback.print_exc()
        raise

    summary_task_a = Task(
        description=(
            f"Load and summarize Document A at `{doc_a}`.\n"
            "- Use the provided preview below (max 20k chars) and do not call any tools.\n"
            "- Return a concise summary (≤350 words) covering: purpose, key sections, numbers/dates, "
            "obligations, and any notable definitions.\n"
            "- Include a short bullet list of standout quotes or clauses.\n"
            "\n--- Document A preview (metadata + first ~1600 chars) ---\n"
            f"{preview_a}\n"
        ),
        agent=agent_a,
        expected_output="Structured summary of Document A with bullets for sections, numbers, and standout items.",
    )

    summary_task_b = Task(
        description=(
            f"Load and summarize Document B at `{doc_b}`.\n"
            "- Use the provided preview below (max 20k chars) and do not call any tools.\n"
            "- Return a concise summary (≤350 words) covering: purpose, key sections, numbers/dates, "
            "obligations, and any notable definitions.\n"
            "- Include a short bullet list of standout quotes or clauses.\n"
            "\n--- Document B preview (metadata + first ~1600 chars) ---\n"
            f"{preview_b}\n"
        ),
        agent=agent_b,
        expected_output="Structured summary of Document B with bullets for sections, numbers, and standout items.",
    )

    def _run_single_task(task: Task, agent: Agent) -> str:
        """Execute a single-agent task and return its output."""
        crew = Crew(
            agents=[agent],
            tasks=[task],
            process=Process.sequential,
            verbose=False,
        )
        return crew.kickoff()

    print("Running document summaries concurrently...")
    print("=" * 70)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            future_a = executor.submit(_run_single_task, summary_task_a, agent_a)
            future_b = executor.submit(_run_single_task, summary_task_b, agent_b)
            raw_summary_a = future_a.result()
            raw_summary_b = future_b.result()
    except Exception:  # pragma: no cover - debug guard
        print("Error while running summary tasks:")
        traceback.print_exc()
        raise

    def _as_text(output: object) -> str:
        if isinstance(output, str):
            return output
        for attr in ("output", "result", "raw"):
            value = getattr(output, attr, None)
            if value:
                return str(value)
        return str(output)

    summary_a = _as_text(raw_summary_a)
    summary_b = _as_text(raw_summary_b)

    comparison_prompt = (
        "Compare Document A and Document B using the prior summaries below plus the precomputed similarity signals. "
        "Do not call any tools. Deliver a concise report with sections: Similarities, Key Differences, Risk/Impact, "
        "Items unique to each document, and Follow-up Questions. Be specific about wording changes, numbers, and "
        "missing sections."
        f"\n\nDocument A path: {doc_a}\nDocument B path: {doc_b}"
        "\n\n--- Summary of Document A ---\n"
        f"{summary_a}\n"
        "\n--- Summary of Document B ---\n"
        f"{summary_b}\n"
        "\n--- Similarity signals (precomputed) ---\n"
        f"{similarity_signals}\n"
    )

    comparison_task = Task(
        description=comparison_prompt,
        agent=lead,
        expected_output="Comparison report covering similarities, differences, risks, unique items, and follow-ups.",
    )

    comparison_crew = Crew(
        agents=[lead],
        tasks=[comparison_task],
        process=Process.sequential,
        verbose=False,
    )

    print("\nRunning document comparison crew...")
    print("=" * 70)
    try:
        result = comparison_crew.kickoff()
    except Exception:  # pragma: no cover - debug guard
        print("Error while running comparison task:")
        traceback.print_exc()
        raise
    print("\n" + "=" * 70)
    print("Final comparison result:")
    print("=" * 70)
    print(result)
    return result


def validate_path(path: str) -> str:
    """Ensure the provided path exists before starting the crew."""
    if not os.path.exists(path):
        raise argparse.ArgumentTypeError(f"File not found: {path}")
    return path


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="Compare two documents (PDF or text) using a multi-agent Crew and gpt-4o-mini."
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
