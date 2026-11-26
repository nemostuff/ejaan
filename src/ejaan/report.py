import json
import re
from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import InitVar, dataclass, field
from typing import TypedDict

from .rules import Finding, FindingSeverity

_NEWLINE = re.compile(r"\r\n|\r|\n")
_CONTROL = re.compile(
    r"[\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069\ud800-\udfff]"
)


def terminal_text(value: str) -> str:
    return _CONTROL.sub("?", value).replace("##[", "##?")


class FindingRow(TypedDict):
    rule: str
    severity: FindingSeverity
    message: str
    line: int
    column: int
    end_line: int
    end_column: int
    start: int
    end: int
    fixable: bool


@dataclass
class FileReport:
    path: str
    text: InitVar[str]
    findings: list[Finding]
    _starts: list[int] = field(init=False, repr=False)

    def __post_init__(self, text: str) -> None:
        self._starts = (
            [0, *(match.end() for match in _NEWLINE.finditer(text))] if self.findings else []
        )

    def _position(self, offset: int) -> tuple[int, int]:
        line = bisect_right(self._starts, offset)
        return line, offset - self._starts[line - 1] + 1

    def rows(self) -> Iterator[FindingRow]:
        for finding in self.findings:
            line, column = self._position(finding.start)
            end_line, end_column = self._position(finding.end)
            yield {
                "rule": finding.rule,
                "severity": finding.severity,
                "message": finding.message,
                "line": line,
                "column": column,
                "end_line": end_line,
                "end_column": end_column,
                "start": finding.start,
                "end": finding.end,
                "fixable": finding.replacement is not None,
            }


def _github_escape(value: str, *, property_value: bool = False) -> str:
    value = value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if property_value:
        value = value.replace(":", "%3A").replace(",", "%2C")
    return terminal_text(value)


def render(reports: list[FileReport], format_name: str, *, color: bool = False) -> str:
    summary = {"files": len(reports), "error": 0, "warn": 0, "fixable": 0}
    for report in reports:
        for finding in report.findings:
            summary[finding.severity] += 1
            summary["fixable"] += finding.replacement is not None

    if format_name == "json":
        return json.dumps(
            {
                "version": 1,
                "files": [
                    {"path": report.path, "findings": list(report.rows())} for report in reports
                ],
                "summary": summary,
            },
            indent=2,
        ).replace("##[", r"##\u005b")

    lines = []
    for report in reports:
        for row in report.rows():
            severity = row["severity"]
            message = row["message"]
            if format_name == "github":
                level = "warning" if severity == "warn" else "error"
                path = _github_escape(report.path, property_value=True)
                lines.append(
                    f"::{level} file={path},line={row['line']},col={row['column']},"
                    f"endLine={row['end_line']},endColumn={row['end_column']},"
                    f"title=ejaan/{row['rule']}::{_github_escape(message)}"
                )
            else:
                path = terminal_text(report.path)
                if path.lstrip().startswith("::"):
                    path = "./" + path
                item = terminal_text(
                    f"{path}:{row['line']}:{row['column']}  {severity}  {row['rule']}  {message}"
                )
                if color:
                    ansi = "31" if severity == "error" else "33"
                    item = f"\x1b[{ansi}m{item}\x1b[0m"
                lines.append(item)

    if format_name == "text":
        errors, warnings, fixable = summary["error"], summary["warn"], summary["fixable"]
        lines.append(
            f"{errors + warnings} masalah ({errors} error, {warnings} warn) "
            f"dalam {summary['files']} berkas."
        )
        if fixable:
            lines.append(f"{fixable} temuan dapat diperbaiki dengan ejaan --fix.")
    return "\n".join(lines)
