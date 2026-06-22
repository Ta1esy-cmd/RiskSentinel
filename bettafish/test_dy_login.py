import asyncio
from playwright.async_api import async_playwright

async def test():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        context = browser.contexts[0]
        page = context.pages[0] if context.pages else await context.new_page()
        await page.goto("https://www.douyin.com", wait_until="domcontentloaded")
        await asyncio.sleep(5)
        ls = await page.evaluate("() => window.localStorage")
        has_login = ls.get("HasUserLogin")
        cookies = await context.cookies()
        has_session = any(c["name"] == "sessionid" for c in cookies)
        print(f"HasUserLogin={has_login}, has_sessionid={has_session}")
        title = await page.title()
        print(f"Title={title}")
        await browser.close()

asyncio.run(test())
