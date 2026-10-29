import re

with open('app/ui/siembra_ui.py', 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Update Tab 1 label for Grupo (Flor)
content = content.replace(
    'filtro_flor = st.multiselect(\n            "Filtrar por tipo de flor:",',
    'filtro_flor = st.multiselect(\n            "Filtrar por Grupo (Flor):",'
)
content = content.replace(
    'placeholder="Todas las flores"',
    'placeholder="Todos los grupos (flores)"'
)

# 2. Update Step 1 in Subtab 3.1 to include "Filtrar por Grupo (Flor):"
old_step1 = """            # -----------------------------------------------------------------
            # PASO 1: SELECCIONAR LA VARIEDAD PROGRAMADA (CON SALDO DECRECIENTE)
            # -----------------------------------------------------------------
            st.markdown("")
            with st.container(border=True):
                st.markdown("<span style='font-size: 0.92rem; font-weight: 700; color: #1E293B;'>🌿 1. Seleccione la Variedad Programada para Registrar sus Camas</span>", unsafe_allow_html=True)

                c_v1, c_v2 = st.columns([1.5, 2.5], vertical_alignment="center")
                with c_v1:
                    fecha_labor_dia = st.date_input(
                        "📅 Fecha de Labor de Siembra:",
                        value=date.today(),
                        key=f"fecha_labor_val_{cod_sem_siembra}",
                        help="Fecha oficial en que la cuadrilla ejecutó el trasplante en campo."
                    )
                    fecha_labor_str = fecha_labor_dia.isoformat()

                with c_v2:
                    opciones_var_labels = []
                    for v in variedades_prog:
                        if v['saldo_pendiente'] <= 0 and v['plantas_programadas'] > 0:
                            lbl = f"✅ {v['variedad']} — 100% COMPLETADA ({v['plantas_sembradas']:,d} pl. | 0 pendientes)"
                        elif v['plantas_sembradas'] > 0:
                            lbl = f"⏳ {v['variedad']} — Saldo: {v['saldo_pendiente']:,d} pl. ({v['plantas_sembradas']:,d} sembradas / {v['plantas_programadas']:,d} enraizadas)"
                        else:
                            lbl = f"🌱 {v['variedad']} — Saldo: {v['saldo_pendiente']:,d} pl. (0% sembradas | {v['flor']} - {v['color']})"
                        opciones_var_labels.append(lbl)

                    var_sel_idx = st.selectbox(
                        "Variedad a Sembrar (Plan Semanal de Enraizamiento):",
                        options=range(len(variedades_prog)),
                        format_func=lambda idx: opciones_var_labels[idx],
                        key=f"sel_var_prog_{cod_sem_siembra}",
                        help="Seleccione la variedad programada. El saldo pendiente disminuye en tiempo real conforme se asignan camas."
                    )

                var_info_activa = variedades_prog[var_sel_idx]
                var_nombre_activo = var_info_activa['variedad']
                flor_activa = var_info_activa['flor']
                color_activo = var_info_activa['color']
                meta_pl_var = var_info_activa['plantas_programadas']
                meta_camas_var = var_info_activa['camas_programadas']
                pl_ejec_var = var_info_activa['plantas_sembradas']
                camas_ejec_var = var_info_activa['camas_sembradas']
                saldo_var_activo = var_info_activa['saldo_pendiente']
                pct_var_cumpl = var_info_activa['pct_cumplimiento']"""

new_step1 = """            # -----------------------------------------------------------------
            # PASO 1: SELECCIONAR LA VARIEDAD PROGRAMADA (CON FILTRO POR GRUPO/FLOR Y SALDO DECRECIENTE)
            # -----------------------------------------------------------------
            st.markdown("")
            with st.container(border=True):
                st.markdown("<span style='font-size: 0.92rem; font-weight: 700; color: #1E293B;'>🌿 1. Seleccione la Variedad Programada para Registrar sus Camas</span>", unsafe_allow_html=True)

                c_v_fecha, c_v_grp, c_v_sel = st.columns([1.1, 1.2, 2.7], vertical_alignment="bottom")
                with c_v_fecha:
                    fecha_labor_dia = st.date_input(
                        "📅 Fecha de Labor:",
                        value=date.today(),
                        key=f"fecha_labor_val_{cod_sem_siembra}",
                        help="Fecha oficial en que la cuadrilla ejecutó el trasplante en campo."
                    )
                    fecha_labor_str = fecha_labor_dia.isoformat()

                with c_v_grp:
                    grupos_disp = ["Todos los Grupos"] + sorted(list(set([v.get('flor', 'Estándar') for v in variedades_prog if v.get('flor')])))
                    grupo_sel = st.selectbox(
                        "Filtrar por Grupo (Flor):",
                        options=grupos_disp,
                        index=0,
                        key=f"flt_grupo_var_{cod_sem_siembra}",
                        help="Filtre el catálogo de variedades por Grupo o Tipo de Flor (Cushion, Daisy, etc.)"
                    )

                # Filtrar variedades según el Grupo seleccionado
                if grupo_sel != "Todos los Grupos":
                    variedades_filtradas = [v for v in variedades_prog if v.get('flor') == grupo_sel]
                else:
                    variedades_filtradas = variedades_prog

                with c_v_sel:
                    opciones_var_labels = []
                    for v in variedades_filtradas:
                        if v['saldo_pendiente'] <= 0 and v['plantas_programadas'] > 0:
                            lbl = f"✅ {v['variedad']} — 100% COMPLETADA ({v['plantas_sembradas']:,d} pl. | 0 pendientes)"
                        elif v['plantas_sembradas'] > 0:
                            lbl = f"⏳ {v['variedad']} — Saldo: {v['saldo_pendiente']:,d} pl. ({v['plantas_sembradas']:,d} sembradas / {v['plantas_programadas']:,d} enraizadas)"
                        else:
                            lbl = f"🌱 {v['variedad']} — Saldo: {v['saldo_pendiente']:,d} pl. (0% sembradas | {v['flor']} - {v['color']})"
                        opciones_var_labels.append(lbl)

                    var_sel_idx = st.selectbox(
                        "Variedad a Sembrar (Plan Semanal de Enraizamiento):",
                        options=range(len(variedades_filtradas)),
                        format_func=lambda idx: opciones_var_labels[idx],
                        key=f"sel_var_prog_{cod_sem_siembra}_{grupo_sel}",
                        help="Seleccione la variedad programada. El saldo pendiente disminuye en tiempo real conforme se asignan camas."
                    )

                var_info_activa = variedades_filtradas[var_sel_idx]
                var_nombre_activo = var_info_activa['variedad']
                flor_activa = var_info_activa['flor']
                color_activo = var_info_activa['color']
                meta_pl_var = var_info_activa['plantas_programadas']
                meta_camas_var = var_info_activa['camas_programadas']
                pl_ejec_var = var_info_activa['plantas_sembradas']
                camas_ejec_var = var_info_activa['camas_sembradas']
                saldo_var_activo = var_info_activa['saldo_pendiente']
                pct_var_cumpl = var_info_activa['pct_cumplimiento']"""

assert old_step1 in content, "old_step1 not found in content"
content = content.replace(old_step1, new_step1, 1)

# 3. Update Step 2 bed filters (Bloque + Lado + Nave)
old_step2_filters = """                col_flt_b, col_sel_camas = st.columns([1.2, 2.8], vertical_alignment="center")
                with col_flt_b:
                    bloques_unicos = ["Todos"] + sorted(list(set([c['Bloque'] for c in camas_disponibles])))
                    filtro_b_sel = st.selectbox(
                        "Filtrar Bloque:",
                        options=bloques_unicos,
                        index=0,
                        key=f"flt_blq_asig_{cod_sem_siembra}"
                    )

                camas_candidatas = [
                    c for c in camas_disponibles
                    if (filtro_b_sel == "Todos" or c['Bloque'] == filtro_b_sel)
                ]"""

new_step2_filters = """                col_flt_b, col_flt_l, col_sel_camas = st.columns([1.1, 1.1, 2.8], vertical_alignment="center")
                with col_flt_b:
                    bloques_unicos = ["Todos"] + sorted(list(set([c['Bloque'] for c in camas_disponibles])))
                    filtro_b_sel = st.selectbox(
                        "Filtrar Bloque:",
                        options=bloques_unicos,
                        index=0,
                        key=f"flt_blq_asig_{cod_sem_siembra}"
                    )
                with col_flt_l:
                    filtro_l_sel = st.selectbox(
                        "Filtrar Lado:",
                        options=["Todos", "A", "B"],
                        index=0,
                        key=f"flt_lado_asig_{cod_sem_siembra}"
                    )

                camas_candidatas = [
                    c for c in camas_disponibles
                    if (filtro_b_sel == "Todos" or c['Bloque'] == filtro_b_sel)
                    and (filtro_l_sel == "Todos" or c['Lado'] == filtro_l_sel)
                ]"""

assert old_step2_filters in content, "old_step2_filters not found in content"
content = content.replace(old_step2_filters, new_step2_filters, 1)

# Also update the multiselect key to reflect filtro_l_sel
content = content.replace(
    'key=f"sel_camas_multi_{cod_sem_siembra}_{var_nombre_activo}_{filtro_b_sel}"',
    'key=f"sel_camas_multi_{cod_sem_siembra}_{var_nombre_activo}_{filtro_b_sel}_{filtro_l_sel}"'
)

# 4. Update the Calibration Expander: input Cortinas and Líneas Totales, calculate Líneas/Cortina automatically!
old_calib = """                    if len(camas_elegidas) == 1:
                        cama_unica = camas_elegidas[0]
                        concat_u = cama_unica['Concat']
                        with st.expander(f"📐 Parametrización y Calibración Física de la Cama {cama_unica['cod_cama']}", expanded=False):
                            st.caption("Si las cortinas o líneas/cortina no corresponden a la realidad de campo, calíbrelas aquí para guardarlas en la base de datos.")
                            p_col1, p_col2, p_col3 = st.columns([1.5, 1.5, 1.5], vertical_alignment="bottom")
                            with p_col1:
                                cort_calib = st.number_input(
                                    "Cortinas Totales de Cama:",
                                    min_value=1.0, max_value=20.0,
                                    value=float(cama_unica['Capacidad_Cortinas']) if cama_unica['Capacidad_Cortinas'] > 0 else 10.0,
                                    step=0.5, key=f"calib_cort_{concat_u}"
                                )
                            with p_col2:
                                lin_cort_calib = st.number_input(
                                    "Líneas por Cortina:",
                                    min_value=5.0, max_value=40.0,
                                    value=float(cama_unica['Lineas_Cortina']) if cama_unica['Lineas_Cortina'] > 0 else 21.3,
                                    step=0.1, key=f"calib_lincort_{concat_u}"
                                )
                            with p_col3:
                                if st.button("💾 Calibrar Cama", key=f"btn_calib_{concat_u}", width="stretch"):
                                    res_calib = actualizar_geometria_cama_en_db(concat_u, cort_calib, lin_cort_calib)
                                    if res_calib.get("status") == "success":
                                        if "df_informacion_camas" in st.session_state:
                                            del st.session_state["df_informacion_camas"]
                                        if "df_camas_disp" in st.session_state:
                                            del st.session_state["df_camas_disp"]
                                        st.success(res_calib["message"])
                                        st.rerun()
                                    else:
                                        st.error(res_calib.get("message", "Error al calibrar"))"""

new_calib = """                    if len(camas_elegidas) == 1:
                        cama_unica = camas_elegidas[0]
                        concat_u = cama_unica['Concat']
                        with st.expander(f"📐 Parametrización y Calibración Física de la Cama {cama_unica['cod_cama']}", expanded=False):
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

assert old_calib in content, "old_calib not found in content"
content = content.replace(old_calib, new_calib, 1)

# 5. In Plano Consolidado Semanal tab: add filter by Grupo (Flor), Bloque, Variedad
old_plano_tab = """            with tab_todo_plano:
                if df_ejec_actual.empty:
                    st.info("💡 No hay camas registradas para esta semana de siembra.")
                else:
                    cols_todo = ['Fecha_Siembra', 'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina', 'Plantas']
                    cols_todo = [c for c in cols_todo if c in df_ejec_actual.columns]
                    st.dataframe(df_ejec_actual[cols_todo], hide_index=True, width="stretch")"""

new_plano_tab = """            with tab_todo_plano:
                if df_ejec_actual.empty:
                    st.info("💡 No hay camas registradas para esta semana de siembra.")
                else:
                    c_f_pl1, c_f_pl2, c_f_pl3 = st.columns([1.3, 1.2, 1.5], vertical_alignment="bottom")
                    with c_f_pl1:
                        grps_plano = ["Todos los Grupos"] + sorted(list(df_ejec_actual['Flor'].dropna().unique()))
                        flt_grp_plano = st.selectbox("Filtrar por Grupo (Flor):", options=grps_plano, key=f"flt_pl_grp_{cod_sem_siembra}")
                    with c_f_pl2:
                        blqs_plano = ["Todos los Bloques"] + sorted(list(df_ejec_actual['Bloque'].dropna().unique()))
                        flt_blq_plano = st.selectbox("Filtrar por Bloque:", options=blqs_plano, key=f"flt_pl_blq_{cod_sem_siembra}")
                    with c_f_pl3:
                        vars_plano = ["Todas las Variedades"] + sorted(list(df_ejec_actual['Variedad'].dropna().unique()))
                        flt_var_plano = st.selectbox("Filtrar por Variedad:", options=vars_plano, key=f"flt_pl_var_{cod_sem_siembra}")

                    df_plano_view = df_ejec_actual.copy()
                    if flt_grp_plano != "Todos los Grupos":
                        df_plano_view = df_plano_view[df_plano_view['Flor'] == flt_grp_plano]
                    if flt_blq_plano != "Todos los Bloques":
                        df_plano_view = df_plano_view[df_plano_view['Bloque'] == flt_blq_plano]
                    if flt_var_plano != "Todas las Variedades":
                        df_plano_view = df_plano_view[df_plano_view['Variedad'] == flt_var_plano]

                    tot_pl_flt = int(pd.to_numeric(df_plano_view['Plantas'], errors='coerce').fillna(0).sum())
                    st.caption(f"Mostrando **{len(df_plano_view)} camas** ({tot_pl_flt:,d} plantas registradas)")

                    cols_todo = ['Fecha_Siembra', 'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina', 'Plantas']
                    cols_todo = [c for c in cols_todo if c in df_plano_view.columns]
                    st.dataframe(df_plano_view[cols_todo], hide_index=True, width="stretch")"""

assert old_plano_tab in content, "old_plano_tab not found in content"
content = content.replace(old_plano_tab, new_plano_tab, 1)

with open('app/ui/siembra_ui.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("apply_grupo_and_calib.py executed successfully!")

