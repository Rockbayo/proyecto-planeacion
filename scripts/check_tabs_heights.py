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

    # 1. M10
    radio_m10 = page.locator('[data-testid="stSidebar"] [data-testid="stRadio"] label:has-text("Parametrización y Gobernanza")')
    if radio_m10.count() > 0:
        radio_m10.first.click()
        page.wait_for_timeout(2500)

    m10_tabs = ["Identidad y Marca", "Cultivos y Fenología", "Capacidad e Infraestructura", "Mano de Obra y Calendario", "Gobernanza S&OP y Datos Maestros"]
    print("=== M10 TABS SCROLL HEIGHTS ===")
    for t in m10_tabs:
        tab_btn = page.locator(f'div[data-testid="stTab"]:has-text("{t}")')
        if tab_btn.count() > 0:
            tab_btn.first.click()
            page.wait_for_timeout(1500)
        h = page.evaluate("() => document.querySelector('.main .block-container, [data-testid=\"stMainBlockContainer\"]').scrollHeight")
        body_h = page.evaluate("() => document.body.scrollHeight")
        print(f"  M10 - {t}: container={h}px, body={body_h}px")

    # 2. M11
    radio_m11 = page.locator('[data-testid="stSidebar"] [data-testid="stRadio"] label:has-text("Gestión de Usuarios")')
    if radio_m11.count() > 0:
        radio_m11.first.click()
        page.wait_for_timeout(2500)

    m11_tabs = ["Directorio de Usuarios", "Registrar Nuevo Usuario", "Modificar Rol y Credenciales"]
    print("=== M11 TABS SCROLL HEIGHTS ===")
    for t in m11_tabs:
        tab_btn = page.locator(f'div[data-testid="stTab"]:has-text("{t}")')
        if tab_btn.count() > 0:
            tab_btn.first.click()
            page.wait_for_timeout(1500)
        h = page.evaluate("() => document.querySelector('.main .block-container, [data-testid=\"stMainBlockContainer\"]').scrollHeight")
        body_h = page.evaluate("() => document.body.scrollHeight")
        print(f"  M11 - {t}: container={h}px, body={body_h}px")

    b.close()
