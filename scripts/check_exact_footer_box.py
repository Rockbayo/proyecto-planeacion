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
        const footCont = document.querySelector('section[data-testid="stSidebar"] div[data-testid="stElementContainer"]:has(.sidebar-footer-card)') || document.querySelector('.sidebar-footer-card')?.parentElement;
        const foot = document.querySelector('.sidebar-footer-card');
        const cred = document.querySelector('.sidebar-credits-card');
        const r1 = footCont ? footCont.getBoundingClientRect() : null;
        const r2 = foot ? foot.getBoundingClientRect() : null;
        const r3 = cred ? cred.getBoundingClientRect() : null;
        const cs1 = footCont ? window.getComputedStyle(footCont) : null;
        const cs2 = foot ? window.getComputedStyle(foot) : null;
        const cs3 = cred ? window.getComputedStyle(cred) : null;
        return {
            footCont: {rect: r1, margin: cs1 ? cs1.margin : '', padding: cs1 ? cs1.padding : ''},
            foot: {rect: r2, margin: cs2 ? cs2.margin : '', padding: cs2 ? cs2.padding : ''},
            cred: {rect: r3, margin: cs3 ? cs3.margin : '', padding: cs3 ? cs3.padding : ''}
        };
    }"""
    print(page.evaluate(js))
    b.close()
