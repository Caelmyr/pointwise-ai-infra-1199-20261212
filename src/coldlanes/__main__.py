"""Command-line entry point."""
import argparse
import json

from .demo import benchmark, fuzz, sample
from .http_api import serve
from .workbench import Workbench


def emit(value):
    print(json.dumps(value, ensure_ascii=False, sort_keys=True))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="coldlanes")
    parser.add_argument("--db", default=":memory:")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo")
    commands.add_parser("run")
    bench = commands.add_parser("bench")
    bench.add_argument("--pairs", type=int, default=1200)
    bench.add_argument("--runs", type=int, default=3)
    fuzz_parser = commands.add_parser("fuzz")
    fuzz_parser.add_argument("--pairs", type=int, default=60)
    fuzz_parser.add_argument("--rounds", type=int, default=12)
    fuzz_parser.add_argument("--seed", type=int, default=17)
    server = commands.add_parser("serve")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=24363)
    args = parser.parse_args(argv)
    if args.command in {"demo", "run"}:
        with Workbench(args.db) as workbench:
            emit(sample(workbench))
    elif args.command == "bench":
        emit(benchmark(args.pairs, args.runs))
    elif args.command == "fuzz":
        emit(fuzz(args.pairs, args.rounds, args.seed))
    elif args.command == "serve":
        workbench = Workbench(args.db)
        serve(workbench, args.host, args.port)


if __name__ == "__main__":
    main()

