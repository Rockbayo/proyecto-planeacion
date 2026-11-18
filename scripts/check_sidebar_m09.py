"""
Verificación de métricas del nuevo Sidebar y Tab 2 de M09
"""
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1920, 'height': 1080})
    page.goto('http://localhost:8501')
    page.wait_for_timeout(2000)
    btn = page.locator('button:has-text("Ingresar al Sistema S&OP")')
    if btn.count() > 0:
        btn.first.click()
        page.wait_for_timeout(2500)
    
    # Check sidebar module names:
    labels = page.locator('[data-testid="stSidebar"] [data-testid="stRadio"] label').all_inner_texts()
    print('Sidebar modules count:', len(labels))
    for i, l in enumerate(labels):
        print(f'  {i+1}: {l}')

    # Check sidebar width and credit card
    sidebar_w = page.evaluate('() => document.querySelector("section[data-testid=\\"stSidebar\\"]").getBoundingClientRect().width')
    credits_rect = page.evaluate('() => document.querySelector(".sidebar-credits-card").getBoundingClientRect()')
    print(f'Sidebar width: {sidebar_w}px')
    print(f'Credits card Y: {credits_rect["y"]}px, Bottom: {credits_rect["bottom"]}px, Height: {credits_rect["height"]}px')

    # Click M09
    page.locator('[data-testid="stSidebar"] [data-testid="stRadio"] label:has-text("Programación y Corte Diario")').first.click()
    page.wait_for_timeout(3000)

    # Click Tab 2
    page.locator('div[data-testid="stTab"]:has-text("Seguimiento y Balance de Temporadas")').first.click()
    page.wait_for_timeout(2500)

    tab2_rect = page.evaluate('''() => {
        const cont = document.querySelector('.main .block-container, [data-testid="stMainBlockContainer"]');
        const elements = cont.querySelectorAll('*');
        let maxBottom = 0;
        elements.forEach(el => {
            const r = el.getBoundingClientRect();
            if (r.bottom > maxBottom && r.bottom < 5000) maxBottom = r.bottom;
        });
        return {
            scrollHeight: cont.scrollHeight,
            clientHeight: cont.clientHeight,
            maxBottom: Math.round(maxBottom)
        };
    }''')
    print('Tab 2 content metrics:', tab2_rect)

    # Let's check regime text in Tab 2 table:
    regime_cells = page.locator('td:has-text("41.5h"), td:has-text("46.5h")').all_inner_texts()
    print('Regime cells matching 41.5h / 46.5h:', len(regime_cells), regime_cells)

    info = page.evaluate('''() => {
        const userCont = document.querySelector('[data-testid="stSidebarUserContent"]');
        const children = Array.from(userCont.children).map(c => ({
            tag: c.tagName,
            testid: c.getAttribute('data-testid'),
            className: c.className,
            h: c.offsetHeight
        }));
        const footer = document.querySelector('.sidebar-footer-card');
        let parentHierarchy = [];
        let curr = footer;
        while (curr && curr !== userCont) {
            parentHierarchy.push({
                tag: curr.tagName,
                testid: curr.getAttribute('data-testid'),
                className: curr.className,
                h: curr.offsetHeight,
                display: window.getComputedStyle(curr).display
            });
            curr = curr.parentElement;
        }
        return {
            userCont_children: children,
            parentHierarchy: parentHierarchy
        };
    }''')
    import pprint
    pprint.pprint(info)

    browser.close()
