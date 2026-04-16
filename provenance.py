import os
import re
from dataclasses import dataclass
from typing import Any

try:
    from tree_sitter import Node, Tree
except ModuleNotFoundError:  # pragma: no cover - fallback for helper-only tests
    Node = Tree = Any


_LINE_DIRECTIVE_REGEX = re.compile(
    r'^\s*#\s*(?:line\s+)?(?P<line>\d+)\s+"(?P<path>[^"]+)"(?:\s+\d+)*\s*$'
)


@dataclass(frozen=True)
class SourceOrigin:
    unit: str
    header: str
    line: int


@dataclass(frozen=True)
class PreprocessedUnit:
    unit: str
    tree: Tree
    source: str
    output: str
    origin_by_row: list[SourceOrigin | None]

    def origin_for_row(self, row: int) -> SourceOrigin | None:
        if row < 0 or row >= len(self.origin_by_row):
            return None

        return self.origin_by_row[row]

    def origin_for_node(self, node: Node) -> SourceOrigin | None:
        return self.origin_for_row(node.start_point.row)


def _normalize_header_path(path: str, *, sdl_root: str) -> str:
    sdl_root_abs = os.path.abspath(sdl_root)

    candidates = [path]
    if not os.path.isabs(path):
        candidates.insert(0, os.path.join(sdl_root, path))

    for candidate in candidates:
        candidate_abs = os.path.abspath(candidate)

        try:
            if os.path.commonpath([sdl_root_abs, candidate_abs]) != sdl_root_abs:
                continue
        except ValueError:
            continue

        return os.path.relpath(candidate_abs, sdl_root_abs).replace("\\", "/")

    return path.replace("\\", "/")


def strip_line_directives(
    *,
    unit: str,
    input_path: str,
    sdl_root: str,
    source: str,
) -> tuple[str, list[SourceOrigin | None]]:
    current_header = _normalize_header_path(input_path, sdl_root=sdl_root)
    current_line = 1

    stripped_lines = []
    origin_by_row = []

    for line in source.splitlines(keepends=True):
        match = _LINE_DIRECTIVE_REGEX.match(line)
        if match:
            current_header = _normalize_header_path(
                match.group("path"), sdl_root=sdl_root
            )
            current_line = int(match.group("line"))
            continue

        stripped_lines.append(line)
        origin_by_row.append(
            SourceOrigin(unit=unit, header=current_header, line=current_line)
        )
        current_line += 1

    return "".join(stripped_lines), origin_by_row
