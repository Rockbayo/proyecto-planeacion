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
        const sidebar = document.querySelector('section[data-testid="stSidebar"]');
        const userContent = document.querySelector('[data-testid="stSidebarUserContent"]');
        const els = Array.from(document.querySelectorAll('section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] > div > div[data-testid="stVerticalBlock"] > div'));
        const credits = document.querySelector('.sidebar-credits-card');
        return {
            sidebar_rect: sidebar ? sidebar.getBoundingClientRect() : null,
            userContent_rect: userContent ? userContent.getBoundingClientRect() : null,
            credits_rect: credits ? credits.getBoundingClientRect() : null,
            credits_text: credits ? credits.innerText : null,
            elements: els.map((el, i) => {
                const r = el.getBoundingClientRect();
                return {
                    idx: i,
                    text: el.innerText.slice(0, 35).replace(/\\n/g, ' '),
                    y: Math.round(r.y),
                    h: Math.round(r.height),
                    bottom: Math.round(r.bottom)
                };
            })
        };
    }"""
    res = page.evaluate(js)
    print("Sidebar Rect:", res["sidebar_rect"])
    print("UserContent Rect:", res["userContent_rect"])
    print("Credits Rect:", res["credits_rect"])
    print("Credits Text:\n", res["credits_text"])
    print("Elements:")
    for el in res["elements"]:
        print(f"  [{el['idx']}] y={el['y']} h={el['h']} b={el['bottom']} | {el['text']}")
    b.close()
