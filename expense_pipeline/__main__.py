"""Command line: python -m expense_pipeline"""

import argparse
import logging
import os
import sys
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv

from expense_pipeline.analysis import ClaimAnalyzer
from expense_pipeline.gemini import AIConfigurationError, create_gemini_client
from expense_pipeline.loading import load_claims, load_policy
from expense_pipeline.pipeline import process_claims, write_results

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_REQUESTS_PER_MINUTE = 12  # The free tier allows about 15; this leaves a margin.


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m expense_pipeline",
        description="Review expense claims and write the decisions to a CSV file.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--claims", type=Path, default=Path("claims.csv"))
    parser.add_argument("--documents", type=Path, default=Path("documents"))
    parser.add_argument("--policy", type=Path, default=Path("policy.yaml"))
    parser.add_argument("--output", type=Path, default=Path("results.csv"))
    parser.add_argument("--cache", type=Path, default=Path(".cache"), help="AI response cache")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--rpm", type=int, default=DEFAULT_REQUESTS_PER_MINUTE,
                        help="maximum AI requests per minute")
    arguments = parser.parse_args()
    if arguments.rpm < 1:
        parser.error("--rpm must be at least 1")
    return arguments


def main() -> int:
    arguments = parse_arguments()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    logging.getLogger("google_genai").setLevel(logging.WARNING)

    load_dotenv(Path(".env"))
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("GEMINI_API_KEY is not set. Copy .env.example to .env and add it.", file=sys.stderr)
        return 1

    client = create_gemini_client(api_key, arguments.model, arguments.rpm)
    try:
        results = process_claims(
            claims=load_claims(arguments.claims),
            documents_dir=arguments.documents,
            policy=load_policy(arguments.policy),
            analyzer=ClaimAnalyzer(client, arguments.cache),
        )
    except AIConfigurationError as error:
        print(f"Check GEMINI_API_KEY and --model: {error}", file=sys.stderr)
        return 1

    write_results(results, arguments.output)
    counts = Counter(result.decision for result in results)
    summary = ", ".join(f"{decision}: {count}" for decision, count in sorted(counts.items()))
    print(f"Saved {len(results)} results to {arguments.output} ({summary})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
