"""Keep the parser CLI, independent syntax checks and save receipts in sync."""

FORMATS = ("markdown", "pseudocode", "python", "sql", "sql-like", "ui", "uml")
DETAIL_CHECKS = {"format": "markdown", "dialect": None, "require_tests": True, "require_behavior": True}
NATIVE_CHECKS = {"format": "native", "dialect": None, "require_tests": False, "require_behavior": False}


def add_syntax_options(cli, *, allow_native=False):
    cli.add_argument("--format", choices=(*FORMATS, "native") if allow_native else FORMATS, default="markdown")
    cli.add_argument("--dialect", help="SQL dialect for --format sql or sql-like")
    cli.add_argument("--require-tests", action="store_true", help="require a pseudocode acceptance case")
    cli.add_argument("--require-behavior", action="store_true", help="require behavior in pseudocode")


def syntax_checks(cli, args):
    if args.dialect and args.format not in {"sql", "sql-like"}:
        cli.error("--dialect applies to --format sql or sql-like")
    if args.format not in {"markdown", "pseudocode"}:
        if args.require_tests:
            cli.error("--require-tests applies to --format markdown or pseudocode")
        if args.require_behavior:
            cli.error("--require-behavior applies to --format markdown or pseudocode")
    return {
        "format": args.format,
        "dialect": args.dialect.lower() if args.dialect else None,
        "require_tests": args.require_tests,
        "require_behavior": args.require_behavior,
    }


def parser_arguments(checks):
    args = ["--format", checks["format"]]
    if checks["dialect"]:
        args.extend(["--dialect", checks["dialect"]])
    if checks["require_tests"]:
        args.append("--require-tests")
    if checks["require_behavior"]:
        args.append("--require-behavior")
    return args
