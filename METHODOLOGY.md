# VOC Scraper — Methodology

The scripts are the engine. This is the manual.

A good VOC file makes the avatar work feel obvious. A bad one — too narrow, too off-topic, too clean — makes it feel like you're guessing. The difference is in the angle, the keyword list, the source mix, and the relevance filter. Not the scraper.

---

## What "good" looks like

One markdown file per angle. Reddit + Quora + Amazon + YouTube. Verbatim only. ~3,000–7,000 lines for a deep angle. Posts separated by `---`. Titles as `#`. No tags, no scores, no labels.

Source mix that holds up across most angles:

| Source | Share of total lines | Why |
|---|---|---|
| Reddit | 60–80% | Highest signal-to-noise. Real long-form posts, threaded replies, raw voice. |
| Quora | 10–20% | Catches the senior / less-online demographic. More cause-explaining ("WHY does my dog…?"). |
| Amazon | 5–10% | Buyer voice. The exact words people use after they've spent money. |
| YouTube | 5–10% | The ones who don't post on Reddit but type a desperate comment under a help video. |

Reddit always anchors. The others fill in voices Reddit misses.

---

## Phase 1 — Pick the angle

Has to be a specific felt problem in a specific market.

**Good:**
- "Fireworks/storm noise fear in dogs"
- "Separation anxiety in dogs left alone during the workday"
- "Cat-on-cat aggression in multi-cat households"
- "Senior dog cognitive decline / dementia"

**Too broad — refuse to start:**
- "Dogs"
- "Pet anxiety"
- "Cat behavior"

If the angle has geography-specific vocabulary ("Bonfire Night" UK, "NYE fireworks" US), capture that now so the keyword list reflects it.

---

## Phase 2 — Find the right subreddits

You want 5–12 subreddits per angle. Mix:

- **One or two big general subs** — `r/dogs`, `r/cats`, `r/Parenting`. High volume, broad voice.
- **Two or three niche subs** — `r/Dogtraining`, `r/reactivedogs`, `r/puppy101`. Narrower problem framing.
- **One Q&A sub** — `r/AskVet`, `r/AskDocs`. Triage voice, medical confusion.
- **One support sub if it exists** — `r/dogswithanxiety`, `r/petloss`. Highest emotional density.

How to find them:

1. Search Reddit directly for the literal angle name. Sort Top, time = All Time. Note which subs the top posts live in.
2. Pick one of those top posts, scroll comments, look for "x-posted from r/whatever" or "you should ask in r/whatever."
3. Search Google: `site:reddit.com "[angle phrase]"` — turns up subs you'd miss.
4. Trim to 5–12. More than 12 dilutes the pull. Fewer than 5 misses voices.

---

## Phase 3 — Build the keyword list

Per subreddit, write 5–10 search queries. Total ~30–80 across the whole pull.

**Use the language a customer would type.** Not your copywriter language.

For "dog suddenly peeing in the house":
- ✅ `dog peed in the house`, `dog suddenly peeing in the house`, `why does my dog pee in the house`
- ❌ `inappropriate urination`, `submissive elimination`, `house soiling`

Write queries from the customer's POV. The exact phrase they'd type into Google or Reddit search.

**Cluster by sub-problem.** For indoor peeing: separate clusters for *triggers* (excitement, fear, alone), *contexts* (crate, bed, couch), *causes* (medical, regression, marking), *solutions tried* (training, vet, supplements). One query per cell.

The included `examples/indoor-peeing/config.json` has 50 queries across 5 subs — good template.

---

## Phase 4 — Run the Reddit pull

**Path A (default): `scrape_voc.py`**

```bash
python3 scripts/scrape_voc.py path/to/config.json
```

Two phases happen inside:
1. **Discovery** via pullpush.io — finds post IDs matching `(sub, query, min_score, min_comments)`.
2. **Fetch** via Reddit `.json` — pulls full thread + comments for each post.

Output: one JSON file per thread in `out_dir/threads/`, plus an assembled `reddit_section.md`.

For 50 queries × 15 max-per-query, expect ~300–500 posts → 3,000–5,000 lines of markdown.

**Path B: BDFR**

Use only for very large pulls (>500 threads) where pullpush is missing posts. Needs Reddit OAuth for that volume. See README.

---

## Phase 5 — Filter for relevance

Reddit search is noisy. A query for `dog peed in the house` will return some threads about dog vomit, some about cat litter, some about house renovation.

Drop a regex file (one pattern per line) and run:

```bash
python3 scripts/filter_relevance.py voc/your-angle/ relevance_patterns.txt
```

Patterns are tested against thread **titles**. Anything matching at least one is kept. `[deleted]` / `[removed]` titles are dropped.

Start with 5–10 patterns. Iterate after looking at what got dropped.

Example for indoor peeing:
```
pee
peed
peeing
pees
urinat
marking
potty
accident
house ?train
```

---

## Phase 6 — Add Quora

Quora has the senior / less-online voices Reddit misses. Different vocabulary, different framing.

Workflow:

1. Search Quora for the angle. Pick the 10–30 questions with the most answers.
2. Drop their URLs into a `quora_urls.json` file.
3. Run `python3 scripts/quora_scrape.py quora_urls.json quora_section.md --throttle 5`.

Playwright handles Cloudflare. Throttle 5s/page is safe.

---

## Phase 7 — Add Amazon

Buyer voice. The exact words people use after they've spent money on a solution. Especially valuable for ad copy.

Workflow:

1. Search Amazon for products that solve the angle's problem (anxiety wraps, calming chews, belly bands, training pads, etc.).
2. Pick 5–15 products with hundreds-to-thousands of reviews.
3. Drop them into `amazon_urls.json` with `name` + `url`.
4. Run `python3 scripts/amazon_scrape.py amazon_urls.json amazon_section.md`.

The script transforms `/product-reviews/ASIN/` URLs to `/dp/ASIN/` automatically — Amazon's review pages now require login, but detail pages show top reviews without it.

---

## Phase 8 — Add YouTube

The desperate-comment-under-a-help-video voice.

Workflow:

1. Search YouTube for the angle ("how to stop dog peeing in house"). Pick 5–10 videos with strong comment sections (>100 comments).
2. Use `yt-dlp` to dump info + comments:
   ```bash
   yt-dlp --write-info-json --write-comments --skip-download \
     -o "voc/your-angle/youtube/%(id)s.%(ext)s" \
     "https://www.youtube.com/watch?v=VIDEO_ID"
   ```
3. Convert: `python3 scripts/youtube_to_md.py voc/your-angle/youtube voc/your-angle/youtube_section.md`.

---

## Phase 9 — Combine

```bash
cd voc/your-angle/

cat \
  reddit_section_filtered.md \
  quora_section.md \
  amazon_section.md \
  youtube_section.md \
  > your-angle-VOC.md

wc -l your-angle-VOC.md
```

Target: 3,000–7,000 lines. Less than 2,000 means the angle is too narrow or the keyword list was too thin. More than 10,000 means you didn't filter hard enough.

---

## What this methodology will NOT give you

- It won't synthesize an avatar. That's a separate step. The VOC file is raw input.
- It won't tag, label, or categorize quotes. Verbatim only.
- It won't pick the angle for you. You bring the angle, the methodology turns it into a file.

If a synthesis is what you need, stop here.
