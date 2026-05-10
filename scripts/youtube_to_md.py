#!/usr/bin/env python3
"""
Convert yt-dlp .info.json files into VOC markdown format.
Reads all *.info.json in a folder, emits one markdown file per video, and a combined section file.

Usage: python3 youtube_to_md.py <folder> <output_md>
"""
import json
import sys
import re
from pathlib import Path

def is_garbage(body: str) -> bool:
    if not body or len(body) < 5:
        return True
    # Filter common YouTube spam/garbage
    spam_patterns = [
        r"^\W+$",  # only emoji/punctuation
        r"^(first|second|third|early|🔥+)\s*$",
        r"check (?:out )?my (?:channel|profile)",
        r"subscribe to my",
        r"link in (?:my )?bio",
    ]
    for p in spam_patterns:
        if re.search(p, body, re.I):
            return True
    return False

def convert(folder: Path, out_path: Path):
    files = sorted(folder.glob("*.info.json"))
    print(f"Found {len(files)} info.json files")

    with open(out_path, "w") as f:
        for fp in files:
            data = json.load(open(fp))
            title = data.get("title", "")
            channel = data.get("uploader", "")
            comments = data.get("comments", [])

            f.write(f"# {title}\n\n")
            f.write(f"_Channel: {channel} | Comments scraped: {len(comments)}_\n\n")
            f.write("---\n\n")

            kept = 0
            for c in comments:
                body = (c.get("text") or "").strip()
                if is_garbage(body):
                    continue
                f.write(body)
                f.write("\n\n---\n\n")
                kept += 1

            print(f"  {fp.name}: {len(comments)} total → {kept} kept")

    print(f"\nWrote: {out_path}")

if __name__ == "__main__":
    convert(Path(sys.argv[1]), Path(sys.argv[2]))
