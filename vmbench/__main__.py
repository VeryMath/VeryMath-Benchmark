import argparse
from pathlib import Path

from .protocol import prepare
from .sources import fetch_sources
from .suite import read_suite, suite_id


def main():
    cli = argparse.ArgumentParser(description="VeryMath paired Skill evaluation")
    commands = cli.add_subparsers(required=True, dest="cmd")
    commands.add_parser("validate")
    fetch = commands.add_parser("fetch")
    fetch.add_argument("--repos", type=Path, default=Path(".work/repos"))
    make = commands.add_parser("prepare")
    make.add_argument("--repos", type=Path, required=True)
    make.add_argument("--plan", type=Path, required=True)
    make.add_argument("--seed", type=int, default=20261227)
    for name in ("run", "score"):
        parser = commands.add_parser(name)
        parser.add_argument("--plan", type=Path, required=True)
        parser.add_argument("--run", type=Path, required=True)
        if name == "score":
            parser.add_argument("--out", type=Path, required=True)
            continue
        engine = parser.add_mutually_exclusive_group(required=True)
        engine.add_argument("--mlx", type=Path)
        engine.add_argument("--url", help="Chat completions API base URL. This sends the public prompts.")
        parser.add_argument("--model", required=True)
        parser.add_argument("--revision", required=True)
        parser.add_argument("--arms", nargs="+", choices=["none","target","auto45","auto52"],
                            default=["none","target","auto45","auto52"])
        parser.add_argument("--max-tokens", type=int, default=384)
        parser.add_argument("--order-seed", type=int, default=104729)
        parser.add_argument("--timeout", type=int, default=180)
    args = cli.parse_args()
    if args.cmd == "fetch":
        fetch_sources(args.repos)
    elif args.cmd == "validate":
        cases = read_suite()
        print(len(cases), "tasks", suite_id(cases))
    elif args.cmd == "prepare":
        prepare(args.repos, args.plan, args.seed)
    elif args.cmd == "run":
        from .engines import HTTPEngine, MLXEngine
        from .runner import run

        if args.mlx:
            backend = MLXEngine(args.mlx, args.model, args.revision)
        else:
            backend = HTTPEngine(args.url, args.model, args.revision, args.timeout)
        run(args.plan, args.run, backend, args.arms, args.max_tokens, args.order_seed)
    elif args.cmd == "score":
        from .report import score
        score(args.plan, args.run, args.out)


if __name__ == "__main__":
    main()
