#!/usr/bin/env python3
"""
Filter scraped threads for topical relevance to a given angle.
Keeps only threads where the TITLE matches at least one relevance pattern.
[deleted by user] / [removed] titles are dropped.

Usage:
    python3 filter_relevance.py <angle_dir> <regex_file>

regex_file is a plain text file with one regex pattern per line.
"""

import json
import re
import sys
import os
from pathlib import Path

def is_dead_title(title: str) -> bool:
    return any(marker in title for marker in [
        "[deleted by user]", "[removed]", "[deleted]"
    ])

def thread_to_markdown(t: dict) -> str:
    lines = [f"# {t['title']}", ""]
    selftext = t.get("selftext", "")
    if selftext and selftext not in ("[removed]", "[deleted]"):
        lines.append(selftext)
        lines.append("")
    lines.append("---")
    lines.append("")

    def emit_comments(items):
        for c in items:
            lines.append(c["body"])
            lines.append("")
            lines.append("---")
            lines.append("")
            if "replies" in c:
                emit_comments(c["replies"])

    emit_comments(t["comments"])
    return "\n".join(lines)

def main():
    if len(sys.argv) != 3:
        print("Usage: filter_relevance.py <angle_dir> <regex_file>")
        sys.exit(1)

    angle_dir = Path(sys.argv[1])
    threads_dir = angle_dir / "threads"
    regex_path = sys.argv[2]

    patterns = []
    with open(regex_path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            patterns.append(re.compile(line, re.IGNORECASE))

    print(f"Loaded {len(patterns)} relevance patterns")
    print(f"Scanning {threads_dir}")

    kept = []
    dropped_dead = 0
    dropped_off_topic = 0

    files = sorted(threads_dir.glob("*.json"))
    for fp in files:
        try:
            t = json.load(open(fp))
        except Exception:
            continue
        title = t.get("title", "")
        if is_dead_title(title):
            dropped_dead += 1
            continue
        if any(p.search(title) for p in patterns):
            kept.append(t)
        else:
            dropped_off_topic += 1

    print(f"\nResult:")
    print(f"  Total threads scanned: {len(files)}")
    print(f"  Kept (title relevant): {len(kept)}")
    print(f"  Dropped (dead title): {dropped_dead}")
    print(f"  Dropped (off-topic title): {dropped_off_topic}")

    out_path = angle_dir / "reddit_section_filtered.md"
    with open(out_path, "w") as f:
        for t in kept:
            f.write(thread_to_markdown(t))
            f.write("\n")

    line_count = sum(1 for _ in open(out_path))
    print(f"\nFiltered markdown: {out_path} ({line_count} lines)")

if __name__ == "__main__":
    main()
