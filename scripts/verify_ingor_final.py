import os
import time
from playwright.sync_api import sync_playwright

os.makedirs("docs/auditoria", exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    
    print("1. Capturando Login Screen...")
    page.goto("http://localhost:8501", wait_until="networkidle")
    page.wait_for_timeout(2500)
    
    # Cerrar sesión si estaba abierta
    logout_btn = page.locator('button:has-text("Cerrar Sesión")')
    if logout_btn.count() > 0:
        logout_btn.first.click()
        page.wait_for_timeout(2500)
        
    page.wait_for_timeout(1500)
    page.screenshot(path="docs/auditoria/captura_ingor_01_login.png", full_page=False)
    print("Captura 1 guardada: captura_ingor_01_login.png")

    print("2. Iniciando sesión como admin...")
    page.locator('button:has-text("Ingresar al Sistema")').click()
    page.wait_for_timeout(3500)
    page.screenshot(path="docs/auditoria/captura_ingor_02_dashboard.png", full_page=False)
    print("Captura 2 guardada: captura_ingor_02_dashboard.png (Dashboard M01).")

    print("3. Navegando a Parametrización y Gobernanza (M10 Tab 1)...")
    nav_item = page.locator('label:has-text("Parametrización y Gobernanza")')
    if nav_item.count() > 0:
        nav_item.first.click()
    else:
        page.locator('p:has-text("Parametrización y Gobernanza")').first.click()
            
    page.wait_for_timeout(3500)
    page.screenshot(path="docs/auditoria/captura_ingor_03_gobernanza_t1.png", full_page=False)
    print("Captura 3 guardada: captura_ingor_03_gobernanza_t1.png (M10 Tab 1).")

    print("4. Accediendo a Pestaña 5 (Gobernanza S&OP y Datos Maestros)...")
    tabs = page.locator('[role="tab"]')
    if tabs.count() >= 5:
        tabs.nth(4).click()
    else:
        page.locator('div:has-text("Gobernanza S&OP y Datos Maestros")').last.click()
        
    page.wait_for_timeout(3500)
    page.screenshot(path="docs/auditoria/captura_ingor_04_gobernanza_t5.png", full_page=False)
    print("Captura 4 guardada: captura_ingor_04_gobernanza_t5.png (M10 Tab 5 Backup).")

    browser.close()
    print("Todas las capturas Playwright han sido tomadas con éxito.")
