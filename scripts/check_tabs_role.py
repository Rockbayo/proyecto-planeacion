from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    page.goto("http://localhost:8501", wait_until="networkidle")
    page.wait_for_timeout(2000)
    page.locator('button:has-text("Ingresar al Sistema")').click()
    page.wait_for_timeout(3000)
    
    page.locator('label:has-text("Parametrización y Gobernanza")').first.click()
    page.wait_for_timeout(3000)
    
    # Check elements inside stTabs
    tabs_container = page.locator('[data-testid="stTabs"]')
    tab_list = tabs_container.locator('[role="tab"]')
    print('role=tab count:', tab_list.count())
    for i in range(tab_list.count()):
        print(f'Tab {i}: tag={tab_list.nth(i).evaluate("el => el.tagName")}, text={tab_list.nth(i).inner_text()}')
        
    browser.close()
