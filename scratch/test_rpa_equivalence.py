import openpyxl

def test_exact_equivalence():
    wb = openpyxl.load_workbook("Siembras_RPA_2.0.xlsm", data_only=True)
    ws_siem = wb['Siembras']
    ws_info = wb['Informacion_Camas']

    # Mapa de informacion camas
    info_map = {}
    for r in range(2, ws_info.max_row + 1):
        concat = ws_info.cell(r, 1).value
        if concat:
            info_map[str(concat).strip()] = {
                'cortinas': float(ws_info.cell(r, 8).value or 10.0),
                'lineas': float(ws_info.cell(r, 9).value) if ws_info.cell(r, 9).value is not None else None,
                'lin_cort': float(ws_info.cell(r, 10).value) if ws_info.cell(r, 10).value not in [None, 'Pendiente', ''] else None
            }

    discrepancies = []
    print("Verificando las 11 filas de Siembras_RPA_2.0.xlsm:")
    for r in range(2, ws_siem.max_row + 1):
        var = ws_siem.cell(r, 6).value
        if not var or not str(var).strip():
            continue

        concat = str(ws_siem.cell(r, 1).value).strip()
        pl_excel = int(ws_siem.cell(r, 7).value)
        pl_lin = int(ws_siem.cell(r, 10).value)
        cortinas = float(ws_siem.cell(r, 11).value)

        # Lookup en Info_Camas
        cama_info = info_map.get(concat, {})
        lin_cort = cama_info.get('lin_cort')

        # Formula de Excel: INT( Lineas_Cortina * Cortinas * Plantas_Linea )
        calc_py = int(lin_cort * cortinas * pl_lin)

        diff = abs(calc_py - pl_excel)
        status = "EXACTO" if diff == 0 else f"DIF {diff}"
        print(f"Row {r} | Cama {concat} | {var} | Excel: {pl_excel} | Python: {calc_py} | {status}")
        if diff != 0:
            discrepancies.append((concat, pl_excel, calc_py))

    assert len(discrepancies) == 0, f"Discrepancias encontradas: {discrepancies}"
    print("\n100% DE COINCIDENCIA EXACTA CON EL ARCHIVO EXCEL DE RPA")

if __name__ == "__main__":
    test_exact_equivalence()

