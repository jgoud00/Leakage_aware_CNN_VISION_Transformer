"""Assessment wizard end-to-end: patient -> upload scan -> confirm -> save -> report page."""
import asyncio
import sys
from struct import pack
import zlib
from playwright.async_api import async_playwright

def make_png(width=64, height=64):
    def crc(data): return zlib.crc32(data).to_bytes(4, "big")
    def c(typ, data):
        t = typ.encode()
        return pack(">I", len(data)) + t + data + crc(t + data)
    ihdr = pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    raw = b"".join(b"\x00" + bytes([j % 256 for j in range(width)]) for _ in range(height))
    idat = zlib.compress(raw)
    return b"\x89PNG\r\n\x1a\n" + c("IHDR", ihdr) + c("IDAT", idat) + c("IEND", b"")

failures, passed, _seen = [], [], []

def check(name, ok, detail=""):
    (passed if ok else failures).append((name, detail))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f" -- {detail}"))

def filter_errors(tag, errors):
    real = [e for e in errors if e not in _seen and "Failed to load resource" not in e]
    _seen.extend(real)
    return [f"{tag}: {e}" for e in real]

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(viewport={"width": 1280, "height": 900})
        errors = []
        page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc} FULLSTACK: {getattr(exc, 'stack', '')}"))
        page.on("console", lambda m: errors.append(f"console[{m.type}]: {m.text}") if m.type == "error" else None)
        uploads = []

        await page.goto("http://127.0.0.1:8001/", wait_until="networkidle")
        await page.wait_for_timeout(1200)
        await page.fill('input[name="email"]', "test@example.com")
        await page.fill('input[name="password"]', "supersecret123")
        await page.click('button[type="submit"]')
        await page.wait_for_timeout(2500)

        # Register a patient from overview (keeps wizard empty)
        await page.click('[data-action="add-patient"]')
        await page.wait_for_timeout(1000)
        await page.fill('#dialog input[name="name"]', "Wizard E2E")
        await page.fill('#dialog input[name="dob"]', "1988-03-10")
        await page.fill('#dialog textarea[name="notes"]', "e2e")
        await page.check('#dialog input[name="consent"]')
        await page.click('#dialog button[type="submit"]')
        await page.wait_for_timeout(2500)
        check("patient registration from overview", "Wizard E2E" in (await page.content()), "")

        # Start wizard, select the new patient, continue
        await page.locator('[data-action="new-assessment"]').first.click()
        await page.wait_for_timeout(1800)
        # pick the option whose label starts with "Wizard E2E"
        value = await page.evaluate("""() => {
          const sel = document.querySelector('#select-patient select');
          const opt = [...sel.options].find(o => o.textContent.trim().startsWith('Wizard E2E'));
          return opt ? opt.value : null;
        }""")
        check("wizard patient in select", bool(value), "no option matched")
        if value:
            await page.locator('#select-patient select').select_option(value)
            await page.locator('#select-patient button[type="submit"]').click()
            await page.wait_for_timeout(1800)

        # Upload scan
        file_input = page.locator('input[type="file"]')
        check("file input visible on scan step", await file_input.count() > 0)
        if await file_input.count() > 0:
            with open("test_scan.png", "wb") as f:
                f.write(make_png())
            page.on("response", lambda r: uploads.append(f"{r.status} {r.url}") if "/scans" in r.url else None)
            await file_input.first.set_input_files("test_scan.png")
            await page.wait_for_timeout(4000)
            check("scan upload request succeeded", any(u.startswith("20") for u in uploads), str(uploads))
            main_html = await page.locator("#main").inner_html()
            check("upload preview shown", "scan-preview" in main_html, main_html[:400])

            # Continue to save step
            await page.locator('[data-action="scan-next"]').click()
            await page.wait_for_timeout(1800)
            save_btn = page.locator('[data-action="save-assessment"]')
            check("save button enabled", await save_btn.count() == 1 and await save_btn.is_enabled(), str(await save_btn.count()))

            # Confirm MRI + save
            confirm = page.locator('#confirm-mri')
            if await confirm.count() > 0:
                await confirm.check()
            await save_btn.click()
            await page.wait_for_timeout(3500)
            main_html = await page.locator("#main").inner_html()
            check("report page renders after save", len(main_html) > 500 and "wizard" not in main_html[:100].lower(), main_html[:300])
        errs = filter_errors("wizard", errors)
        check("no JS errors in wizard", not errs, "; ".join(errs)[:2000])

        await browser.close()
    print(f"\nPassed: {len(passed)}  Failed: {len(failures)}")
    for n, d in failures:
        print(f"  {n}: {d[:150]}")
    sys.exit(1 if failures else 0)

asyncio.run(main())
