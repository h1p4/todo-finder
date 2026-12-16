#!/usr/bin/env python3
"""todo-finder: list TODO, FIXME, HACK and similar comment tags in a codebase.

Pure standard library, Python 3.8+.
"""

import argparse
import csv
import fnmatch
import io
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from typing import Iterable, Iterator, List, Optional, Sequence

__version__ = "1.0.0"

DEFAULT_TAGS = ("TODO", "FIXME", "HACK", "XXX", "BUG", "NOTE")

DEFAULT_EXCLUDED_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "venv", ".venv", "env",
    "__pycache__", ".mypy_cache", ".pytest_cache", ".tox", "dist",
    "build", ".idea", ".vscode", "target", ".next", "coverage",
}

# Comment markers that may precede a tag. Matching requires one of these to
# appear before the tag on the line, so identifiers like "todo_list" in code
# are not reported.
COMMENT_MARKERS = r"(?:#|//|/\*|\*|--|;|<!--|%|\"\"\"|''')"

BINARY_SNIFF_BYTES = 4096


@dataclass
class Item:
    path: str
    line: int
    tag: str
    author: Optional[str]
    text: str


def build_pattern(tags: Sequence[str], ignore_case: bool = False) -> "re.Pattern[str]":
    """Build the regex used to detect tags inside comments.

    Matches forms such as ``# TODO: x``, ``// FIXME(alice) x``, ``/* HACK x``.
    """
    if not tags:
        raise ValueError("at least one tag is required")
    alternatives = "|".join(re.escape(t) for t in sorted(set(tags), key=len, reverse=True))
    regex = (
        COMMENT_MARKERS
        + r".*?\b(?P<tag>" + alternatives + r")\b"
        + r"(?:\((?P<author>[^)]*)\))?"
        + r"\s*[:\-]?\s*(?P<text>.*)$"
    )
    flags = re.IGNORECASE if ignore_case else 0
    return re.compile(regex, flags)


def is_binary(path: str) -> bool:
    try:
        with open(path, "rb") as fh:
            chunk = fh.read(BINARY_SNIFF_BYTES)
    except OSError:
        return True
    return b"\x00" in chunk


def clean_text(text: str) -> str:
    """Strip trailing comment closers and whitespace."""
    text = text.strip()
    for closer in ("*/", "-->", '"""', "'''"):
        if text.endswith(closer):
            text = text[: -len(closer)].rstrip()
    return text


def scan_file(path: str, pattern: "re.Pattern[str]", display_path: Optional[str] = None) -> List[Item]:
    """Return the tagged items found in a single file."""
    items: List[Item] = []
    shown = display_path or path
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for lineno, line in enumerate(fh, start=1):
                match = pattern.search(line.rstrip("\n"))
                if not match:
                    continue
                author = match.group("author")
                items.append(
                    Item(
                        path=shown,
                        line=lineno,
                        tag=match.group("tag").upper(),
                        author=author.strip() if author and author.strip() else None,
                        text=clean_text(match.group("text")),
                    )
                )
    except OSError as exc:
        print(f"warning: cannot read {shown}: {exc}", file=sys.stderr)
    return items


def iter_files(
    root: str,
    excluded_dirs: Iterable[str] = DEFAULT_EXCLUDED_DIRS,
    exclude_globs: Sequence[str] = (),
    include_globs: Sequence[str] = (),
) -> Iterator[str]:
    """Yield text file paths under *root* honouring the filters."""
    excluded = set(excluded_dirs)
    if os.path.isfile(root):
        yield root
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in excluded)
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(name, g) for g in exclude_globs):
                continue
            if include_globs and not any(
                fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(name, g) for g in include_globs
            ):
                continue
            if is_binary(full):
                continue
            yield full


def find_todos(
    paths: Sequence[str],
    tags: Sequence[str] = DEFAULT_TAGS,
    ignore_case: bool = False,
    exclude_globs: Sequence[str] = (),
    include_globs: Sequence[str] = (),
    excluded_dirs: Iterable[str] = DEFAULT_EXCLUDED_DIRS,
) -> List[Item]:
    pattern = build_pattern(tags, ignore_case)
    results: List[Item] = []
    for root in paths:
        if not os.path.exists(root):
            raise FileNotFoundError(f"path does not exist: {root}")
        base = root if os.path.isdir(root) else os.path.dirname(root) or "."
        for f in iter_files(root, excluded_dirs, exclude_globs, include_globs):
            shown = os.path.relpath(f, base).replace(os.sep, "/")
            if len(paths) > 1:
                shown = os.path.join(root, shown).replace(os.sep, "/")
            results.extend(scan_file(f, pattern, shown))
    return results


def format_text(items: Sequence[Item], group: bool = False) -> str:
    if not items:
        return "No tags found."
    lines: List[str] = []
    if group:
        by_tag = {}
        for it in items:
            by_tag.setdefault(it.tag, []).append(it)
        for tag in sorted(by_tag):
            lines.append(f"== {tag} ({len(by_tag[tag])}) ==")
            for it in by_tag[tag]:
                who = f" [{it.author}]" if it.author else ""
                lines.append(f"  {it.path}:{it.line}{who} {it.text}")
            lines.append("")
    else:
        for it in items:
            who = f"({it.author})" if it.author else ""
            lines.append(f"{it.path}:{it.line}: {it.tag}{who}: {it.text}")
        lines.append("")
    lines.append(summary_line(items))
    return "\n".join(lines)


def summary_line(items: Sequence[Item]) -> str:
    counts = {}
    for it in items:
        counts[it.tag] = counts.get(it.tag, 0) + 1
    parts = ", ".join(f"{t}: {counts[t]}" for t in sorted(counts))
    return f"Total: {len(items)} ({parts})"


def format_json(items: Sequence[Item]) -> str:
    return json.dumps([asdict(i) for i in items], indent=2, ensure_ascii=False)


def format_csv(items: Sequence[Item]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["path", "line", "tag", "author", "text"])
    for it in items:
        writer.writerow([it.path, it.line, it.tag, it.author or "", it.text])
    return buf.getvalue()


def format_markdown(items: Sequence[Item]) -> str:
    if not items:
        return "No tags found.\n"
    out = ["| Archivo | Línea | Etiqueta | Autor | Texto |", "|---|---|---|---|---|"]
    for it in items:
        text = it.text.replace("|", "\\|")
        out.append(f"| `{it.path}` | {it.line} | {it.tag} | {it.author or ''} | {text} |")
    out.append("")
    out.append(summary_line(items))
    return "\n".join(out) + "\n"


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="todo_finder",
        description="List TODO/FIXME/HACK style comment tags in a codebase.",
    )
    parser.add_argument("paths", nargs="*", default=["."], help="files or directories to scan (default: .)")
    parser.add_argument(
        "-t", "--tags",
        help="comma separated tags to search (default: %s)" % ",".join(DEFAULT_TAGS),
    )
    parser.add_argument("-i", "--ignore-case", action="store_true", help="match tags case-insensitively")
    parser.add_argument("-e", "--exclude", action="append", default=[], metavar="GLOB",
                        help="glob of files to exclude (repeatable)")
    parser.add_argument("--include", action="append", default=[], metavar="GLOB",
                        help="only scan files matching this glob (repeatable)")
    parser.add_argument("--exclude-dir", action="append", default=[], metavar="NAME",
                        help="extra directory name to skip (repeatable)")
    parser.add_argument("-a", "--author", help="only show items whose author matches (case-insensitive)")
    parser.add_argument("-f", "--format", choices=("text", "json", "csv", "markdown"), default="text",
                        help="output format (default: text)")
    parser.add_argument("-g", "--group", action="store_true", help="group text output by tag")
    parser.add_argument("-o", "--output", help="write the report to this file instead of stdout")
    parser.add_argument("--fail-on", metavar="TAGS",
                        help="exit with code 1 if any of these comma separated tags is found (useful in CI)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser.parse_args(argv)


def split_tags(value: Optional[str]) -> List[str]:
    if not value:
        return []
    return [t.strip() for t in value.split(",") if t.strip()]


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    tags = split_tags(args.tags) or list(DEFAULT_TAGS)
    try:
        items = find_todos(
            args.paths,
            tags=tags,
            ignore_case=args.ignore_case,
            exclude_globs=args.exclude,
            include_globs=args.include,
            excluded_dirs=DEFAULT_EXCLUDED_DIRS | set(args.exclude_dir),
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.author:
        wanted = args.author.lower()
        items = [i for i in items if i.author and wanted in i.author.lower()]

    if args.format == "json":
        report = format_json(items)
    elif args.format == "csv":
        report = format_csv(items)
    elif args.format == "markdown":
        report = format_markdown(items)
    else:
        report = format_text(items, group=args.group)

    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8", newline="") as fh:
                fh.write(report if report.endswith("\n") else report + "\n")
        except OSError as exc:
            print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
            return 2
        print(f"Report written to {args.output} ({len(items)} items)")
    else:
        print(report.rstrip("\n"))

    fail_tags = {t.upper() for t in split_tags(args.fail_on)}
    if fail_tags and any(i.tag in fail_tags for i in items):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
