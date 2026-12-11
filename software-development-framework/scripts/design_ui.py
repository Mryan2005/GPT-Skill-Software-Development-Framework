"""Validate the Framework's low-code HTML layout notation."""

from dataclasses import dataclass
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
EVENTS = {"click", "submit", "input", "change", "keydown", "focus", "blur"}
HANDLER = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*")
LENGTH = re.compile(r"(?:0|(?:\d+(?:\.\d+)?|\.\d+)(?:px|em|rem|%|vw|vh|ch))")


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
        values = dict(attrs)
        if len(values) != len(attrs):
            self.error(f"duplicate attribute on <{tag}>")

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

        for name, value in values.items():
            if name in OFFSETS:
                if layout == "flow":
                    self.error(f"{name} requires relative or absolute layout")
                if not LENGTH.fullmatch((value or "").removeprefix("-")):
                    self.error(f"{name} must be a length, such as 8px or -1rem")
            elif name.startswith("data-on-"):
                event = name[8:]
                if event not in EVENTS or not HANDLER.fullmatch(value or ""):
                    self.error(f"{name} requires a supported event and a behavior reference")
            elif name == "style" or name.startswith("on"):
                self.error(f"use layout attributes, project classes, or a behavior reference instead of {name}")

        if "id" in values:
            identifier = values["id"] or ""
            if not identifier or any(char.isspace() for char in identifier):
                self.error(f"id must be non-empty and contain no spaces on <{tag}>")
            if identifier in self.ids:
                self.error(f"duplicate UI id {identifier}")
            self.ids.add(identifier)

        self.has_elements = True
        if tag not in VOID:
            self.elements.append(Element(tag, layout, self.getpos()[0]))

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
    parser = UiParser()
    parser.feed(text)
    parser.close()
    if parser.elements:
        item = parser.elements[-1]
        parser.error(f"unclosed UI tag <{item.tag}>", item.line)
    if not parser.has_elements:
        parser.error("UI block needs at least one element", 1)
