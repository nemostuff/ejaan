"""Protect non-prose spans without shifting source offsets."""

import re
from bisect import bisect_right
from dataclasses import dataclass

_NEWLINE = re.compile(r"\r\n|\r|\n")
_FRONTMATTER = re.compile(r"(?P<marker>---|\+\+\+)[ \t]*(?:\r\n|\r|\n)")
_BLOCK_PREFIX = r"(?<![^\r\n])(?> {0,3}>[ \t]?)* {0,3}"
_FENCE = re.compile(
    rf"{_BLOCK_PREFIX}(?:(?:[-+*]|\d+[.)])[ \t]+)?"
    r"(?P<marker>`{3,}|~{3,})(?P<info>[^\r\n]*)"
)
_TABLE = (
    rf"{_BLOCK_PREFIX}\|?[ \t]*:?-{{3,}}:?(?:[ \t]*\|[ \t]*:?-{{3,}}:?)+"
    r"[ \t]*\|?[ \t]*(?=[\r\n]|\Z)"
)
_REFERENCE = (
    rf"{_BLOCK_PREFIX}\[(?!\^)[^\]\r\n]+\]:[ \t]*"
    r"(?:[^\s\r\n][^\r\n]*|(?:\r\n|\r|\n)[ \t]*[^\s\r\n][^\r\n]*)"
)
_LINK_REFERENCE = r"\]\[[^\]\r\n]*\]"
_LINK = r"\]\("
_BRACKET = r"\[(?:\\[^\r\n]|[^\[\]\\\r\n])+\](?!\(|\[[^\]\r\n]+\])"
_ENTITY = r"&(?:#[0-9]{1,7}|#x[0-9a-f]{1,6}|[a-z][a-z0-9]{1,31});"
_URL = r"(?<![\w/])(?:https?://|ftp://|www\.)[^\s<>`\"']+"
_EMAIL_LOCAL = r"[\w.!#$%&'*+/=?^_`{|}~-]"
_EMAIL = (
    rf"(?<!{_EMAIL_LOCAL})(?:{_EMAIL_LOCAL}+|\"(?:\\[^\r\n]|[^\"\\\r\n])+\")"
    r"@[\w-]+(?:\.[\w-]+)+"
)
_HTML = r"</?[A-Za-z][\w:-]*(?=[\s/>])(?:[^<>\"']|\"[^\"]*\"|'[^']*')*>"
_RAW_HTML = re.compile(r"<(script|style|pre|code|textarea)(?=[\s/>])", re.IGNORECASE)
_PATH = (
    r"(?<![\w./-])(?:[\w.-]+/)*[\w-]+(?:\.[\w-]+)*"
    r"\.(?:md|markdown|mdown|txt|py|js|json|toml|ya?ml|html|css|svg|png|jpe?g|pdf|tex)"
    r"(?![\w./-])"
)
_PLAIN = re.compile(rf"(?P<url>{_URL})|(?P<email>{_EMAIL})|(?P<path>{_PATH})", re.IGNORECASE)
_MARKDOWN = re.compile(
    rf"(?P<fence>{_FENCE.pattern})|(?P<table>{_TABLE})|(?P<reference>{_REFERENCE})"
    r"|(?P<comment><!--)|(?P<code>`+)"
    rf"|(?P<autolink><(?:{_URL}|{_EMAIL})>)|(?P<html>{_HTML})"
    rf"|(?P<ref>{_LINK_REFERENCE})|(?P<link>{_LINK})"
    rf"|(?P<bracket>{_BRACKET})|(?P<entity>{_ENTITY})"
    r"|(?P<tex_comment>(?<![^\r\n])[ \t]*%[^\r\n]*)"
    r"|(?P<environment>\\begin\{(?:verbatim\*?|lstlisting)\})"
    r"|(?P<math>\\\[|\\\(|(?<!\$)\$\$(?!\$)|(?<!\$)\$(?![\s$]))"
    r"|(?P<command>\\[A-Za-z]+)|(?P<escape>\\[!-/:-@\[-`{-~])"
    rf"|(?P<url>{_URL})|(?P<email>{_EMAIL})|(?P<path>{_PATH})",
    re.IGNORECASE,
)
_DIRECTIVE = re.compile(r"\s*ejaan[ \t]*:[ \t]*ignore[ \t]*=[ \t]*(.*?)[ \t]*\Z")
_DIRECTIVE_PREFIX = re.compile(r"\s*ejaan[ \t]*:")
_DIRECTIVE_ID = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
_TEX_ARGUMENTS = {"\\url": 1, "\\href": 2, "\\cite": 1, "\\ref": 1, "\\label": 1}
_CODE_BOUNDARY = re.compile(rf"(?:\r\n|\r(?!\n)|\n)[ \t]*(?=\r|\n)|{_FENCE.pattern}")
_BACKTICKS = re.compile(r"`+")
INDENTED_CODE = re.compile(r"(?> {0,3}>[ \t]?)*(?: {0,3}(?:[-+*]|\d+[.)])[ \t])?(?: {4}|\t)")
_INLINE_MATH = re.compile(r"(?:\\[^\r\n]|[^\\$\r\n])+?(?<!\s)\$(?![\d$])")
_MATH_CLOSERS = {
    opening: re.compile(r"(?<!\\)" + re.escape(closing))
    for opening, closing in (("$$", "$$"), (r"\[", r"\]"), (r"\(", r"\)"))
}
_CONTINUATION = re.compile(r"[ \t]*(?:(?:\r\n|\r|\n)[ \t]*)?")
_REFERENCE_TITLE = re.compile(
    r"(?:\r\n|\r|\n)[ \t]*(?:\"[^\"\r\n]*\"|'[^'\r\n]*'|\([^\r\n]*\))"
    r"[ \t]*(?=[\r\n]|\Z)"
)
_ANGLE_DESTINATION = re.compile(r"<(?:\\[^\r\n]|[^<>\\\r\n])*>")
_QUOTED_TITLE = {
    delimiter: re.compile(
        re.escape(delimiter) + rf"(?:\\[^\r\n]|[^{delimiter}\\\r\n])*" + re.escape(delimiter)
    )
    for delimiter in ('"', "'")
}


@dataclass(frozen=True)
class Directive:
    offset: int
    rules: tuple[str, ...]


@dataclass(frozen=True)
class Mask:
    text: str
    directives: tuple[Directive, ...] = ()


def _balanced(text: str, start: int, opening: str, closing: str) -> int | None:
    depth = 1
    escaped = False
    for index in range(start + 1, len(text)):
        char = text[index]
        if char in "\r\n":
            break
        if escaped:
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
            if not depth:
                return index + 1
    return None


def _link_end(text: str, start: int) -> int:
    end = _CONTINUATION.match(text, start).end()
    newline = _NEWLINE.search(text, end)
    limit = newline.start() if newline else len(text)
    if end < limit and text[end] == "<":
        angle = _ANGLE_DESTINATION.match(text, end, limit)
        if not angle:
            return limit
        end = angle.end()
    else:
        depth = 0
        while end < limit:
            char = text[end]
            if char == "\\" and end + 1 < limit:
                end += 2
                continue
            if char in " \t":
                if depth:
                    return limit
                break
            if char == "(":
                depth += 1
            elif char == ")":
                if not depth:
                    return end + 1
                depth -= 1
            end += 1
    title = _CONTINUATION.match(text, end).end()
    if title > end and title < len(text):
        newline = _NEWLINE.search(text, title)
        title_limit = newline.start() if newline else len(text)
        delimiter = text[title]
        if delimiter in _QUOTED_TITLE:
            quoted = _QUOTED_TITLE[delimiter].match(text, title, title_limit)
            if not quoted:
                return title_limit
            title = quoted.end()
        elif delimiter == "(":
            title_end = _balanced(text, title, "(", ")")
            if title_end is None:
                return limit
            title = title_end
    end = _CONTINUATION.match(text, title).end()
    return end + 1 if end < len(text) and text[end] == ")" else limit


def _trim_url(value: str) -> int:
    value = value.rstrip(".,;:!?…")
    for opening, closing in (("(", ")"), ("[", "]"), ("{", "}")):
        excess = value.count(closing) - value.count(opening)
        if excess > 0:
            tail = len(value) - len(value.rstrip(closing))
            value = value[: len(value) - min(excess, tail)]
    return len(value)


def _fence_end(text: str, start: int, opening: re.Match[str]) -> int:
    marker = opening["marker"]
    closer = re.compile(rf"{_BLOCK_PREFIX}{marker[0]}{{{len(marker)},}}[ \t]*(?=[\r\n]|\Z)")
    match = closer.search(text, start)
    return match.end() if match else len(text)


def _code_end(text: str, start: int, size: int) -> int | None:
    runs = _BACKTICKS.finditer(text, start)
    candidate = next((run for run in runs if len(run[0]) == size), None)
    if candidate and not _CODE_BOUNDARY.search(text, start, candidate.start()):
        return candidate.end()
    return None


def _math_end(text: str, start: int, opening: str) -> int | None:
    match = (
        _INLINE_MATH.match(text, start)
        if opening == "$"
        else _MATH_CLOSERS[opening].search(text, start)
    )
    return match.end() if match else None


def _directive(comment: str, offset: int) -> Directive | None:
    if not _DIRECTIVE_PREFIX.match(comment):
        return None
    match = _DIRECTIVE.fullmatch(comment)
    rules = tuple(part.strip() for part in match[1].split(",")) if match else ()
    if "\r" in comment or "\n" in comment or not all(map(_DIRECTIVE_ID.fullmatch, rules)):
        rules = ()
    return Directive(offset, rules)


def mask_text(text: str, *, markdown: bool = True) -> Mask:
    """Replace protected characters with NUL, retaining CR, LF and length."""
    output = list(text)
    directives: list[Directive] = []
    missing_math_closers: set[str] = set()
    line_starts = None

    def protect(start: int, end: int) -> None:
        output[start:end] = re.sub(r"[^\r\n]", "\0", text[start:end])

    def add_directive(start: int, body: str, *, closed: bool) -> None:
        nonlocal line_starts
        if directive := _directive(body, start):
            if line_starts is None:
                line_starts = [0, *(match.end() for match in _NEWLINE.finditer(text))]
            line_start = line_starts[bisect_right(line_starts, start) - 1]
            if not INDENTED_CODE.match(text, line_start):
                directives.append(directive if closed else Directive(start, ()))

    offset = 0
    pattern = _MARKDOWN if markdown else _PLAIN
    frontmatter = _FRONTMATTER.match(text) if markdown else None
    if frontmatter:
        marker = r"(?:---|\.\.\.)" if frontmatter["marker"] == "---" else r"\+\+\+"
        closing = re.compile(rf"(?<![^\r\n]){marker}[ \t]*(?=[\r\n]|\Z)")
        if end_marker := closing.search(text, frontmatter.end()):
            offset = end_marker.end()
            protect(0, offset)

    while match := pattern.search(text, offset):
        start, end = match.span()
        match match.lastgroup:
            case "fence":
                if match["marker"][0] == "`" and "`" in match["info"]:
                    marker_end = match.end("marker")
                    end = _code_end(text, marker_end, len(match["marker"]))
                    if end is None:
                        offset = marker_end
                        continue
                    start = match.start("marker")
                else:
                    end = _fence_end(text, end, match)
            case "comment":
                closing_offset = text.find("-->", end)
                if closing_offset == -1:
                    add_directive(start, text[end:], closed=False)
                    end = len(text)
                else:
                    add_directive(start, text[end:closing_offset], closed=True)
                    end = closing_offset + 3
            case "code":
                if (closing_offset := _code_end(text, end, end - start)) is None:
                    offset = end
                    continue
                end = closing_offset
            case "html":
                if raw := _RAW_HTML.match(match[0]):
                    if not match[0].endswith("/>"):
                        closer = re.compile(rf"</{raw[1]}[ \t]*>", re.IGNORECASE).search(text, end)
                        end = closer.end() if closer else len(text)
            case "link":
                end = _link_end(text, end)
            case "reference":
                if title := _REFERENCE_TITLE.match(text, end):
                    end = title.end()
            case "environment":
                closing_offset = text.find("\\end" + match[0][6:], end)
                end = closing_offset + len(match[0]) - 2 if closing_offset != -1 else len(text)
            case "math":
                opening = match[0]
                closing_offset = (
                    None if opening in missing_math_closers else _math_end(text, end, opening)
                )
                if closing_offset is None:
                    if opening != "$":
                        missing_math_closers.add(opening)
                    offset = end
                    continue
                end = closing_offset
            case "command":
                for _ in range(_TEX_ARGUMENTS.get(match[0], 0)):
                    if end == len(text) or text[end] != "{":
                        break
                    if (closing_offset := _balanced(text, end, "{", "}")) is None:
                        newline = _NEWLINE.search(text, end)
                        end = newline.start() if newline else len(text)
                        break
                    end = closing_offset
            case "url":
                end = start + _trim_url(match[0])
        protect(start, end)
        offset = end

    return Mask("".join(output), tuple(directives))
