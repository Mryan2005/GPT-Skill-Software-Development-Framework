"""Validate the Framework's low-code HTML layout notation."""

from dataclasses import dataclass
from html import escape
from html.parser import HTMLParser
import re


VOID = {"br", "hr", "img", "input"}
TAGS = VOID | {
    "a", "article", "aside", "button", "div", "fieldset", "footer", "form",
    "h1", "h2", "h3", "header", "label", "legend", "li", "main", "nav",
    "ol", "option", "p", "section", "select", "span", "strong", "table",
    "tbody", "td", "textarea", "th", "thead", "tr", "ul",
}
OFFSETS = {"data-top", "data-right", "data-bottom", "data-left"}
HANDLER = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*")
LENGTH = re.compile(r"(?:0|(?:\d+(?:\.\d+)?|\.\d+)(?:px|em|rem|%|vw|vh|ch))")
TAG_ALIASES = {
    "页面": "main",
    "区域": "section",
    "容器": "div",
    "表单": "form",
    "标签": "label",
    "输入框": "input",
    "按钮": "button",
    "文本": "p",
    "列表": "ul",
    "列表项": "li",
}
ATTRIBUTE_ALIASES = {
    "标识": "id",
    "类名": "class",
    "名称": "name",
    "类型": "type",
    "对应控件": "for",
    "传输到的位置": "action",
    "提交方式": "method",
    "布局": "data-layout",
    "排列": "data-stack",
    "间距": "data-gap",
    "顶部": "data-top",
    "右侧": "data-right",
    "底部": "data-bottom",
    "左侧": "data-left",
}
VALUE_ALIASES = {
    "data-layout": {"正常流": "flow", "相对": "relative", "绝对": "absolute"},
    "data-stack": {"横向": "row", "纵向": "column"},
    "type": {"文本": "text", "搜索": "search", "提交": "submit", "按钮": "button"},
}
ASSOCIATED_EVENTS = {"form": "submit", "button": "click"}
TAG_TOKEN = re.compile(
    r'<!--[\s\S]*?-->|(?P<prefix></?)(?P<name>[^\W\d][\w:-]*)'
    r'''(?P<tail>(?:"[^"]*"|'[^']*'|[^<>"'])*)>'''
)
TAG_TAIL_PART = re.compile(r'''"[^"]*"|'[^']*'|[^"']+''')
COORDINATES = (
    rf"(?P<mode>相对|绝对)\s*x\s*为\s*(?P<x>-?{LENGTH.pattern})"
    rf"\s*[，,]\s*(?:(?P=mode)\s*)?y\s*为\s*(?P<y>-?{LENGTH.pattern})"
)
POSITION_PHRASE = re.compile(rf"(?<!\S)位于\s*{COORDINATES}\s*(?:的)?地方(?=\s|/|$)")
POSITION_VALUE = re.compile(COORDINATES)
ACTION_ATTRIBUTES = {
    "提交时调用": "data-on-submit",
    "点击时调用": "data-on-click",
    "输入时调用": "data-on-input",
    "改变时调用": "data-on-change",
    "按键时调用": "data-on-keydown",
    "聚焦时调用": "data-on-focus",
    "失焦时调用": "data-on-blur",
    "传输到": "action",
    "提交方式": "method",
}
EVENT_ATTRIBUTES = {value for value in ACTION_ATTRIBUTES.values() if value.startswith("data-on-")}
NATURAL_ATTRIBUTE = re.compile(
    r"(?<![^\s，,])(?:在(?=\s*(?:正常流|相对|绝对|\[))|(?:绑定(?:的)?样式|"
    + "|".join(ACTION_ATTRIBUTES)
    + r")(?=\s|[，,]|$))"
)
NATIVE_ATTRIBUTE = re.compile(r"(?<!\S)(?:[^\W\d][\w:-]*\s*=|/\s*$)")


def position_attributes(match):
    layout = VALUE_ALIASES["data-layout"][match["mode"]]
    return [("data-layout", layout), ("data-left", match["x"]), ("data-top", match["y"])]


def render_attributes(attributes, original):
    rendered = " ".join(f'{name}="{escape(value, quote=True)}"' for name, value in attributes)
    return rendered + "\n" * original.count("\n")


def natural_attributes(name, value):
    if name == "在":
        if value.startswith("["):
            raise SyntaxError("write the position directly without brackets, such as 在相对 x为1px，y为1px")
        if value in VALUE_ALIASES["data-layout"]:
            return [("data-layout", VALUE_ALIASES["data-layout"][value])]
        coordinates = POSITION_VALUE.fullmatch(value)
        if coordinates:
            return position_attributes(coordinates)
        raise SyntaxError("position must be 正常流、相对、绝对 or 相对/绝对 x为<长度>，y为<长度>")
    if name in {"绑定样式", "绑定的样式"}:
        if not value:
            raise SyntaxError("绑定样式 requires one or more CSS class names")
        return [("class", " ".join(value.split()))]
    if len(value.split()) != 1:
        raise SyntaxError(f"{name} needs one event reference, address, or method")
    return [(ACTION_ATTRIBUTES[name], value)]


def expand_position_phrases(part):
    part = POSITION_PHRASE.sub(
        lambda phrase: render_attributes(position_attributes(phrase), phrase.group()), part
    )
    if re.search(r"(?<!\S)位于", part):
        raise SyntaxError("expected 位于相对x为<长度>，相对y为<长度>地方 or the same form with 绝对")
    return part


def expand_ui_phrases(part):
    clauses = list(NATURAL_ATTRIBUTE.finditer(part))
    if not clauses:
        return expand_position_phrases(part)
    output = [expand_position_phrases(part[:clauses[0].start()])]
    for index, clause in enumerate(clauses):
        next_clause = clauses[index + 1] if index + 1 < len(clauses) else None
        tail = part[clause.end():next_clause.start() if next_clause else len(part)]
        native = NATIVE_ATTRIBUTE.search(tail)
        value = tail[:native.start()].strip() if native else tail.strip()
        if next_clause and not native:
            value = value.rstrip("，,").rstrip()
        original = clause.group() + (tail[:native.start()] if native else tail)
        output.append(render_attributes(natural_attributes(clause.group(), value), original))
        output.append(" ")
        if native:
            output.append(expand_position_phrases(tail[native.start():]))
    return "".join(output)


@dataclass
class Element:
    tag: str
    layout: str
    line: int


class UiParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.elements = []
        self.ids = set()
        self.has_elements = False

    def error(self, message, line=None):
        raise SyntaxError(message, ("", line or self.getpos()[0], 1, ""))

    def handle_starttag(self, tag, attrs):
        if tag not in TAGS:
            self.error(f"unsupported UI tag <{tag}>")
        values, placeholders = self.normalize_attributes(tag, attrs)
        self.check_form(tag, values, placeholders)
        layout = self.check_layout(values)
        self.check_attributes(values, placeholders, layout)
        if "id" in values:
            self.register_id(tag, values["id"] or "")
        self.has_elements = True
        if tag not in VOID:
            self.elements.append(Element(tag, layout, self.getpos()[0]))

    def normalize_attributes(self, tag, attrs):
        values = {}
        placeholders = set()
        for name, value in attrs:
            is_placeholder = name in {"关联的函数", "传输到的位置"} and value == ""
            if name == "关联的函数":
                event = ASSOCIATED_EVENTS.get(tag)
                if not event:
                    self.error("关联的函数 is supported on <form> and <button>")
                name = f"data-on-{event}"
            else:
                name = ATTRIBUTE_ALIASES.get(name, name)
            if not name.isascii():
                self.error(f"unsupported UI attribute {name}")
            if name in values:
                self.error(f"duplicate attribute {name} on <{tag}>")
            values[name] = VALUE_ALIASES.get(name, {}).get(value, value)
            if is_placeholder:
                placeholders.add(name)
        return values, placeholders

    def check_form(self, tag, values, placeholders):
        if "action" in values and (
            tag != "form" or ("action" not in placeholders and not (values["action"] or "").strip())
        ):
            self.error("action requires a non-empty destination on <form>")
        if "method" in values and (
            tag != "form" or (values["method"] or "").lower() not in {"get", "post", "dialog"}
        ):
            self.error("method must be get, post, or dialog on <form>")

    def check_layout(self, values):
        layout = values.get("data-layout", "flow")
        if layout not in {"flow", "relative", "absolute"}:
            self.error("data-layout must be flow, relative, or absolute")
        if layout == "absolute" and not any(item.layout in {"relative", "absolute"} for item in self.elements):
            self.error("absolute layout requires a positioned ancestor in the same UI block")

        if "data-stack" in values and values["data-stack"] not in {"row", "column"}:
            self.error("data-stack must be row or column")
        if "data-gap" in values:
            if "data-stack" not in values:
                self.error("data-gap requires data-stack")
            if not LENGTH.fullmatch(values["data-gap"] or ""):
                self.error("data-gap must be a non-negative length, such as 8px")

        return layout

    def check_attributes(self, values, placeholders, layout):
        for name, value in values.items():
            if name in OFFSETS:
                if layout == "flow":
                    self.error(f"{name} requires relative or absolute layout")
                if not LENGTH.fullmatch((value or "").removeprefix("-")):
                    self.error(f"{name} must be a length, such as 8px or -1rem")
            elif name.startswith("data-on-"):
                if name not in EVENT_ATTRIBUTES or (name not in placeholders and not HANDLER.fullmatch(value or "")):
                    self.error(f"{name} requires a supported event and a behavior reference")
            elif name == "style" or name.startswith("on"):
                self.error(f"use layout attributes, project classes, or a behavior reference instead of {name}")

    def register_id(self, tag, identifier):
        if not identifier or any(char.isspace() for char in identifier):
            self.error(f"id must be non-empty and contain no spaces on <{tag}>")
        if identifier in self.ids:
            self.error(f"duplicate UI id {identifier}")
        self.ids.add(identifier)

    def handle_startendtag(self, tag, attrs):
        if tag not in VOID:
            self.error(f"<{tag}> needs a closing tag")
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if not self.elements or self.elements[-1].tag != tag:
            self.error(f"unexpected closing tag </{tag}>")
        self.elements.pop()

    def handle_data(self, data):
        if "<" in data:
            self.error("unexpected '<' in UI text; use &lt; or a complete tag")

    def handle_decl(self, decl):
        self.error("UI blocks contain HTML fragments; omit declarations")

    def handle_pi(self, data):
        self.error("UI blocks do not support processing instructions")


def validate_ui(text):
    def normalize_tag(match):
        name = match["name"]
        if name is None:
            return match.group()
        if not name.isascii() and name not in TAG_ALIASES:
            line = text.count("\n", 0, match.start()) + 1
            raise SyntaxError(f"unsupported UI tag <{name}>", ("", line, 1, ""))

        parts = []
        for part in TAG_TAIL_PART.findall(match["tail"]):
            if part.startswith(('"', "'")):
                parts.append(part)
                continue
            try:
                parts.append(expand_ui_phrases(part))
            except SyntaxError as error:
                line = text.count("\n", 0, match.start()) + 1
                raise SyntaxError(error.msg, ("", line, 1, "")) from error
        return f"{match['prefix']}{TAG_ALIASES.get(name, name)}{''.join(parts)}>"

    parser = UiParser()
    parser.feed(TAG_TOKEN.sub(normalize_tag, text))
    parser.close()
    if parser.elements:
        item = parser.elements[-1]
        parser.error(f"unclosed UI tag <{item.tag}>", item.line)
    if not parser.has_elements:
        parser.error("UI block needs at least one element", 1)
