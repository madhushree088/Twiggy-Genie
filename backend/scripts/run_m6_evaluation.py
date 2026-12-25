"""Run the existing 25-intent M6 suite against the isolated local API."""
import argparse
import json
import os
from pathlib import Path

import httpx

from scripts.evaluate_agent import evaluate_intents
from src.agent.graph import _safe_exception_message


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--report-path", required=True)
    parser.add_argument("--delay-seconds", type=float, default=2.0)
    args = parser.parse_args()
    if args.delay_seconds < 0:
        parser.error("--delay-seconds must be zero or greater")

    data_dir = Path(__file__).resolve().parents[1] / "data"
    intents = json.loads((data_dir / "intents.json").read_text(encoding="utf-8"))[:25]
    if len(intents) != 25:
        raise SystemExit("The M6 evaluation requires at least 25 intents.")
    if not os.getenv("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY is not configured; live M6 evaluation cannot run.")

    timeout = httpx.Timeout(connect=8.0, read=180.0, write=15.0, pool=8.0)
    limits = httpx.Limits(max_connections=4, max_keepalive_connections=2)
    with httpx.Client(timeout=timeout, limits=limits) as client:
        report = evaluate_intents(
            intents,
            client,
            args.base_url,
            progress=lambda line: print(line, flush=True),
            delay_seconds=args.delay_seconds,
        )

    Path(args.report_path).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        key: report[key]
        for key in (
            "evaluation_complete", "overall_success", "sample_intents",
            "successful_intents", "failed_intents", "rate_limit_errors",
            "rate_limit_retry_after_seconds", "non_rate_limit_failures",
        )
    }, indent=2), flush=True)
    return 0 if report["evaluation_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
