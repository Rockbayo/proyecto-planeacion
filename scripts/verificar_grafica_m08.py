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

    # Navegar a M08 Comité y Actas S&OP
    radio_m08 = page.locator('[data-testid="stSidebar"] [data-testid="stRadio"] label:has-text("Comité y Actas S&OP")')
    if radio_m08.count() > 0:
        radio_m08.first.click()
        page.wait_for_timeout(3000)

    page.screenshot(path="docs/auditoria/capturas_m08_comite/M08_Grafica_Verificada.png", full_page=False)
    print("Captura tomada: docs/auditoria/capturas_m08_comite/M08_Grafica_Verificada.png")
    b.close()
