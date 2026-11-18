import asyncio
import os
import re
from playwright.async_api import async_playwright
from PIL import Image

OUT_DIR = "docs/auditoria/capturas_m10_m11_v2"
os.makedirs(OUT_DIR, exist_ok=True)

async def run():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            device_scale_factor=1.0
        )
        page = await context.new_page()

        print("[1/5] Conectando a Streamlit...")
        await page.goto("http://localhost:8501", wait_until="networkidle", timeout=60000)
        await page.wait_for_timeout(3000)

        # Login si es necesario
        login_btn = await page.query_selector('button:has-text("Iniciar Sesión")')
        if login_btn:
            print("Detectada pantalla de login...")
            user_in = await page.query_selector('input[aria-label*="Usuario"]')
            pass_in = await page.query_selector('input[type="password"]')
            if user_in and pass_in:
                await user_in.fill("admin")
                await pass_in.fill("admin123")
                await login_btn.click()
                await page.wait_for_timeout(3000)

        print("[2/5] Inspeccionando Sidebar y Footer...")
        # Medir sidebar
        sidebar_el = await page.query_selector('section[data-testid="stSidebar"]')
        sb_box = await sidebar_el.bounding_box() if sidebar_el else None
        print(f"Sidebar bounding box: {sb_box}")

        credits_el = await page.query_selector('.sidebar-credits-card')
        if credits_el:
            cr_box = await credits_el.bounding_box()
            cr_text = await credits_el.inner_text()
            print(f"Credits bounding box: {cr_box}")
            print(f"Credits bottom: {cr_box['y'] + cr_box['height']:.1f}px (Fold: 1080px)")
            print(f"Credits text:\n{cr_text}")
        else:
            print("AVISO: No se encontró .sidebar-credits-card")

        # Guardar captura sidebar
        await page.screenshot(path=os.path.join(OUT_DIR, "00_sidebar_inspeccion.png"))

        # Función auxiliar para navegar
        async def ir_a_modulo(nombre_label):
            radio_opts = await page.query_selector_all('section[data-testid="stSidebar"] div[data-testid="stRadio"] [data-baseweb="radio"]')
            for opt in radio_opts:
                txt = await opt.inner_text()
                if nombre_label.lower() in txt.lower():
                    await opt.click()
                    await page.wait_for_timeout(2500)
                    return True
            return False

        # Navegar a M10: Parametrización y Gobernanza
        print("[3/5] Auditando Módulo 10: Parametrización y Gobernanza...")
        ok_m10 = await ir_a_modulo("Parametrización y Gobernanza")
        if not ok_m10:
            print("ERROR: No se pudo hacer clic en Parametrización y Gobernanza")
        else:
            await page.wait_for_timeout(2000)
            # Medir y capturar las 5 pestañas de M10
            tab_names = [
                "Identidad y Marca",
                "Cultivos y Fenología",
                "Capacidad e Infraestructura",
                "Mano de Obra y Calendario",
                "Gobernanza S&OP y Datos Maestros"
            ]
            for idx, tname in enumerate(tab_names, 1):
                tab_el = await page.query_selector(f'button[role="tab"]:has-text("{tname}")')
                if tab_el:
                    await tab_el.click()
                    await page.wait_for_timeout(1800)
                    h = await page.evaluate("() => document.body.scrollHeight")
                    print(f"  M10 Tab {idx} ({tname}) scrollHeight: {h}px")
                    await page.screenshot(path=os.path.join(OUT_DIR, f"M10_Tab_{idx}_{tname.replace(' ', '_')}.png"))

        # Navegar a M11: Gestión de Usuarios
        print("[4/5] Auditando Módulo 11: Gestión de Usuarios...")
        ok_m11 = await ir_a_modulo("Gestión de Usuarios")
        if not ok_m11:
            print("ERROR: No se pudo hacer clic en Gestión de Usuarios")
        else:
            await page.wait_for_timeout(2000)
            # Medir y capturar las 3 pestañas de M11
            m11_tabs = [
                "Directorio de Usuarios",
                "Registrar Nuevo Usuario",
                "Modificar Rol y Credenciales"
            ]
            for idx, tname in enumerate(m11_tabs, 1):
                tab_el = await page.query_selector(f'button[role="tab"]:has-text("{tname}")')
                if tab_el:
                    await tab_el.click()
                    await page.wait_for_timeout(1800)
                    h = await page.evaluate("() => document.body.scrollHeight")
                    print(f"  M11 Tab {idx} ({tname}) scrollHeight: {h}px")
                    await page.screenshot(path=os.path.join(OUT_DIR, f"M11_Tab_{idx}_{tname.replace(' ', '_')}.png"))

        print("[5/5] Generando PDF consolidado...")
        await browser.close()

if __name__ == "__main__":
    asyncio.run(run())
