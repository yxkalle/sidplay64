#!/usr/bin/env python3
"""Migrate sidplay64-reu .tas sources for 64tass v1.53+ / v1.60 compatibility."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

# 1. Unquoted .include / .binclude / .binary paths
DIRECTIVE_RE = re.compile(
    r"""^([ \t]*\.(?:include|binclude|binary))[ \t]+([^"\';\s,]+)(.*)$""",
    re.IGNORECASE,
)

# 2. Nested paths inside src/ that duplicated "src/" or lacked "../"
SRC_SUBPATH_RE = re.compile(
    r"""^([ \t]*\.(?:include|binclude|binary)[ \t]+")src/([^"]+".*)$""",
    re.IGNORECASE,
)
TIMEDATE_RE = re.compile(
    r"""^([ \t]*\.binary[ \t]+")timedate\.clk(".*)$""",
    re.IGNORECASE,
)

# 3. Unquoted .enc screen / .enc none
ENC_RE = re.compile(
    r"""^([ \t]*\.enc)[ \t]+(screen|none)\b(.*)$""",
    re.IGNORECASE,
)

# 4. Multi-char string literals in .byte (must be .text in modern 64tass)
BYTE_STR_RE = re.compile(
    r"""^([ \t]*)\.byte([ \t]+.*"[^"]{2,}".*)$""",
    re.IGNORECASE,
)

# 5. Leading-underscore U2 constants (64tass 1.52+ treats leading _ as local labels)
U2_CONST_RE = re.compile(
    r"""\b_(PUSH_CMD|DATA_ACC|ABORT|CLR_ERR|CMD_BUSY|ABORT_P|ERROR|STATE|STAT_AV|DATA_AV|STATE_IDLE|STATE_COMMAND_BUSY|STATE_DATA_LAST|STATE_DATA_MORE|FA_READ|FA_WRITE|FA_CREATE_NEW|FA_CREATE_ALWAYS|DA_READONLY|DA_HIDDEN|DA_SYSTEM|DA_VOLUME|DA_DIR|DA_ARCHIVE|DOS_CMD_[A-Z0-9_]+)\b"""
)


def transform_line(line: str, in_src_dir: bool) -> str:
    # Split code and trailing comment so comments are never altered
    comment_idx = -1
    in_quote = False
    for idx, ch in enumerate(line):
        if ch == '"':
            in_quote = not in_quote
        elif ch == ";" and not in_quote:
            comment_idx = idx
            break

    if comment_idx >= 0:
        code, tail = line[:comment_idx], line[comment_idx:]
    else:
        # Preserve trailing CR/LF in tail
        stripped = line.rstrip("\r\n")
        code, tail = stripped, line[len(stripped):]

    if not code.strip():
        return line

    code = DIRECTIVE_RE.sub(r'\1 "\2"\3', code, count=1)
    if in_src_dir:
        code = SRC_SUBPATH_RE.sub(r'\1\2', code, count=1)
        code = TIMEDATE_RE.sub(r'\1../timedate.clk\2', code, count=1)
    code = ENC_RE.sub(r'\1 "\2"\3', code, count=1)
    code = BYTE_STR_RE.sub(r'\1.text\2', code, count=1)
    code = U2_CONST_RE.sub(r'U2_\1', code)
    return code + tail


def process_text(text: str, in_src_dir: bool) -> tuple[str, list[tuple[int, str, str]]]:
    changes: list[tuple[int, str, str]] = []
    out_lines: list[str] = []

    for lineno, line in enumerate(text.splitlines(keepends=True), start=1):
        new_line = transform_line(line, in_src_dir=in_src_dir)
        if new_line != line:
            changes.append((lineno, line.rstrip("\r\n"), new_line.rstrip("\r\n")))
        out_lines.append(new_line)

    return "".join(out_lines), changes


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Update sidplay64-reu .tas files for modern 64tass (v1.53+ / v1.60)."
    )
    parser.add_argument(
        "root",
        nargs="?",
        default=".",
        type=Path,
        help="Repository root directory (default: current directory)",
    )
    parser.add_argument(
        "-n",
        "--dry-run",
        action="store_true",
        help="Preview changes without modifying files on disk",
    )
    args = parser.parse_args()

    root: Path = args.root.resolve()
    if not root.is_dir():
        print(f"Error: directory not found: {root}", file=sys.stderr)
        return 1

    tas_files = sorted(root.rglob("*.tas"))
    if not tas_files:
        print(f"No .tas files found under {root}")
        return 0

    total_files = 0
    total_edits = 0

    for path in tas_files:
        rel = path.relative_to(root)
        in_src_dir = len(rel.parts) > 1 and rel.parts[0].lower() == "src"
        text = path.read_bytes().decode("latin-1")
        updated, changes = process_text(text, in_src_dir=in_src_dir)
        if not changes:
            continue

        total_files += 1
        total_edits += len(changes)
        print(f"{rel.as_posix()} ({len(changes)}):")
        for lineno, old, new in changes:
            print(f"  L{lineno}: {old.strip()}  ->  {new.strip()}")

        if not args.dry_run:
            path.write_bytes(updated.encode("latin-1"))

    mode = "Would update" if args.dry_run else "Updated"
    print(f"\n{mode} {total_edits} line(s) across {total_files} file(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
