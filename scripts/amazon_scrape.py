#!/usr/bin/env python3
"""
Amazon reviews scraper using Playwright (headless Chromium) to bypass anti-bot.
Takes a JSON file with product review URLs (or product detail URLs that link to reviews),
scrapes top reviews for each, and saves as markdown in VOC format.

Usage:
    python3 amazon_scrape.py <urls.json> <output_md> [--throttle 5] [--pages 3]

urls.json format:
{
  "products": [
    {"name": "Product Name", "url": "https://www.amazon.com/...../product-reviews/ASIN/"},
    ...
  ]
}
"""

import asyncio
import json
import sys
from pathlib import Path

from playwright.async_api import async_playwright

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

async def fetch_amazon_reviews(page, url: str, max_pages: int = 3) -> dict:
    """Navigate to Amazon product detail page and extract reviews.

    Note: Amazon's dedicated /product-reviews/ pages now require login. The product
    detail page (/dp/ASIN) shows top reviews without login. We use that.
    """
    all_reviews = []
    try:
        # If URL is a /product-reviews/ URL, transform to /dp/ASIN
        m = None
        import re
        m = re.search(r"/product-reviews/([A-Z0-9]{10})", url)
        if m:
            asin = m.group(1)
            target_url = f"https://www.amazon.com/dp/{asin}"
        else:
            target_url = url

        await page.goto(target_url, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(3000)

        # Scroll heavily to trigger lazy-loaded review section
        for _ in range(8):
            await page.evaluate("window.scrollBy(0, 1500)")
            await page.wait_for_timeout(700)

        # Detect anti-bot
        html = await page.content()
        if "captcha" in html.lower()[:5000] or "Sorry, we just need to" in html:
            return {"url": url, "reviews": [], "error": "anti-bot"}

        reviews = await page.evaluate("""
            () => {
              const out = [];
              // Amazon detail page: review bodies are in span[data-hook="review-body"]
              // Each review-body contains a div with the actual text content
              const bodies = document.querySelectorAll('span[data-hook="review-body"]');
              for (const b of bodies) {
                // Walk up to find the parent review block (for title/rating)
                let parent = b;
                for (let i = 0; i < 10; i++) {
                  parent = parent.parentElement;
                  if (!parent) break;
                  if (parent.getAttribute('data-hook') === 'review') break;
                  if (parent.id && parent.id.startsWith('customer_review')) break;
                }
                const titleEl = parent ? parent.querySelector('[data-hook="review-title"]') : null;
                const ratingEl = parent ? parent.querySelector('[data-hook="review-star-rating"], [data-hook="cmps-review-star-rating"]') : null;
                const title = titleEl ? (titleEl.innerText || '').trim() : '';
                const body = (b.innerText || '').trim();
                const rating = ratingEl ? (ratingEl.innerText || '').trim() : '';
                if (body && body.length > 30) {
                  out.push({ title, body, rating });
                }
              }
              return out;
            }
        """)

        all_reviews = reviews
        print(f"    Detail page: {len(reviews)} reviews")
        return {"url": url, "reviews": all_reviews}
    except Exception as e:
        return {"url": url, "reviews": all_reviews, "error": str(e)}

async def main():
    if len(sys.argv) < 3:
        print("Usage: amazon_scrape.py <urls.json> <output_md> [--throttle 5] [--pages 3]")
        sys.exit(1)

    urls_file = sys.argv[1]
    out_path = Path(sys.argv[2])
    throttle = 5
    max_pages = 3
    if "--throttle" in sys.argv:
        throttle = int(sys.argv[sys.argv.index("--throttle") + 1])
    if "--pages" in sys.argv:
        max_pages = int(sys.argv[sys.argv.index("--pages") + 1])

    cfg = json.load(open(urls_file))
    products = cfg["products"]
    print(f"Fetching {len(products)} products, {max_pages} review pages each, throttle {throttle}s")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent=UA,
            viewport={"width": 1280, "height": 900},
            locale="en-US",
        )
        page = await context.new_page()

        results = []
        for i, prod in enumerate(products, 1):
            print(f"[{i}/{len(products)}] {prod['name'][:60]}")
            r = await fetch_amazon_reviews(page, prod["url"], max_pages)
            r["name"] = prod["name"]
            print(f"    TOTAL: {len(r['reviews'])} reviews")
            results.append(r)
            if i < len(products):
                await asyncio.sleep(throttle)

        await browser.close()

    # Write markdown VOC format
    with open(out_path, "w") as f:
        for r in results:
            if not r.get("reviews"):
                continue
            f.write(f"# {r['name']} — Amazon reviews\n\n")
            f.write("---\n\n")
            for rev in r["reviews"]:
                # Title + body, no rating noise
                if rev["title"]:
                    f.write(f"**{rev['title']}**\n\n")
                f.write(rev["body"].strip())
                f.write("\n\n---\n\n")

    line_count = sum(1 for _ in open(out_path))
    total_revs = sum(len(r["reviews"]) for r in results)
    print(f"\nWrote: {out_path} ({line_count} lines, {total_revs} reviews)")

if __name__ == "__main__":
    asyncio.run(main())
