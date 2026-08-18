"""byaml CLI — validate, convert, dump."""

from __future__ import annotations

import argparse
import sys

from .convert import from_evaluation, from_terraform
from .io import load
from .models import Graph
from .validate import validate


def _print_issues(ok: bool, issues) -> int:
    errors = 0
    for issue in issues:
        print(f"{issue.severity.upper():8s} {issue.path}: {issue.message}")
        if issue.severity == "error":
            errors += 1
    return 1 if errors or not ok and any(i.severity == "error" for i in issues) else 0


def cmd_validate(args) -> int:
    try:
        graph = load(args.path)
    except Exception as e:
        print(f"Error loading {args.path}: {e}", file=sys.stderr)
        return 1
    ok, issues = validate(graph, schema="v0.4")
    n_err = sum(1 for i in issues if i.severity == "error")
    n_warn = sum(1 for i in issues if i.severity == "warning")
    for issue in issues:
        print(f"{issue.severity.upper():8s} {issue.path}: {issue.message}")
    print(f"✔ valid" if ok else f"✘ invalid")
    print(f"  nodes={len(graph.nodes)} edges={len(graph.edges)} errors={n_err} warnings={n_warn}")
    return 0 if ok else 1


def cmd_convert(args) -> int:
    if args.terraform:
        graph = from_terraform(args.terraform, account=args.account)
    elif args.evaluation:
        import json

        findings = json.load(open(args.evaluation))
        graph = from_evaluation(
            findings,
            cost_map=args.cost_map and json.load(open(args.cost_map)),
            eval_id=args.eval_id,
            account=args.account,
        )
    else:
        print("Error: specify --terraform or --evaluation", file=sys.stderr)
        return 2

    import yaml

    data = graph.model_dump(by_alias=True, exclude_none=True)
    if args.output and args.output != "-":
        open(args.output, "w").write(yaml.safe_dump(data, sort_keys=False))
        print(f"→ {args.output}")
    else:
        sys.stdout.write(yaml.safe_dump(data, sort_keys=False))
    return 0


def cmd_dump(args) -> int:
    try:
        graph = load(args.path)
    except Exception as e:
        print(f"Error loading {args.path}: {e}", file=sys.stderr)
        return 1
    if args.json:
        import json

        sys.stdout.write(json.dumps(graph.model_dump(by_alias=True, exclude_none=True), indent=2))
    else:
        import yaml

        sys.stdout.write(yaml.safe_dump(graph.model_dump(by_alias=True, exclude_none=True), sort_keys=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="byaml", description="SOFE Architecture Graph v0.4")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_validate = sub.add_parser("validate", help="validate a .byaml file")
    p_validate.add_argument("path")
    p_validate.set_defaults(fn=cmd_validate)

    p_convert = sub.add_parser("convert", help="convert IaC/evaluation → graph")
    p_convert.add_argument("--terraform", help="path to terraform plan JSON")
    p_convert.add_argument("--evaluation", help="path to SOFE findings JSON")
    p_convert.add_argument("--cost-map", dest="cost_map", help="JSON cost map {resource_id: monthly}")
    p_convert.add_argument("--eval-id", dest="eval_id", help="evaluation id")
    p_convert.add_argument("--account", help="aws account id")
    p_convert.add_argument("-o", "--output", help="output file (default stdout)")
    p_convert.set_defaults(fn=cmd_convert)

    p_dump = sub.add_parser("dump", help="dump a .byaml file")
    p_dump.add_argument("path")
    p_dump.add_argument("--json", action="store_true")
    p_dump.set_defaults(fn=cmd_dump)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
