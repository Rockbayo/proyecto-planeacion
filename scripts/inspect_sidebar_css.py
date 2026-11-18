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
        const sc = document.querySelector('[data-testid="stSidebarContent"]');
        const uc = document.querySelector('[data-testid="stSidebarUserContent"]');
        const vb = document.querySelector('[data-testid="stSidebarUserContent"] > div > div[data-testid="stVerticalBlock"]');
        const cred = document.querySelector('.sidebar-credits-card');
        const foot = document.querySelector('.sidebar-footer-card');
        const getStyles = (el) => {
            if (!el) return null;
            const cs = window.getComputedStyle(el);
            const r = el.getBoundingClientRect();
            return {
                box: {y: Math.round(r.y), h: Math.round(r.height), bottom: Math.round(r.bottom)},
                padding: `${cs.paddingTop} ${cs.paddingRight} ${cs.paddingBottom} ${cs.paddingLeft}`,
                margin: `${cs.marginTop} ${cs.marginRight} ${cs.marginBottom} ${cs.marginLeft}`,
                height: cs.height,
                maxHeight: cs.maxHeight
            };
        };
        return {
            sidebarContent: getStyles(sc),
            userContent: getStyles(uc),
            verticalBlock: getStyles(vb),
            footerCard: getStyles(foot),
            creditsCard: getStyles(cred)
        };
    }"""
    res = page.evaluate(js)
    for k, v in res.items():
        print(f"{k}: {v}")
    b.close()
