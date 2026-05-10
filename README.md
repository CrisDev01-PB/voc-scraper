# VOC Scraper

Build raw Voice-of-Customer (VOC) markdown files from Reddit, Quora, Amazon, and YouTube. One file per market angle. Verbatim quotes only — no summaries, no labels.

These files are the raw input for avatar work. Avatar synthesis happens in a separate step against this file.

---

## What you get

Five small Python scripts, each does one job:

| Script | Source | What it does |
|---|---|---|
| `scripts/scrape_voc.py` | Reddit | Discovers post IDs via pullpush.io, then fetches full threads from Reddit's public `.json`. No auth. |
| `scripts/run_bdfr_batch.sh` | Reddit | Alternative path: runs [BDFR](https://github.com/Serene-Arc/bulk-downloader-for-reddit) on a list of `(subreddit, query)` jobs. Heavier, more reliable for big pulls. |
| `scripts/quora_scrape.py` | Quora | Headless Chromium (Playwright) to bypass Cloudflare. Takes URLs, returns markdown. |
| `scripts/amazon_scrape.py` | Amazon | Headless Chromium. Scrapes top reviews from product detail pages. |
| `scripts/youtube_to_md.py` | YouTube | Converts `yt-dlp` `.info.json` files (with `--write-comments`) into VOC markdown. |
| `scripts/filter_relevance.py` | Any Reddit dump | Filters scraped threads by title-regex relevance, drops dead/off-topic threads. |

---

## Setup

Tested on macOS with Python 3.11+.

```bash
git clone <this-repo> voc-scraper
cd voc-scraper

python3 -m venv venv
source venv/bin/activate

pip install -r requirements.txt
playwright install chromium
```

That's it. No API keys. No accounts.

---

## Quick start — run the included example

The `examples/indoor-peeing/` folder is a complete working setup. Use it to verify everything works.

```bash
source venv/bin/activate

# Reddit (uses pullpush.io + Reddit .json — no BDFR needed)
python3 scripts/scrape_voc.py examples/indoor-peeing/config.json

# Quora (uses Playwright)
python3 scripts/quora_scrape.py \
  examples/indoor-peeing/quora_urls.json \
  examples/indoor-peeing/quora_section.md

# Amazon (uses Playwright)
python3 scripts/amazon_scrape.py \
  examples/indoor-peeing/amazon_urls.json \
  examples/indoor-peeing/amazon_section.md

# Filter Reddit threads by relevance
python3 scripts/filter_relevance.py \
  voc/indoor-peeing \
  examples/indoor-peeing/relevance_patterns.txt
```

Outputs go into `voc/indoor-peeing/` (created automatically).

---

## How to run a new angle

1. **Pick the angle.** A specific felt problem in a specific market. "Dog separation anxiety" is good. "Dogs" is too broad.

2. **Build a `config.json`** for the Reddit pull. Copy `examples/indoor-peeing/config.json` and edit:
   - `angle_slug` — short slug, e.g. `separation-anxiety`
   - `out_dir` — where outputs go
   - `queries` — list of `[subreddit, query]` pairs. Aim for 30–80 pairs across 5–12 subreddits.
   - `min_score`, `min_comments` — filters to skip low-engagement posts
   - `throttle_sec` — Reddit `.json` rate limit is ~20 req/min, 4s is safe

3. **Run the scraper:**
   ```bash
   python3 scripts/scrape_voc.py path/to/your/config.json
   ```

4. **(Optional) Filter by relevance.** Reddit search returns noise. Drop a regex file (one pattern per line) and run `filter_relevance.py` to keep only on-topic titles.

5. **Add Quora / Amazon / YouTube.** Manually collect URLs, run the matching script.

6. **Combine.** Concatenate `reddit_section_filtered.md`, `quora_section.md`, `amazon_section.md`, `youtube_section.md` into one VOC file.

---

## VOC markdown format

All scripts emit the same shape, so the combined file stays consistent:

```markdown
# Post or question title

Optional body text from the OP / asker.

---

First top-level comment / answer.

---

Reply to that comment.

---

Second top-level comment.

---

# Next post title
...
```

Posts separated by `---`. Titles as `#`. Verbatim only. No tags, no scoring, no labels.

---

## Two paths for Reddit (pick one)

**Path A: `scrape_voc.py` (recommended for most cases)**
- Uses pullpush.io for post discovery + Reddit's public `.json` endpoint for thread fetch
- No auth, no BDFR install
- Handles rate limits + automod filtering
- Single Python command per angle

**Path B: `run_bdfr_batch.sh` (heavier pulls)**
- Uses BDFR (`pip install bdfr`)
- Harder throttle (90s/job) for big pulls
- Outputs JSON files BDFR-style, then run `filter_relevance.py` to assemble markdown
- Needs Reddit OAuth for >100 threads (see [BDFR docs](https://github.com/Serene-Arc/bulk-downloader-for-reddit))

Most users want Path A.

---

## YouTube workflow

YouTube comments aren't scraped directly here — use `yt-dlp` to dump comments to JSON, then convert:

```bash
# Dump video + comments
yt-dlp --write-info-json --write-comments \
  --skip-download \
  -o "voc/your-angle/youtube/%(id)s.%(ext)s" \
  "https://www.youtube.com/watch?v=VIDEO_ID"

# Convert all .info.json files to one markdown
python3 scripts/youtube_to_md.py \
  voc/your-angle/youtube \
  voc/your-angle/youtube_section.md
```

---

## Notes on rate limits and bans

- Reddit `.json`: ~20 req/min unauth. The scripts throttle to ~15/min.
- pullpush.io: gentle, ~2s between requests is plenty.
- Quora: Cloudflare challenge. Playwright with a real browser UA gets through. Throttle 5s/page.
- Amazon: aggressive anti-bot. Detail pages (`/dp/ASIN`) work without login; `/product-reviews/` pages don't.
- All scripts log to stdout. Long runs go in the background — check `progress.txt` in the output dir.

---

## License

MIT. Use it however.
