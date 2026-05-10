#!/usr/bin/env python3
"""
VOC scraper using pullpush.io (post discovery) + Reddit's public .json endpoint
(thread fetch). No auth needed. Throttles to stay under Reddit's ~20 req/min cap
on .json endpoints with browser User-Agent.

Usage:
    python3 scrape_voc.py <config.json>

Config format (JSON):
{
  "angle_slug": "indoor-peeing",
  "out_dir": "./voc/indoor-peeing",
  "min_score": 20,
  "min_comments": 5,
  "max_threads_per_query": 15,
  "throttle_sec": 4,
  "queries": [
    ["dogs", "dog suddenly peeing in the house"],
    ["Dogtraining", "potty regression"],
    ...
  ]
}
"""

import json
import os
import sys
import time
import re
import urllib.parse
import urllib.request
from pathlib import Path

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

AUTOMOD_PATTERNS = [
    re.compile(r"^All posts? (?:are )?required to be (?:manually )?approved", re.I),
    re.compile(r"automoderator", re.I),
    re.compile(r"thank you for posting to", re.I),
    re.compile(r"^Thank you for your post", re.I),
    re.compile(r"reddit killing 3rd party apps", re.I),
    re.compile(r"please respond to this comment", re.I),
    re.compile(r"please review (?:our|the) (?:rules|wiki|guide)", re.I),
    re.compile(r"in order to be reviewed you must", re.I),
    re.compile(r"^I am a bot", re.I),
    re.compile(r"This action was performed automatically", re.I),
    re.compile(r"contact the moderators", re.I),
]

def is_automod_or_boilerplate(body: str) -> bool:
    if not body or len(body) < 5:
        return True
    if body in ("[removed]", "[deleted]"):
        return True
    for pat in AUTOMOD_PATTERNS:
        if pat.search(body):
            return True
    return False

def http_get(url: str, retries: int = 3, throttle: int = 4) -> dict:
    """GET a URL with retries and throttle. Returns parsed JSON."""
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
                # Honor x-ratelimit-remaining if low
                remaining = resp.headers.get("x-ratelimit-remaining")
                if remaining is not None:
                    try:
                        if float(remaining) < 5:
                            print(f"    [rate-limit] remaining={remaining}, sleeping 60s", flush=True)
                            time.sleep(60)
                    except ValueError:
                        pass
                return json.loads(data)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = 60 * (attempt + 1)
                print(f"    [429] waiting {wait}s before retry {attempt+1}/{retries}", flush=True)
                time.sleep(wait)
                continue
            raise
        except Exception as e:
            print(f"    [error] {type(e).__name__}: {e}", flush=True)
            time.sleep(10)
    return {}

def search_pullpush(subreddit: str, query: str, min_score: int, min_comments: int, size: int) -> list:
    """Use pullpush.io to find candidate post IDs. Filtered for score and comment count."""
    q = urllib.parse.quote(query)
    sub = urllib.parse.quote(subreddit)
    url = f"https://api.pullpush.io/reddit/search/submission/?subreddit={sub}&q={q}&score=%3E{min_score}&num_comments=%3E{min_comments}&size={size}&sort=desc&sort_type=score"
    print(f"    pullpush search: r/{subreddit} :: '{query}'", flush=True)
    data = http_get(url, throttle=2)
    posts = data.get("data", []) if data else []
    # Dedupe by ID (pullpush sometimes returns duplicates)
    seen = set()
    uniq = []
    for p in posts:
        if p["id"] not in seen:
            seen.add(p["id"])
            uniq.append(p)
    print(f"      → {len(uniq)} unique candidates", flush=True)
    return uniq

def fetch_thread(post_id: str, throttle_sec: int) -> dict:
    """Fetch a full thread (post + comments) from Reddit's public .json endpoint."""
    url = f"https://www.reddit.com/comments/{post_id}.json?limit=500&depth=10"
    data = http_get(url)
    time.sleep(throttle_sec)
    return data

def parse_thread(raw: dict) -> dict:
    """Convert Reddit .json response into a clean dict: title, selftext, comments[]."""
    if not isinstance(raw, list) or len(raw) < 2:
        return None
    post = raw[0]["data"]["children"][0]["data"]

    def walk_comments(items):
        out = []
        for c in items:
            if c.get("kind") != "t1":
                continue
            body = c["data"].get("body", "")
            if is_automod_or_boilerplate(body):
                # Still walk replies even if parent is automod (rare but possible)
                replies_data = c["data"].get("replies")
                if isinstance(replies_data, dict):
                    out.extend(walk_comments(replies_data["data"]["children"]))
                continue
            entry = {"body": body, "score": c["data"].get("score", 0)}
            replies_data = c["data"].get("replies")
            if isinstance(replies_data, dict):
                child_out = walk_comments(replies_data["data"]["children"])
                if child_out:
                    entry["replies"] = child_out
            out.append(entry)
        return out

    comments = walk_comments(raw[1]["data"]["children"])

    return {
        "id": post["id"],
        "subreddit": post.get("subreddit", ""),
        "title": post["title"],
        "selftext": post.get("selftext", ""),
        "score": post.get("score", 0),
        "num_comments_reported": post.get("num_comments", 0),
        "comments": comments,
    }

def thread_to_markdown(t: dict) -> str:
    """Format one thread in the VOC markdown style."""
    lines = [f"# {t['title']}", ""]
    if t["selftext"] and not is_automod_or_boilerplate(t["selftext"]):
        lines.append(t["selftext"])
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
    if len(sys.argv) != 2:
        print("Usage: scrape_voc.py <config.json>")
        sys.exit(1)

    cfg = json.load(open(sys.argv[1]))
    out_dir = Path(cfg["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    threads_dir = out_dir / "threads"
    threads_dir.mkdir(exist_ok=True)

    log_path = out_dir / "scrape.log"
    progress_path = out_dir / "progress.txt"
    log = open(log_path, "w")
    def L(msg):
        print(msg, flush=True)
        log.write(msg + "\n")
        log.flush()

    L(f"=== VOC Scrape: {cfg['angle_slug']} ===")
    L(f"Started: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    L(f"Filters: min_score={cfg['min_score']}, min_comments={cfg['min_comments']}, max/query={cfg['max_threads_per_query']}, throttle={cfg['throttle_sec']}s")
    L(f"Total queries: {len(cfg['queries'])}")

    # Phase 1: discover post IDs via pullpush
    L("\n--- Phase 1: Discover post IDs via pullpush.io ---")
    all_candidates = {}  # id -> {subreddit, title, score, num_comments}
    for i, (sub, query) in enumerate(cfg["queries"], 1):
        L(f"\n[{i}/{len(cfg['queries'])}] r/{sub} :: '{query}'")
        try:
            posts = search_pullpush(sub, query, cfg["min_score"], cfg["min_comments"], cfg["max_threads_per_query"])
        except Exception as e:
            L(f"    ERROR: {e}")
            posts = []
        for p in posts:
            pid = p["id"]
            if pid not in all_candidates:
                all_candidates[pid] = {
                    "subreddit": p.get("subreddit", sub),
                    "title": p.get("title", ""),
                    "score": p.get("score", 0),
                    "num_comments": p.get("num_comments", 0),
                }
        progress_path.write_text(f"Phase 1 discovery: {i}/{len(cfg['queries'])} queries  |  {len(all_candidates)} unique posts found")
        time.sleep(2)  # gentle on pullpush

    L(f"\n=== Phase 1 done: {len(all_candidates)} unique posts to fetch ===")

    # Phase 2: fetch each thread in full from Reddit's .json
    L("\n--- Phase 2: Fetch full threads from Reddit .json ---")
    fetched = 0
    skipped = 0
    failed = 0
    threads_md = []  # list of (subreddit, markdown) for final assembly

    for i, (pid, meta) in enumerate(all_candidates.items(), 1):
        json_path = threads_dir / f"{pid}.json"
        if json_path.exists():
            L(f"[{i}/{len(all_candidates)}] {pid} :: skip (already fetched)")
            try:
                cached = json.load(open(json_path))
                threads_md.append((cached["subreddit"], thread_to_markdown(cached)))
                skipped += 1
            except Exception as e:
                L(f"    cached file unreadable: {e}, refetching")
                json_path.unlink()
            else:
                progress_path.write_text(f"Phase 2 fetch: {i}/{len(all_candidates)}  |  fetched: {fetched}  |  skipped: {skipped}  |  failed: {failed}")
                continue

        L(f"[{i}/{len(all_candidates)}] {pid} :: r/{meta['subreddit']} :: '{meta['title'][:60]}' (score={meta['score']}, n={meta['num_comments']})")
        try:
            raw = fetch_thread(pid, cfg["throttle_sec"])
            parsed = parse_thread(raw)
            if not parsed:
                L(f"    parse failed (empty/malformed)")
                failed += 1
                continue
            json.dump(parsed, open(json_path, "w"), indent=2)
            threads_md.append((parsed["subreddit"], thread_to_markdown(parsed)))
            fetched += 1
            L(f"    saved → {len(parsed['comments'])} top-level comments kept")
        except Exception as e:
            L(f"    ERROR: {type(e).__name__}: {e}")
            failed += 1

        progress_path.write_text(f"Phase 2 fetch: {i}/{len(all_candidates)}  |  fetched: {fetched}  |  skipped: {skipped}  |  failed: {failed}")

    L(f"\n=== Phase 2 done: {fetched} fetched, {skipped} cached, {failed} failed ===")

    # Phase 3: assemble Reddit section of the VOC file
    L("\n--- Phase 3: Assemble Reddit markdown ---")
    reddit_md_path = out_dir / "reddit_section.md"
    with open(reddit_md_path, "w") as f:
        for sub, md in threads_md:
            f.write(md)
            f.write("\n")
    line_count = sum(1 for _ in open(reddit_md_path))
    L(f"Reddit markdown written: {reddit_md_path} ({line_count} lines)")

    progress_path.write_text(f"DONE  |  threads: {len(threads_md)}  |  lines: {line_count}")
    L(f"\n=== ALL DONE: {time.strftime('%Y-%m-%d %H:%M:%S')} ===")
    log.close()

if __name__ == "__main__":
    main()
