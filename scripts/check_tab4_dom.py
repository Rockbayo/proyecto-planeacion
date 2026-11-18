from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1920, 'height': 1080})
    page.goto('http://localhost:8501')
    page.wait_for_selector('button[kind="primaryFormSubmit"]', timeout=15000)
    page.click('button[kind="primaryFormSubmit"]')
    page.wait_for_timeout(3000)
    radio = page.locator('[data-testid="stSidebar"] [data-testid="stRadio"] label:has-text("Curvas e Índices (Campo)")')
    if radio.count() > 0:
        radio.first.click()
        page.wait_for_timeout(3000)
    tab4 = page.locator('div[data-testid="stTab"]:has-text("Ingreso y Simulación")')
    if tab4.count() > 0:
        tab4.first.click()
        page.wait_for_timeout(3000)
    js = '''() => {
        const els = document.querySelectorAll("button, table, div");
        let maxY = 0;
        els.forEach(e => {
            const r = e.getBoundingClientRect();
            if (r.bottom > maxY && r.bottom < 2000) maxY = Math.round(r.bottom);
        });
        const container = document.querySelector(".main .block-container, [data-testid='stMainBlockContainer']");
        return {maxY: maxY, containerHeight: container ? container.scrollHeight : 0};
    }'''
    res = page.evaluate(js)
    print("Tab 4 DOM bounds:", res)
    browser.close()
