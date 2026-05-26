"""
Playwright script: runs in STANDALONE Chrome + UK VPN.
Receives creator usernames, visits tiktok.com/@username,
scrapes the latest 20 video play counts, and sends round-2 results to backend.
"""
import asyncio
import random
import httpx
from playwright.async_api import async_playwright

API_BASE = "http://127.0.0.1:8741"
SLEEP_MIN = 8
SLEEP_MAX = 15


async def scrape_recent_videos(page, username: str) -> list[int]:
    """Open tiktok.com/@username and get play counts of the 20 most recent videos."""
    url = f"https://www.tiktok.com/@{username}"
    await page.goto(url, wait_until="networkidle", timeout=30000)

    # Scroll to load more videos
    for _ in range(3):
        await page.evaluate("window.scrollBy(0, 800)")
        await page.wait_for_timeout(random.randint(1000, 2000))

    # Extract play counts from video thumbnails
    play_counts = await page.evaluate("""
        () => {
            const counts = [];
            const videoLinks = document.querySelectorAll('a[href*="/video/"]');
            for (let i = 0; i < Math.min(videoLinks.length, 20); i++) {
                const el = videoLinks[i];
                const countEl = el.querySelector('[class*="video-count"], [class*="view-count"], [class*="play-count"]');
                if (countEl) {
                    const text = countEl.textContent.trim().toLowerCase();
                    let num = 0;
                    if (text.includes('k')) {
                        num = parseFloat(text.replace('k', '')) * 1000;
                    } else if (text.includes('m')) {
                        num = parseFloat(text.replace('m', '')) * 1000000;
                    } else {
                        num = parseInt(text.replace(/[^0-9]/g, '')) || 0;
                    }
                    counts.push(Math.round(num));
                } else {
                    // Try to find any number near the video
                    const parentText = el.closest('[class*="item"], [class*="card"], [class*="wrapper"]')?.textContent || el.textContent;
                    const match = parentText.match(/([0-9,.]+[KkMm]?)\\s*(?:views|plays|view)/);
                    if (match) {
                        let num = parseFloat(match[1].toLowerCase().replace(/[km]$/, ''));
                        if (match[1].toLowerCase().endsWith('k')) num *= 1000;
                        if (match[1].toLowerCase().endsWith('m')) num *= 1000000;
                        counts.push(Math.round(num));
                    } else {
                        counts.push(0);
                    }
                }
            }
            return counts;
        }
    """)

    return play_counts[:20]


async def send_round2(creator_id: int, plays: list[int]) -> dict:
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{API_BASE}/api/evaluate-round2",
            json={"creator_id": creator_id, "video_20_plays": plays},
            timeout=30,
        )
        return resp.json()


async def get_pending_round2() -> list[dict]:
    """Fetch creators that passed round 1 but need round 2 data."""
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{API_BASE}/api/creators/pending-review", timeout=10)
        data = resp.json()
        return [c for c in data if c.get("video_avg_play") is None]


async def process_round2():
    """Main: fetch pending creators, scrape TikTok front, submit results."""
    pending = await get_pending_round2()
    if not pending:
        print("No creators pending round 2 screening")
        return

    print(f"Processing {len(pending)} creators for round 2...")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            proxy={"server": "http://127.0.0.1:8080"},  # Configure UK proxy here
        )
        context = await browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        )
        page = await context.new_page()

        for i, creator in enumerate(pending):
            username = creator["username"]
            print(f"  [{i+1}/{len(pending)}] @{username}...")

            try:
                plays = await scrape_recent_videos(page, username)
                result = await send_round2(creator["id"], plays)
                avg = sum(plays) / len(plays) if plays else 0
                status = "PASS" if result.get("passed") else "FAIL"
                print(f"    {status} | avg={avg:.0f} | {result.get('reason', '')}")
            except Exception as e:
                print(f"    ERROR: {e}")

            delay = random.uniform(SLEEP_MIN, SLEEP_MAX)
            await page.wait_for_timeout(int(delay * 1000))

        await browser.close()
        print(f"\nRound 2 done.")


if __name__ == "__main__":
    asyncio.run(process_round2())
