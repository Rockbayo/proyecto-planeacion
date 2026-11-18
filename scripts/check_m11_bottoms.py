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

    radio_m11 = page.locator('[data-testid="stSidebar"] [data-testid="stRadio"] label:has-text("Gestión de Usuarios")')
    if radio_m11.count() > 0:
        radio_m11.first.click()
        page.wait_for_timeout(2500)

    m11_tabs = ["Directorio de Usuarios", "Registrar Nuevo Usuario", "Modificar Rol y Credenciales"]
    for t in m11_tabs:
        tab_btn = page.locator(f'div[data-testid="stTab"]:has-text("{t}")')
        if tab_btn.count() > 0:
            tab_btn.first.click()
            page.wait_for_timeout(1500)
        js = """() => {
            const cont = document.querySelector('.main .block-container, [data-testid="stMainBlockContainer"]');
            const r = cont ? cont.getBoundingClientRect() : null;
            const allEls = cont ? Array.from(cont.querySelectorAll('*')) : [];
            let maxBottom = 0;
            for (const el of allEls) {
                const br = el.getBoundingClientRect();
                if (br.bottom > maxBottom) maxBottom = br.bottom;
            }
            return {
                cont_y: r ? Math.round(r.y) : 0,
                cont_h: r ? Math.round(r.height) : 0,
                cont_bottom: r ? Math.round(r.bottom) : 0,
                max_el_bottom: Math.round(maxBottom)
            };
        }"""
        res = page.evaluate(js)
        print(f"M11 {t}: cont_y={res['cont_y']} cont_h={res['cont_h']} max_el_bottom={res['max_el_bottom']}")
    b.close()
