"""One reserved terminal section. Never include a note excerpt in errors."""

import re
from pathlib import Path

MARKER = "## Original Problem"
_CANDIDATE = re.compile(r"^[ \t>]*#+.*?original[ \t_-]*problem", re.I)
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_TOP = re.compile(r"^[ \t]*#{1,2}(?:[ \t]|$)")


def strip_private_sections(text: str, source: str | Path, *, staged: bool = False) -> str:
    """Return the public prefix. Reject private markers in already staged output."""
    if "original" not in text.lower():
        return text

    def reject(reason: str):
        raise ValueError(f"{Path(source).name}: {reason}")

    boundary = None
    fence = None
    marker_in_fence = False
    offset = 0
    for raw in text.splitlines(keepends=True):
        line = raw.rstrip("\r\n")
        opening = _FENCE.match(line)
        if fence:
            if fence.fullmatch(line):
                fence = None
                marker_in_fence = False
            elif _CANDIDATE.match(line):
                marker_in_fence = True
        elif opening and not (opening[1][0] == "`" and "`" in opening[2]):
            run = opening[1]
            fence = re.compile(r" {0,3}" + run[0] + "{" + str(len(run)) + r",}[ \t]*")
        elif _CANDIDATE.match(line):
            if staged:
                reject("private section reached staged Markdown")
            if line != MARKER or boundary is not None:
                reject("malformed or duplicate private section")
            boundary = offset
        elif boundary is not None and _TOP.match(line):
            reject("private section must be last")
        offset += len(raw)

    if marker_in_fence:
        reject("private marker inside an unclosed fence")
    return text if boundary is None else text[:boundary]
