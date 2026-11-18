from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(viewport={"width": 1920, "height": 1080})
    page.goto("http://localhost:8501")
    page.wait_for_timeout(2000)
    btn = page.locator('button[kind="primaryFormSubmit"]')
    if btn.count() > 0:
        btn.first.click()
        page.wait_for_timeout(2500)
    radio_m08 = page.locator('[data-testid="stSidebar"] [data-testid="stRadio"] label:has-text("Comité y Actas")')
    if radio_m08.count() > 0:
        radio_m08.first.click()
        page.wait_for_timeout(2500)

    js = """() => {
        const xticks = Array.from(document.querySelectorAll('.xtick text')).map(t => t.textContent);
        const yticks = Array.from(document.querySelectorAll('.ytick text')).map(t => t.textContent);
        return {xticks, yticks};
    }"""
    res = page.evaluate(js)
    print("X Ticks:", res["xticks"])
    print("Y Ticks:", res["yticks"])
    b.close()
