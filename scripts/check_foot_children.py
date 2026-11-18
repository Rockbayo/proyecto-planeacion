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

    js = """() => {
        const footCont = document.querySelector('section[data-testid="stSidebar"] div[data-testid="stElementContainer"]:has(.sidebar-footer-card)');
        const children = footCont ? Array.from(footCont.querySelectorAll('*')) : [];
        return children.map(c => ({
            tag: c.tagName,
            class: c.className,
            h: c.getBoundingClientRect().height,
            y: c.getBoundingClientRect().y,
            b: c.getBoundingClientRect().bottom
        }));
    }"""
    for c in page.evaluate(js):
        print(c)
    b.close()
