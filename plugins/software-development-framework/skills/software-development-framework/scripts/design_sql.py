"""Parse native SQL and the Framework's small Chinese SQL notation."""

import re


IDENTIFIER = r"[^\W\d]\w*"
TABLE = rf"{IDENTIFIER}(?:\.{IDENTIFIER})*"
COLUMNS = rf"{IDENTIFIER}(?:\s*[,、，]\s*{IDENTIFIER})*"
QUOTED_SQL = re.compile(r"'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|`(?:``|[^`])*`")
ACTIONS = {
    "级联": "CASCADE",
    "限制": "RESTRICT",
    "置空": "SET NULL",
    "设为默认": "SET DEFAULT",
    "不执行动作": "NO ACTION",
}
ACTION = re.compile(r"(删除时|更新时)\s+(" + "|".join(ACTIONS) + r")(?:\s+|$)")
INLINE_SQL = re.compile(r"^(SQL|类SQL)(?:\[([\w-]+)\])?\s+(.+)$")


def syntax_error(message, line=1):
    return SyntaxError(message, ("", line, 1, ""))


def validate_sql(text, dialect=None, *, single=False):
    if not text.strip():
        raise syntax_error("empty SQL block")
    try:
        import sqlglot
        from sqlglot import exp
        from sqlglot.errors import ErrorLevel, ParseError, TokenError
    except ImportError as error:
        raise syntax_error("SQL checking requires sqlglot; install scripts/requirements-sql.txt") from error

    try:
        statements = sqlglot.parse(text, read=dialect, error_level=ErrorLevel.RAISE)
    except ParseError as error:
        detail = error.errors[0] if error.errors else {}
        raise syntax_error(detail.get("description") or str(error), detail.get("line") or 1) from error
    except (TokenError, ValueError) as error:
        raise syntax_error(str(error)) from error

    parsed = [statement for statement in statements if statement is not None]
    if not parsed:
        raise syntax_error("SQL block contains no statement")
    if single and len(parsed) != 1:
        raise syntax_error("a SQL-like line must describe exactly one statement")
    for statement in parsed:
        fallback = statement.find(exp.Command)
        if fallback is not None:
            line = fallback.meta.get("line") or statement.meta.get("line") or 1
            raise syntax_error("unsupported SQL statement: parser could not validate it", line)
        for update in statement.find_all(exp.Update):
            if not update.expressions:
                raise syntax_error("UPDATE requires SET assignments")
        for insert in statement.find_all(exp.Insert):
            if not insert.expression and not insert.args.get("default"):
                raise syntax_error("INSERT requires values, a query, or DEFAULT VALUES")


def split_condition(text):
    masked = QUOTED_SQL.sub(lambda match: "x" * len(match[0]), text)
    separator = re.search(r"\s+条件\s+", masked)
    if not separator:
        return text.strip(), ""
    before = text[:separator.start()].strip()
    condition = text[separator.end():].strip()
    if not before or not condition:
        raise syntax_error("条件 needs a clause on both sides")
    return before, f" WHERE {condition}"


def column_names(names):
    return re.sub(r"\s*[,、，]\s*", ", ", names)


def translate_statement(line, dialect):
    if line.startswith("从 "):
        match = re.fullmatch(rf"从\s+({TABLE})\s+查询\s+(.+)", line)
        if match:
            table, tail = match.groups()
            columns, condition = split_condition(tail)
            return f"SELECT {columns} FROM {table}{condition}"
    if line.startswith("向 "):
        match = re.fullmatch(rf"向\s+({TABLE})\s+插入\s+\(({COLUMNS})\)\s+值\s+(\(.+\))", line)
        if match:
            table, columns, values = match.groups()
            return f"INSERT INTO {table} ({column_names(columns)}) VALUES {values}"
    if line.startswith("更新 "):
        match = re.fullmatch(rf"更新\s+({TABLE})\s+设置\s+(.+)", line)
        if match:
            table, tail = match.groups()
            assignments, condition = split_condition(tail)
            return f"UPDATE {table} SET {assignments}{condition}"
    if line.startswith("删除 "):
        match = re.fullmatch(rf"删除\s+({TABLE})\s+(条件\s+.+|全部)", line)
        if match:
            table, tail = match.groups()
            return f"DELETE FROM {table}" if tail == "全部" else f"DELETE FROM {table} WHERE {tail[2:].strip()}"
    if line.startswith("建表 "):
        match = re.fullmatch(rf"建表\s+({TABLE})\s+(\(.+\))", line)
        if match:
            table, definition = match.groups()
            return f"CREATE TABLE {table} {definition}"
    if line.startswith("为 "):
        match = re.fullmatch(
            rf"为\s+({TABLE})\s+添加外键\s+\(({COLUMNS})\)\s+"
            rf"引用\s+({TABLE})\s+\(({COLUMNS})\)(?:\s+(.*))?",
            line,
        )
        if match:
            if dialect == "sqlite":
                raise syntax_error("SQLite foreign keys must be declared in CREATE TABLE")
            table, columns, parent, parent_columns, actions = match.groups()
            sql = (
                f"ALTER TABLE {table} ADD FOREIGN KEY ({column_names(columns)}) "
                f"REFERENCES {parent} ({column_names(parent_columns)})"
            )
            actions = actions or ""
            seen = set()
            while actions:
                action = ACTION.match(actions)
                if not action or action[1] in seen:
                    raise syntax_error("expected one action per 删除时 or 更新时 clause")
                event, behavior = action.groups()
                seen.add(event)
                sql += f" ON {'DELETE' if event == '删除时' else 'UPDATE'} {ACTIONS[behavior]}"
                actions = actions[action.end():]
            return sql
    raise syntax_error("expected a SQL-like 查询、插入、更新、删除、建表 or 添加外键 statement")


def validate_sql_like(text, dialect=None):
    statements = 0
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith(("#", "--")):
            continue
        line = line.removesuffix("。").removesuffix(";").strip()
        try:
            statement = translate_statement(line, dialect)
            validate_sql(statement, dialect, single=True)
        except SyntaxError as error:
            raise syntax_error(error.msg, number) from error
        statements += 1
    if not statements:
        raise syntax_error("empty SQL-like block")


def check_inline_sql(body):
    if not re.match(r"^(?:SQL|类SQL)(?:\[|\s|$)", body):
        return False
    match = INLINE_SQL.fullmatch(body)
    if not match:
        raise syntax_error("expected SQL[dialect] or 类SQL[dialect] followed by a statement")
    notation, dialect, statement = match.groups()
    if notation == "SQL":
        validate_sql(statement, dialect)
    else:
        validate_sql_like(statement, dialect)
    return True
