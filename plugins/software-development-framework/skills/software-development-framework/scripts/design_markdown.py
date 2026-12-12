"""Read design sections and validate fenced language blocks in one pass."""

from dataclasses import dataclass
from difflib import get_close_matches
import re

from design_pseudocode import validate_pseudocode
from design_sql import validate_sql, validate_sql_like
from design_ui import validate_ui
from design_uml import validate_uml


HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.+)$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*?)\s*$")


def markdown_parts(text):
    opener = None
    for number, line in enumerate(text.splitlines(), 1):
        fence = FENCE.match(line)
        if opener is None:
            if fence:
                delimiter, info = fence.groups()
                opener = delimiter, info.split(), number
                body = []
            else:
                yield number, None, line
        elif (fence and fence[1][0] == opener[0][0]
              and len(fence[1]) >= len(opener[0]) and not fence[2].strip()):
            _, info_words, start = opener
            yield start, info_words, "\n".join(body)
            opener = None
        else:
            body.append(line)
    if opener:
        raise SyntaxError("unclosed Markdown code fence", ("", opener[2], 1, ""))


def validate_fragment(language, content, dialect=None, filename="<source>"):
    if language in {"python", "python3", "py"}:
        compile(content, filename, "exec", dont_inherit=True)
    elif language in {"sql", "sql-like"}:
        checker = validate_sql if language == "sql" else validate_sql_like
        checker(content, dialect)
    elif language == "uml":
        validate_uml(content)
    elif language == "ui":
        validate_ui(content)
    else:
        raise ValueError(f"unsupported fragment: {language}")


def validate_fence(info, content):
    """Return whether a non-pseudocode fence counts as a design block."""
    language = info[0].lower() if info else ""
    if language in {"sql", "sql-like"} and len(info) > 2:
        raise SyntaxError("expected at most one SQL dialect in the code fence")
    if language in {"ui", "uml", "sql", "sql-like", "python", "python3", "py"}:
        dialect = info[1].lower() if len(info) == 2 else None
        validate_fragment(language, content, dialect)
        return language not in {"python", "python3", "py"}
    if language and get_close_matches(language, ["pseudocode"], cutoff=0.85):
        raise SyntaxError("use the pseudocode fence label", ("", 0, 1, ""))
    return False


@dataclass
class DesignPart:
    start: int
    info: list[str] | None
    content: str
    cases: dict[str, int] | None = None
    behavior: bool = False


def design_parts(text):
    """Parse pseudocode once. Other fences are checked only for a full syntax review."""
    for start, info, content in markdown_parts(text):
        part = DesignPart(start, info, content)
        if info and info[0].lower() == "pseudocode":
            try:
                part.cases, part.behavior = validate_pseudocode(content)
            except SyntaxError as error:
                raise SyntaxError(error.msg, ("", start + (error.lineno or 1), 1, "")) from error
        yield part


def design_index(parts):
    sections = []
    cases = set()
    for part in parts:
        if part.info is None:
            if heading := HEADING.match(part.content):
                sections.append((heading[1], [part.content]))
            elif sections:
                sections[-1][1].append(part.content)
        elif part.cases:
            cases.update(part.cases)
    return sections, cases


def validate_markdown(parts, *, require_tests=False, require_behavior=False):
    cases = set()
    has_behavior = has_design = False
    for part in parts:
        if part.info is None:
            continue
        if part.cases is not None:
            has_design = True
            has_behavior |= part.behavior
            for name, line in part.cases.items():
                if name in cases:
                    raise SyntaxError(f"duplicate test {name}", ("", part.start + line, 1, ""))
                cases.add(name)
            continue
        try:
            has_design |= validate_fence(part.info, part.content)
        except SyntaxError as error:
            line = part.start + (1 if error.lineno is None else error.lineno)
            raise SyntaxError(error.msg, ("", line, 1, "")) from error
    if not has_design:
        raise SyntaxError("no pseudocode, ui, uml, or SQL code fence found")
    if require_tests and not cases:
        raise SyntaxError("design needs at least one pseudocode test case")
    if require_behavior and not has_behavior:
        raise SyntaxError("design needs behavior in a pseudocode fence")
