#!/usr/bin/env python3
"""Check Framework pseudocode, Python source, and SQL without executing them."""

import argparse
import sys

from design_markdown import design_parts, validate_fragment, validate_markdown
from design_pseudocode import validate_pseudocode
from review_io import read_source
from syntax_options import add_syntax_options, syntax_checks


def validate(content, checks, filename):
    if not content.strip():
        raise SyntaxError("empty input")
    language = checks["format"]
    if language == "markdown":
        validate_markdown(design_parts(content), require_tests=checks["require_tests"],
                          require_behavior=checks["require_behavior"])
    elif language == "pseudocode":
        cases, has_behavior = validate_pseudocode(content)
        if checks["require_behavior"] and not has_behavior:
            raise SyntaxError("design needs behavior in pseudocode")
        if checks["require_tests"] and not cases:
            raise SyntaxError("design needs at least one pseudocode test case")
    else:
        validate_fragment(language, content, checks["dialect"], filename)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_syntax_options(parser)
    parser.add_argument("file", help="path or - for standard input")
    args = parser.parse_args()
    checks = syntax_checks(parser, args)
    try:
        validate(read_source(args.file).decode("utf-8-sig"), checks, args.file)
    except SyntaxError as error:
        print(f"{args.file}:{error.lineno or 1}: {error.msg}", file=sys.stderr)
        return 1
    except (OSError, UnicodeError) as error:
        print(f"{args.file}: {error}", file=sys.stderr)
        return 1
    print(f"{args.file}: syntax OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
