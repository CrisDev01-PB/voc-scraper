#!/usr/bin/env python3
"""
Quora scraper using Playwright (headless Chromium) to bypass Cloudflare challenge.
Takes a JSON file with question URLs, fetches each, extracts question + top answers,
saves to markdown in VOC format.

Usage:
    python3 quora_scrape.py <urls.json> <output_md> [--throttle 5]

urls.json format:
{
  "urls": ["https://www.quora.com/...", "https://www.quora.com/...", ...]
}
"""

import asyncio
import json
import sys
import time
from pathlib import Path

from playwright.async_api import async_playwright

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

async def fetch_quora_question(page, url: str) -> dict:
    """Navigate to a Quora question, extract question text and top answers."""
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        # Wait for either the answer container or a known login/error state
        await page.wait_for_timeout(3000)

        # Scroll a few times to load lazy answers
        for _ in range(3):
            await page.evaluate("window.scrollBy(0, 1500)")
            await page.wait_for_timeout(1000)

        # Question title
        title = await page.title()
        # Strip the " - Quora" suffix
        if title.endswith(" - Quora"):
            title = title[:-8]

        # Try clicking all "Continue reading" buttons to expand truncated answers
        try:
            await page.evaluate("""
                () => {
                  const buttons = document.querySelectorAll('button, div[role=\"button\"]');
                  for (const b of buttons) {
                    const txt = (b.innerText || '').toLowerCase().trim();
                    if (txt === 'continue reading' || txt === 'read more' || txt === '(more)') {
                      b.click();
                    }
                  }
                }
            """)
            await page.wait_for_timeout(1500)
        except Exception:
            pass

        # Extract answer text. Quora answers are inside spans with style attributes
        # (font-weight: normal, etc.) within answer card divs. Grab all substantial
        # text-bearing spans and dedupe.
        answers = await page.evaluate("""
            () => {
              const results = [];
              // Grab all spans that have a style attribute and substantial text
              const spans = document.querySelectorAll('span.qu-userSelect--text, span[style*="font-weight"]');
              for (const s of spans) {
                const txt = (s.innerText || '').trim();
                if (txt.length < 150) continue;
                if (/^These cookies/i.test(txt)) continue;
                if (/^We use cookies/i.test(txt)) continue;
                if (/^Quora uses cookies/i.test(txt)) continue;
                if (/^Sign In|^Sign Up|^Log In/i.test(txt)) continue;
                if (/^Related/i.test(txt)) continue;
                results.push(txt);
              }
              // Fallback: paragraph-level text inside answer card divs
              if (results.length < 3) {
                const ps = document.querySelectorAll('div.q-text p, div.qu-wordBreak--break-word p');
                for (const p of ps) {
                  const txt = (p.innerText || '').trim();
                  if (txt.length < 150) continue;
                  if (/^These cookies/i.test(txt)) continue;
                  results.push(txt);
                }
              }
              return results;
            }
        """)

        # Dedupe — same answer sometimes appears in multiple containers
        seen = set()
        clean = []
        for a in answers:
            key = a[:200]
            if key in seen: continue
            seen.add(key)
            clean.append(a)

        return {
            "url": url,
            "title": title,
            "answers": clean[:10],  # Top 10 answer-blobs max
        }
    except Exception as e:
        return {"url": url, "title": "", "answers": [], "error": str(e)}

async def main():
    if len(sys.argv) < 3:
        print("Usage: quora_scrape.py <urls.json> <output_md> [--throttle 5]")
        sys.exit(1)

    urls_file = sys.argv[1]
    out_path = Path(sys.argv[2])
    throttle = 5
    if "--throttle" in sys.argv:
        throttle = int(sys.argv[sys.argv.index("--throttle") + 1])

    cfg = json.load(open(urls_file))
    urls = cfg["urls"]
    print(f"Fetching {len(urls)} Quora questions, throttle {throttle}s")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent=UA,
            viewport={"width": 1280, "height": 900},
            locale="en-US",
        )
        page = await context.new_page()

        results = []
        for i, url in enumerate(urls, 1):
            print(f"[{i}/{len(urls)}] {url[:90]}")
            r = await fetch_quora_question(page, url)
            if r.get("answers"):
                print(f"    OK: {len(r['answers'])} answers, title='{r['title'][:60]}'")
            else:
                err = r.get("error", "no answers found")
                print(f"    EMPTY: {err}")
            results.append(r)
            if i < len(urls):
                await asyncio.sleep(throttle)

        await browser.close()

    # Write markdown VOC format
    with open(out_path, "w") as f:
        for r in results:
            if not r.get("answers"):
                continue
            f.write(f"# {r['title']}\n\n")
            f.write("---\n\n")
            for a in r["answers"]:
                f.write(a.strip())
                f.write("\n\n---\n\n")

    line_count = sum(1 for _ in open(out_path))
    print(f"\nWrote: {out_path} ({line_count} lines)")
    saved = sum(1 for r in results if r.get("answers"))
    print(f"  successful: {saved}/{len(results)}")

if __name__ == "__main__":
    asyncio.run(main())
