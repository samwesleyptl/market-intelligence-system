#!/usr/bin/env python3
"""End-to-end pipeline: collect -> process -> analyze."""

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def run(cmd: list[str]) -> int:
    print(f"\n>>> {' '.join(cmd)}")
    return subprocess.call(cmd)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run full market intelligence pipeline")
    parser.add_argument(
        "--use-sample",
        action="store_true",
        help="Use synthetic sample dataset instead of live scraping",
    )
    parser.add_argument(
        "--no-fallback",
        action="store_true",
        help="Disable fallback to sample data if live scrape is insufficient",
    )
    args = parser.parse_args()

    python = sys.executable
    scripts = Path(__file__).parent

    collect_cmd = [python, str(scripts / "collect_data.py")]
    if args.use_sample:
        collect_cmd.append("--use-sample")
    elif args.no_fallback:
        collect_cmd.append("--no-fallback")

    steps = [
        collect_cmd,
        [python, str(scripts / "process_data.py")],
        [python, str(scripts / "run_analysis.py")],
    ]

    for step in steps:
        rc = run(step)
        if rc != 0:
            print(f"Pipeline failed at: {' '.join(step)}")
            return rc

    print("\nPipeline completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
