with open('app/ui/siembra_ui.py', 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Remove expander of Asistente de Selección Rápida por Rango and stored_batch
old_block_rango = """                # Selector por Rango Rápido en Bloque
                rango_key_prefix = f"rng_{cod_sem_siembra}_{filtro_b_sel}"
                with st.expander(f"⚡ Asistente de Selección Rápida por Rango (Bloque {filtro_b_sel})", expanded=False):
                    st.caption("Seleccione automáticamente un grupo continuo de camas disponibles para sembrar en bloque.")
                    r_c1, r_c2, r_c3, r_c4 = st.columns([1.2, 1.2, 1.2, 1.4], vertical_alignment="bottom")
                    with r_c1:
                        c_desde = st.number_input("Desde Cama #:", min_value=1, max_value=120, value=1, step=1, key=f"{rango_key_prefix}_desde")
                    with r_c2:
                        c_hasta = st.number_input("Hasta Cama #:", min_value=1, max_value=120, value=10, step=1, key=f"{rango_key_prefix}_hasta")
                    with r_c3:
                        lado_rango = st.selectbox("Lado:", options=["Ambos (A y B)", "Solo A", "Solo B"], key=f"{rango_key_prefix}_lado")
                    with r_c4:
                        if st.button("🎯 Cargar Rango", key=f"{rango_key_prefix}_btn", width="stretch"):
                            camas_en_rango = []
                            for c in camas_candidatas:
                                try:
                                    num_c = int(c['Cama'])
                                    if c_desde <= num_c <= c_hasta:
                                        if lado_rango == "Ambos (A y B)" or (lado_rango == "Solo A" and c['Lado'] == "A") or (lado_rango == "Solo B" and c['Lado'] == "B"):
                                            camas_en_rango.append(c['cod_cama'])
                                except (ValueError, TypeError):
                                    pass
                            st.session_state[f"selected_camas_batch_{cod_sem_siembra}"] = camas_en_rango
                            st.rerun()

                # Obtener selección predeterminada de la sesión si viene de rango
                default_sel_camas = []
                stored_batch = st.session_state.get(f"selected_camas_batch_{cod_sem_siembra}", [])
                if stored_batch:
                    default_sel_camas = [c for c in camas_candidatas if c['cod_cama'] in stored_batch]

                with col_sel_camas:
                    if not camas_candidatas:
                        st.warning("⚠️ No hay camas libres o parciales con saldo disponible en el bloque seleccionado.")
                        camas_elegidas = []
                    else:
                        camas_elegidas = st.multiselect(
                            "Seleccione una o varias Camas Disponibles (Siembra en Bloque):",
                            options=camas_candidatas,
                            default=default_sel_camas if default_sel_camas else ([camas_candidatas[0]] if camas_candidatas else []),
                            format_func=lambda c: c['label'],
                            key=f"sel_camas_multi_{cod_sem_siembra}_{var_nombre_activo}_{filtro_b_sel}_{filtro_l_sel}"
                        )"""

new_block_rango = """                with col_sel_camas:
                    if not camas_candidatas:
                        st.warning("⚠️ No hay camas libres o parciales con saldo disponible para los filtros aplicados.")
                        camas_elegidas = []
                    else:
                        camas_elegidas = st.multiselect(
                            "Seleccione una o varias Camas Disponibles (Siembra en Bloque):",
                            options=camas_candidatas,
                            default=[camas_candidatas[0]] if camas_candidatas else [],
                            format_func=lambda c: c['label'],
                            key=f"sel_camas_multi_{cod_sem_siembra}_{var_nombre_activo}_{filtro_b_sel}_{filtro_l_sel}"
                        )"""

assert old_block_rango in content, "old_block_rango not found in siembra_ui.py"
content = content.replace(old_block_rango, new_block_rango, 1)

# Remove session cleanup of selected_camas_batch_
content = content.replace(
    """                        if f"selected_camas_batch_{cod_sem_siembra}" in st.session_state:\n                            del st.session_state[f"selected_camas_batch_{cod_sem_siembra}"]\n""",
    ""
)

# 2. Improve the expander of Parametrización y Calibración Física: clarify recorded vs standard
old_calib_exp = """                        with st.expander(f"📐 Parametrización y Calibración Física de la Cama {cama_unica['cod_cama']}", expanded=False):
                            st.caption("Ajuste las **Cortinas** y las **Líneas Totales** de la cama según la medición física de campo. El sistema calcula automáticamente el ratio **Líneas/Cortina**.")
                            p_col1, p_col2, p_col3, p_col4 = st.columns([1.2, 1.3, 1.4, 1.3], vertical_alignment="bottom")
                            with p_col1:
                                cort_calib = st.number_input(
                                    "Cortinas:",
                                    min_value=1.0, max_value=20.0,
                                    value=float(cama_unica.get('Capacidad_Cortinas', 10.0)),
                                    step=0.5, key=f"calib_cort_{concat_u}"
                                )
                            with p_col2:
                                val_lin_init = float(cama_unica.get('Lineas', cama_unica.get('Capacidad_Cortinas', 10.0) * cama_unica.get('Lineas_Cortina', 21.3)))
                                lineas_calib = st.number_input(
                                    "Líneas Totales:",
                                    min_value=10.0, max_value=800.0,
                                    value=val_lin_init,
                                    step=1.0, key=f"calib_lineas_{concat_u}"
                                )
                            lin_cort_calc = round((lineas_calib / cort_calib), 2) if cort_calib > 0 else 0.0
                            with p_col3:
                                st.metric(
                                    label="Lín / Cortina (Automático):",
                                    value=f"{lin_cort_calc:.2f}",
                                    help="Ratio técnico calculado automáticamente como Líneas Totales / Cortinas."
                                )
                            with p_col4:
                                if st.button("💾 Guardar Calibración", key=f"btn_calib_{concat_u}", width="stretch"):
                                    res_calib = actualizar_geometria_cama_en_db(concat_u, cort_calib, lin_cort_calc, lineas=lineas_calib)
                                    if res_calib.get("status") == "success":
                                        if "df_informacion_camas" in st.session_state:
                                            del st.session_state["df_informacion_camas"]
                                        if "df_camas_disp" in st.session_state:
                                            del st.session_state["df_camas_disp"]
                                        st.success(res_calib["message"])
                                        st.rerun()
                                    else:
                                        st.error(res_calib.get("message", "Error al calibrar"))"""

new_calib_exp = """                        with st.expander(f"📐 Parametrización y Calibración Física de la Cama {cama_unica['cod_cama']}", expanded=False):
                            tiene_medicion_real = pd.notnull(cama_unica.get('Lineas')) and float(cama_unica.get('Lineas', 0)) > 0
                            if tiene_medicion_real:
                                st.success(f"📋 **Valores Registrados en Base de Datos:** Esta cama tiene medición física oficial guardada en el plano.")
                            else:
                                st.info(f"💡 **Valores Estándar del Bloque:** Esta cama aún no tiene medición individual; muestra el estándar por defecto del bloque.")

                            p_col1, p_col2, p_col3, p_col4 = st.columns([1.2, 1.3, 1.4, 1.3], vertical_alignment="bottom")
                            with p_col1:
                                cort_calib = st.number_input(
                                    "Cortinas:",
                                    min_value=1.0, max_value=20.0,
                                    value=float(cama_unica.get('Capacidad_Cortinas', 10.0)),
                                    step=0.5, key=f"calib_cort_{concat_u}",
                                    help="Total de cortinas físicas registradas para esta cama."
                                )
                            with p_col2:
                                val_lin_init = float(cama_unica.get('Lineas', cama_unica.get('Capacidad_Cortinas', 10.0) * cama_unica.get('Lineas_Cortina', 21.3)))
                                lineas_calib = st.number_input(
                                    "Líneas Totales:",
                                    min_value=10.0, max_value=800.0,
                                    value=val_lin_init,
                                    step=1.0, key=f"calib_lineas_{concat_u}",
                                    help="Conteo total de líneas en campo. Si se modifica, el ratio líneas/cortina se calcula automáticamente."
                                )
                            lin_cort_calc = round((lineas_calib / cort_calib), 2) if cort_calib > 0 else 0.0
                            with p_col3:
                                st.metric(
                                    label="Lín / Cortina (Automático):",
                                    value=f"{lin_cort_calc:.2f}",
                                    help="Ratio técnico calculado automáticamente como Líneas Totales / Cortinas."
                                )
                            with p_col4:
                                if st.button("💾 Guardar Calibración", key=f"btn_calib_{concat_u}", width="stretch"):
                                    res_calib = actualizar_geometria_cama_en_db(concat_u, cort_calib, lin_cort_calc, lineas=lineas_calib)
                                    if res_calib.get("status") == "success":
                                        if "df_informacion_camas" in st.session_state:
                                            del st.session_state["df_informacion_camas"]
                                        if "df_camas_disp" in st.session_state:
                                            del st.session_state["df_camas_disp"]
                                        st.success(res_calib["message"])
                                        st.rerun()
                                    else:
                                        st.error(res_calib.get("message", "Error al calibrar"))"""

assert old_calib_exp in content, "old_calib_exp not found in siembra_ui.py"
content = content.replace(old_calib_exp, new_calib_exp, 1)

with open('app/ui/siembra_ui.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("siembra_ui.py updated successfully!")

