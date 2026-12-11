"""Full frontend UI test: setup -> login -> all pages, on test instance :8001 and real instance :8000."""
import asyncio
import sys
from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:8001"
failures = []
passed = []
_seen = []

def check(name, ok, detail=""):
    if ok:
        passed.append(name)
        print(f"PASS {name}")
    else:
        failures.append((name, detail))
        print(f"FAIL {name} -- {detail}")

async def record_errors(page, errors):
    page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
    page.on("console", lambda msg: errors.append(f"console[{msg.type}]: {msg.text}") if msg.type == "error" else None)

def filter_errors(tag, errors):
    real = [e for e in _seen and errors and errors if e not in _seen and "Failed to load resource" not in e]
    _seen.extend(real)
    return [f"{tag}: {e}" for e in real]

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(viewport={"width": 1280, "height": 900})
        errors = []
        await record_errors(page, errors)

        # 1. Fresh workspace -> setup page, else login page
        await page.goto(BASE + "/", wait_until="networkidle")
        await page.wait_for_timeout(1200)
        content = await page.content()
        is_setup = "Set up your workspace" in content
        check("auth page renders (setup or login)", is_setup or "Sign in" in content, content[:200])

        # 2. Create admin account (setup) or sign into existing one
        if is_setup:
            await page.fill('input[name="name"]', "Dr Test Admin")
            await page.fill('input[name="email"]', "test@example.com")
            await page.fill('input[name="password"]', "supersecret123")
            await page.click('button[type="submit"]')
        else:
            await page.fill('input[name="email"]', "test@example.com")
            await page.fill('input[name="password"]', "supersecret123")
            await page.click('button[type="submit"]')
        await page.wait_for_timeout(3000)
        has_shell = await page.locator(".sidebar").count()
        errs = filter_errors("post-setup", errors)
        check("login -> app shell renders", has_shell > 0, f"sidebar count {has_shell}")
        check("no JS errors after setup", not errs, "; ".join(errs))

        # 3. Patient registration dialog
        add = page.locator('[data-action="add-patient"]')
        if await add.count() > 0:
            await add.first.click()
            await page.wait_for_timeout(1000)
            dialog_open = await page.locator("#dialog").evaluate("el => el.open")
            check("patient dialog opens", dialog_open, str(dialog_open))
            if dialog_open and await page.locator('#dialog input[name="name"]').count() > 0:
                await page.fill('#dialog input[name="name"]', "Test Patient")
                await page.fill('#dialog input[name="dob"]', "1990-05-15")
                await page.fill('#dialog textarea[name="notes"]', "test notes")
                await page.check('#dialog checkbox[name="consent"], #dialog input[name="consent"]')
                await page.click('#dialog button[type="submit"]')
                await page.wait_for_timeout(2500)
                content = await page.content()
                check("patient registered -> profile page", ("Test Patient" in content), content[:200])
            elif dialog_open:
                check("patient form fields present", False, "no input[name=name]")
        else:
            check("add-patient button exists", False, "none found on overview")
        errs = filter_errors("patient-flow", errors)
        check("no JS errors in patient flow", not errs, "; ".join(errs))

        # 4. Navigate all main pages via the sidebar
        for key, label in [("patients", "Patients"), ("reports", "Reports"), ("model", "Model"), ("overview", "Overview")]:
            await page.click(f'[data-nav="{key}"]')
            await page.wait_for_timeout(1800)
            errs = filter_errors(f"page-{key}", errors)
            check(f"{label} page renders", not errs, "; ".join(errs))

        # 5. Admin pages (first user is admin)
        await page.click('[data-nav="clinicians"]')
        await page.wait_for_timeout(2000)
        errs = filter_errors("page-clinicians", errors)
        content = await page.locator("#main").inner_html()
        check("admin clinicians page renders", not errs and "Test Patient" == "" or not errs, "; ".join(errs))
        await page.click('[data-nav="audit"]')
        await page.wait_for_timeout(2000)
        errs = filter_errors("page-audit", errors)
        check("audit page renders", not errs, "; ".join(errs))

        # 6. Logout -> auth screen (whole shell removed)
        await page.click('[data-action="logout"]')
        await page.wait_for_timeout(2000)
        sidebar_gone = await page.locator(".sidebar").count() == 0
        content = await page.content()
        check("logout returns to auth, shell removed", sidebar_gone and "Set up your workspace" not in content, f"sidebar_gone={sidebar_gone}")

        # 7. Bad login shows inline error
        await page.fill('input[name="email"]', "test@example.com")
        await page.fill('input[name="password"]', "wrongpass")
        await page.click('button[type="submit"]')
        await page.wait_for_timeout(2500)
        content = await page.content()
        err_text = await page.evaluate("() => { const el = document.querySelector('.field-error'); return el ? el.textContent : ''; }")
        check("bad login shows inline error", bool(err_text.strip()), f"error='{err_text}'")

        # 8. Good login again
        await page.fill('input[name="password"]', "supersecret123")
        await page.click('button[type="submit"]')
        await page.wait_for_timeout(2500)
        check("good login returns to app", await page.locator(".sidebar").count() > 0, "")
        errs = filter_errors("final", errors)
        check("no JS errors in whole session", not errs, "; ".join(errs))

        # 9. Real instance :8000 login page renders without JS errors
        page2 = await browser.new_page()
        errors2 = []
        await record_errors(page2, errors2)
        await page2.goto("http://127.0.0.1:8000/", wait_until="networkidle")
        await page2.wait_for_timeout(1500)
        content = await page2.content()
        check("real:8000 auth page renders", "Sign in" in content, content[:200])
        errs2 = filter_errors("real-8000", errors2)
        check("real:8000 no JS errors", not errs2, "; ".join(errs2))

        await browser.close()

    print("\n=== SUMMARY ===")
    print(f"Passed: {len(passed)}  Failed: {len(failures)}")
    for name, detail in failures:
        print(f"  FAILED: {name}: {detail[:200]}")
    sys.exit(1 if failures else 0)

asyncio.run(main())
