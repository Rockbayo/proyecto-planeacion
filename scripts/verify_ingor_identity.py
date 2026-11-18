import time
import os
from playwright.sync_api import sync_playwright

os.makedirs("docs/auditoria", exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    
    print("1. Accediendo a la pantalla de Login...")
    page.goto("http://localhost:8501", wait_until="networkidle")
    page.wait_for_timeout(2000)
    
    # Si por casualidad la sesión está abierta, cerramos sesión
    logout_btn = page.locator('button:has-text("Cerrar Sesión")')
    if logout_btn.count() > 0:
        logout_btn.first.click()
        page.wait_for_timeout(2500)
        
    page.wait_for_timeout(1500)
    
    # Medir posición del footer de Login
    footer_login = page.locator('div:has-text("INGOR Enterprise Systems")').last
    if footer_login.count() > 0:
        box = footer_login.bounding_box()
        print(f"Login Footer Bounding Box: {box}")
        if box:
            print(f"Login Footer bottom Y: {box['y'] + box['height']}px (debe ser <= 1080px)")

    # Captura 1: Login Screen
    page.screenshot(path="docs/auditoria/captura_ingor_01_login.png", full_page=False)
    print("Captura 1 guardada: captura_ingor_01_login.png")

    # 2. Iniciar Sesión con admin / admin2026*
    print("2. Iniciando sesión con admin...")
    page.locator('button:has-text("Ingresar al Sistema")').click()
    page.wait_for_timeout(3500)

    # Medir sidebar footer
    sidebar_footer = page.locator('.sidebar-footer-container')
    if sidebar_footer.count() > 0:
        sbox = sidebar_footer.bounding_box()
        print(f"Sidebar Footer Bounding Box: {sbox}")
        if sbox:
            print(f"Sidebar Footer bottom Y: {sbox['y'] + sbox['height']}px")

    # Captura 2: Dashboard M01
    page.screenshot(path="docs/auditoria/captura_ingor_02_dashboard.png", full_page=False)
    print("Captura 2 guardada: captura_ingor_02_dashboard.png")

    # 3. Navegar a M10: Parametrización y Gobernanza (st.radio label)
    print("3. Navegando a Parametrización y Gobernanza...")
    nav_item = page.locator('label:has-text("Parametrización y Gobernanza")')
    if nav_item.count() > 0:
        nav_item.first.click()
    else:
        page.locator('p:has-text("Parametrización y Gobernanza")').first.click()
            
    page.wait_for_timeout(3500)
    page.screenshot(path="docs/auditoria/captura_ingor_03_gobernanza.png", full_page=False)
    print("Captura 3 guardada: captura_ingor_03_gobernanza.png")

    browser.close()
    print("Verificación de capturas completada con éxito.")
