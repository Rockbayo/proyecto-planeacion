with open('app/services/siembra_service.py', 'r', encoding='utf-8') as f:
    text = f.read()

target = """        db_sess.commit()
        return {"status": "success", "message": f"Geometría de cama {concat} calibrada a {cortinas:.1f} cortinas y {lineas_cortina:.2f} lín/cort."}"""

replacement = """        db_sess.commit()
        # Sincronizar también el archivo CSV de camas si existe
        try:
            if os.path.exists(ARCHIVO_INFORMACION_CAMAS):
                df_csv = pd.read_csv(ARCHIVO_INFORMACION_CAMAS, dtype=str)
                m_c = df_csv['Concat'].str.strip() == concat.strip()
                if m_c.any():
                    df_csv.loc[m_c, 'Cortinas'] = f"{cortinas:.1f}"
                    if lineas is not None:
                        df_csv.loc[m_c, 'Lineas'] = f"{lineas:.1f}"
                    df_csv.loc[m_c, 'Lineas_Cortina'] = f"{lineas_cortina:.2f}"
                    df_csv.to_csv(ARCHIVO_INFORMACION_CAMAS, index=False, encoding='utf-8')
        except Exception:
            pass
        return {"status": "success", "message": f"Geometría de cama {concat} calibrada a {cortinas:.1f} cortinas y {lineas_cortina:.2f} lín/cort."}"""

assert target in text, "Target not found in siembra_service.py"
text = text.replace(target, replacement, 1)

with open('app/services/siembra_service.py', 'w', encoding='utf-8') as f:
    f.write(text)

print("siembra_service.py updated with CSV sync!")

