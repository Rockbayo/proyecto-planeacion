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
    
    tabs = page.locator('[data-baseweb="tab"]')
    print('data-baseweb tab count:', tabs.count())
    for i in range(tabs.count()):
        print(f'Tab {i}: {tabs.nth(i).inner_text()}')
        
    tabs2 = page.locator('[data-testid="stTabs"]')
    print('stTabs container count:', tabs2.count())
    if tabs2.count() > 0:
        sub_buttons = tabs2.first.locator('button')
        print('sub_buttons count:', sub_buttons.count())
        for i in range(sub_buttons.count()):
            print(f'Sub button {i}: {sub_buttons.nth(i).inner_text()}')
            
    browser.close()
