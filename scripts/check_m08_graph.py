from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1920, 'height': 1080})
    page.goto('http://localhost:8501', wait_until='networkidle')
    page.wait_for_timeout(1500)
    
    # Click login button
    page.locator('button:has-text("Ingresar al Sistema")').click()
    page.wait_for_timeout(3000)
    
    # Click Comité y Actas S&OP in sidebar
    buttons = page.locator('button')
    for i in range(buttons.count()):
        txt = buttons.nth(i).inner_text()
        if 'Comité' in txt or 'Actas' in txt:
            buttons.nth(i).click()
            break
            
    page.wait_for_timeout(3000)
    page.screenshot(path='docs/auditoria/m08_live_graph_fixed.png', full_page=False)
    browser.close()
print('SUCCESS_M08_CAPTURED')
