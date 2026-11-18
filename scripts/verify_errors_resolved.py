import time
from playwright.sync_api import sync_playwright

def run_audit():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto("http://localhost:8501", timeout=60000)
        page.wait_for_timeout(4000)

        # 1. Login
        btn_ingresar = page.locator('button:has-text("Ingresar al Sistema")')
        if btn_ingresar.count() > 0:
            btn_ingresar.first.click()
            page.wait_for_timeout(4000)

        page.wait_for_selector('[data-testid="stSidebar"]', timeout=20000)
        print("Login completado. Sidebar visible.")

        # 2. Navegar a Módulo 5: Programación de Enraizamiento
        radio_m05 = page.locator('[data-testid="stSidebar"] [data-testid="stRadio"] label:has-text("Enraizamiento")')
        if radio_m05.count() > 0:
            radio_m05.first.click()
            page.wait_for_timeout(4000)

        # 3. Auditar todas las pestañas de M05 con [role="tab"]
        tabs = page.locator('[role="tab"]')
        count = tabs.count()
        print(f"Tabs encontradas con role=tab en M05: {count}")
        for i in range(count):
            tab_name = tabs.nth(i).inner_text().strip().replace('\n', ' ')
            tabs.nth(i).click()
            page.wait_for_timeout(2500)
            ex = page.locator('[data-testid="stException"]').all_inner_texts()
            print(f"Pestaña {i+1} [{tab_name}]: Excepciones = {ex}")
            assert len(ex) == 0, f"Error en Pestaña {tab_name}: {ex}"

        print("CERTIFICACIÓN EXITOSA: TODAS LAS PESTAÑAS DE ENRAIZAMIENTO CORREN CON CERO ERRORES.")
        browser.close()

if __name__ == "__main__":
    run_audit()
