"""Check class-style UML actors, system boundaries, and use-case relations."""

import keyword
import re


DECLARATION = re.compile(r"class\s+([^\s(]+)\((Actor|System|UseCase)\):")
RELATION = re.compile(r"(参与|属于|包含|扩展)\s+(\S+)")
RELATIONS = {
    "参与": ("Actor", "UseCase"),
    "属于": ("UseCase", "System"),
    "包含": ("UseCase", "UseCase"),
    "扩展": ("UseCase", "UseCase"),
}


def uml_error(message, line):
    return SyntaxError(message, ("", line, 1, ""))


def validate_uml(text):
    declarations = {}
    source = None
    indentation = None
    for line, raw in enumerate(text.splitlines(), 1):
        statement = raw.strip()
        if not statement or statement.startswith("#"):
            continue
        if raw == raw.lstrip():
            declaration = DECLARATION.fullmatch(statement)
            if declaration is None:
                raise uml_error("expected class <name>(Actor|System|UseCase):", line)
            source, kind = declaration.groups()
            if not source.isidentifier() or keyword.iskeyword(source) or source in declarations:
                raise uml_error(f"invalid or duplicate UML name {source}", line)
            declarations[source] = kind, line, {}
            continue
        prefix = raw[:len(raw) - len(raw.lstrip())]
        if indentation is None:
            indentation = prefix
        if source is None or prefix != indentation or prefix.strip(" "):
            raise uml_error("indent UML class members consistently with spaces", line)
        if statement in {"...", "pass"}:
            continue
        relation = RELATION.fullmatch(statement)
        if relation is None:
            raise uml_error("expected 参与、属于、包含 or 扩展 followed by a UML name", line)
        verb, target = relation.groups()
        kind, _, edges = declarations[source]
        if RELATIONS[verb][0] != kind:
            raise uml_error(f"{verb} is not valid on {kind}", line)
        if (verb, target) in edges:
            raise uml_error(f"duplicate UML relationship {verb} {target}", line)
        edges[verb, target] = line

    if not declarations:
        raise uml_error("empty UML block", 1)
    for name, (kind, line, edges) in declarations.items():
        for (verb, target), location in edges.items():
            if target not in declarations:
                raise uml_error(f"unknown UML name {target}", location)
            if declarations[target][0] != RELATIONS[verb][1]:
                raise uml_error(f"{verb} requires {RELATIONS[verb][1]}, got {target}", location)
        if kind == "UseCase" and sum(verb == "属于" for verb, _ in edges) != 1:
            raise uml_error(f"use case {name} must belong to exactly one system", line)
