# -*- coding: utf-8 -*-
import time
from playwright.sync_api import sync_playwright

def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto("http://localhost:8501")
        time.sleep(3)
        
        # Iniciar sesión
        btn_submit = page.locator('button[kind="primaryFormSubmit"]')
        if btn_submit.count() > 0:
            btn_submit.click()
            time.sleep(4)

        # -------------------------------------------------------------
        # 1. Verificar M02: Precisión y Calibración S&OP
        # -------------------------------------------------------------
        print("Navegando a M02...")
        page.locator('[data-testid="stSidebar"] [data-testid="stRadio"] label').filter(has_text="Precisión").first.click()
        time.sleep(3)
        
        # Clic en Pestaña 2
        page.get_by_role("tab", name="Historial de Recepciones Poscosecha (PER4)").click()
        time.sleep(2)
        
        # Abrir expander de Recepción Diaria
        expander_diaria = page.locator('div[data-testid="stExpander"]').filter(has_text="Ingesta de Recepción Diaria a Poscosecha")
        if expander_diaria.count() > 0:
            expander_diaria.locator('summary').click()
            time.sleep(1)

        shot_m02 = r"C:\Users\oscar.robayo\.gemini\antigravity\brain\ebc78c07-086b-4afd-8de2-c6ea7e783ebb\verify_m02_recepcion_diaria.png"
        page.screenshot(path=shot_m02, full_page=False)
        print("M02 Screenshot OK:", shot_m02)

        # Verificar que no hay excepciones
        exceptions = page.locator('.stException').all_text_contents()
        assert not exceptions, f"Excepciones encontradas en M02: {exceptions}"

        # -------------------------------------------------------------
        # 2. Verificar M03: Balance de Oferta y Demanda S&OP
        # -------------------------------------------------------------
        print("Navegando a M03...")
        page.locator('[data-testid="stSidebar"] [data-testid="stRadio"] label').filter(has_text="Balance de Oferta").first.click()
        time.sleep(3)

        # Probar botón Congelar Foto PER4 (W+4)
        btn_congelar = page.locator('button:has-text("Congelar Foto PER4 (W+4)")')
        assert btn_congelar.count() > 0, "Botón Congelar Foto PER4 (W+4) no encontrado en M03"
        btn_congelar.first.click()
        time.sleep(3)

        shot_m03 = r"C:\Users\oscar.robayo\.gemini\antigravity\brain\ebc78c07-086b-4afd-8de2-c6ea7e783ebb\verify_m03_congelar_per4.png"
        page.screenshot(path=shot_m03, full_page=False)
        print("M03 Screenshot OK:", shot_m03)

        exceptions = page.locator('.stException').all_text_contents()
        assert not exceptions, f"Excepciones encontradas en M03: {exceptions}"

        # -------------------------------------------------------------
        # 3. Verificar M09: Programación y Corte Diario
        # -------------------------------------------------------------
        print("Navegando a M09...")
        page.locator('[data-testid="stSidebar"] [data-testid="stRadio"] label').filter(has_text="Programación y Corte Diario").first.click()
        time.sleep(3)

        # Cambiar selector a "Perfil Biológico Real (Poscosecha)"
        radio_bio = page.locator('label:has-text("Perfil Biológico Real (Poscosecha)")')
        assert radio_bio.count() > 0, "Radio selector de Perfil Biológico no encontrado en M09"
        radio_bio.first.click()
        time.sleep(3)

        shot_m09 = r"C:\Users\oscar.robayo\.gemini\antigravity\brain\ebc78c07-086b-4afd-8de2-c6ea7e783ebb\verify_m09_perfil_biologico.png"
        page.screenshot(path=shot_m09, full_page=False)
        print("M09 Screenshot OK:", shot_m09)

        exceptions = page.locator('.stException').all_text_contents()
        assert not exceptions, f"Excepciones encontradas en M09: {exceptions}"

        browser.close()
        print("\nVERIFICACIÓN PLAYWRIGHT E2E COMPLETADA CON 0 EXCEPCIONES!")

if __name__ == "__main__":
    run()
