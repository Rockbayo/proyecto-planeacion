import sys
from playwright.sync_api import sync_playwright

def inspect():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        page = b.new_page(viewport={"width": 1920, "height": 1080})
        page.goto("http://localhost:8501")
        page.wait_for_timeout(3000)
        btn = page.locator('button:has-text("Ingresar al Sistema")')
        if btn.count() > 0:
            btn.first.click()
        page.wait_for_timeout(3000)
        page.locator('[data-testid="stSidebar"] [data-testid="stRadio"] label:has-text("Comité")').first.click()
        page.wait_for_timeout(3000)

        # Tab 1
        t1_info = page.evaluate("""() => {
            const cont = document.querySelector('.main .block-container, [data-testid="stMainBlockContainer"]');
            const plotly = document.querySelector('.js-plotly-plot');
            const exp = document.querySelector('details');
            return {
                scrollHeight: cont ? cont.scrollHeight : 0,
                hasPlotly: !!plotly,
                plotlyH: plotly ? plotly.getBoundingClientRect().height : 0,
                maxBottom: Math.round(Array.from(cont ? cont.querySelectorAll('*') : []).map(el => el.getBoundingClientRect().bottom).reduce((max, b) => Math.max(max, b), 0))
            };
        }""")
        print("Tab 1 Info:", t1_info)

        # Tab 2
        page.locator('div[data-testid="stTab"]:has-text("Distribución MVA")').first.click()
        page.wait_for_timeout(2000)
        t2_info = page.evaluate("""() => {
            const cont = document.querySelector('.main .block-container, [data-testid="stMainBlockContainer"]');
            return {
                scrollHeight: cont ? cont.scrollHeight : 0,
                maxBottom: Math.round(Array.from(cont ? cont.querySelectorAll('*') : []).map(el => el.getBoundingClientRect().bottom).reduce((max, b) => Math.max(max, b), 0))
            };
        }""")
        print("Tab 2 Info:", t2_info)

        # Tab 3
        page.locator('div[data-testid="stTab"]:has-text("Actas y Compromisos")').first.click()
        page.wait_for_timeout(2000)
        t3_info = page.evaluate("""() => {
            const cont = document.querySelector('.main .block-container, [data-testid="stMainBlockContainer"]');
            return {
                scrollHeight: cont ? cont.scrollHeight : 0,
                maxBottom: Math.round(Array.from(cont ? cont.querySelectorAll('*') : []).map(el => el.getBoundingClientRect().bottom).reduce((max, b) => Math.max(max, b), 0))
            };
        }""")
        print("Tab 3 Info:", t3_info)

        b.close()

if __name__ == "__main__":
    inspect()
