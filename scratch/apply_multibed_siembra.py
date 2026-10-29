with open('app/ui/siembra_ui.py', 'r', encoding='utf-8') as f:
    content = f.read()

subtab_start = "        with subtab_rpa:"
subtab_end = "        # SUBPESTAÑA 3.2: PLANO FÍSICO DE CAMAS (CALIBRACIÓN CORTINAS Y LÍNEAS)"

assert subtab_start in content, "subtab_start not found"
assert subtab_end in content, "subtab_end not found"

idx_start = content.index(subtab_start)
idx_end = content.index(subtab_end)

new_subtab_code = '''        with subtab_rpa:
            # 1. Obtener disponibilidad física base desde la BD / Excel
            if "df_camas_disp" not in st.session_state:
                df_camas_disp, camas_ocupadas, df_disp_bloques = obtener_disponibilidad_camas_campo(df_camas_global)
                st.session_state["df_camas_disp"] = df_camas_disp
                st.session_state["camas_ocupadas"] = camas_ocupadas
                st.session_state["df_disp_bloques"] = df_disp_bloques
            else:
                df_camas_disp = st.session_state["df_camas_disp"]
                camas_ocupadas = st.session_state["camas_ocupadas"]
                df_disp_bloques = st.session_state["df_disp_bloques"]

            session_key_det = f"df_siem_det_{cod_sem_siembra}"

            # 2. Inicializar DataFrame de ejecución limpio si no existe
            if session_key_det not in st.session_state:
                df_hist_ini = cargar_detalle_ejecucion_siembra(cod_sem_siembra)
                if not df_hist_ini.empty:
                    st.session_state[session_key_det] = df_hist_ini.copy()
                else:
                    st.session_state[session_key_det] = pd.DataFrame(columns=[
                        'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Fecha_Siembra',
                        'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina',
                        'Plantas', 'Observaciones'
                    ])

            df_ejec_actual = st.session_state[session_key_det].copy().reset_index(drop=True)

            # 3. Calcular saldos reales de camas considerando lo registrado en la semana
            df_saldos_camas, camas_disponibles = calcular_disponibilidad_camas_con_saldos(
                df_camas_global, camas_ocupadas, df_ejec_actual
            )

            # 4. Obtener variedades programadas a partir del enraizamiento y calcular saldos dinámicos
            variedades_prog = obtener_variedades_programa_semanal(res_siembra)
            if not variedades_prog:
                variedades_prog = [{
                    'variedad': v, 'flor': map_var_flor.get(v, 'Estándar'), 'color': 'Mix',
                    'plantas_programadas': 0, 'camas_programadas': 0.0, 'bandejas_programadas': 0, 'bloque_sugerido': '01'
                } for v in variedades_opts]

            # Calcular balance decreciente de plántulas por variedad
            for v in variedades_prog:
                v_nom = v['variedad']
                v_meta = v['plantas_programadas']
                df_v = df_ejec_actual[df_ejec_actual['Variedad'] == v_nom]
                v_sem = int(pd.to_numeric(df_v['Plantas'], errors='coerce').fillna(0).sum()) if not df_v.empty else 0
                v['plantas_sembradas'] = v_sem
                v['camas_sembradas'] = len(df_v)
                v['saldo_pendiente'] = max(0, v_meta - v_sem)
                v['pct_cumplimiento'] = (v_sem / v_meta * 100.0) if v_meta > 0 else 0.0

            # 5. Tarjetas Fiori Horizon de Ejecución (122px)
            tot_pl_prog = kpis.get('total_plantas', 0)
            tot_camas_prog = kpis.get('total_camas', 0.0)

            tot_camas_ejec = len(df_ejec_actual[df_ejec_actual['Cama'].astype(str).str.strip().ne('')])
            tot_pl_ejec = int(pd.to_numeric(df_ejec_actual['Plantas'], errors='coerce').fillna(0).sum()) if tot_camas_ejec > 0 else 0
            pct_avance_pl = (tot_pl_ejec / tot_pl_prog * 100.0) if tot_pl_prog > 0 else 0.0

            camas_comp_count = len(df_ejec_actual[df_ejec_actual['Cama_Completa'].astype(str).str.lower().eq('si')])
            camas_parc_count = tot_camas_ejec - camas_comp_count

            vars_ejec_set = set(df_ejec_actual.loc[df_ejec_actual['Variedad'].astype(str).str.strip().ne(''), 'Variedad'].dropna().unique())
            vars_ejec_count = len(vars_ejec_set)
            vars_tot_prog = len(variedades_prog)

            k1_det, k2_det, k3_det = st.columns(3)
            with k1_det:
                col_bar_pl = "#047857" if pct_avance_pl >= 90 else ("#0070F2" if pct_avance_pl >= 40 else "#D97706")
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🌱 Plántulas Sembradas</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #ECFDF5; color: #047857;">Avance {pct_avance_pl:.1f}%</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {tot_pl_ejec:,d} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">/ {tot_pl_prog:,d} prog.</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: {min(100.0, pct_avance_pl):.1f}%; height: 100%; background-color: {col_bar_pl}; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Faltan por sembrar: <b>{max(0, tot_pl_prog - tot_pl_ejec):,d} plántulas</b>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with k2_det:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🚜 Camas Registradas</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #E8F4FD; color: #0070F2;">Semana S{cod_sem_siembra[2:]}</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {tot_camas_ejec} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">camas asignadas</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: {min(100.0, (tot_camas_ejec / tot_camas_prog * 100.0) if tot_camas_prog > 0 else 100.0):.1f}%; height: 100%; background-color: #0070F2; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Desglose: <b>{camas_comp_count} completas</b> | <b>{camas_parc_count} parciales</b>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            with k3_det:
                with st.container(border=True):
                    st.markdown(f"""
                    <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🏢 Variedades en Proceso</span>
                            <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 6px; border-radius: 4px; background: #F3E8FF; color: #7C3AED;">Enraizamiento W-3</span>
                        </div>
                        <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                            {vars_ejec_count} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">de {vars_tot_prog} programadas</small>
                        </div>
                        <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                            <div style="width: {(vars_ejec_count / vars_tot_prog * 100.0) if vars_tot_prog > 0 else 0.0:.1f}%; height: 100%; background-color: #7C3AED; border-radius: 3px;"></div>
                        </div>
                        <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                            Camas disponibles en finca: <b>{len(camas_disponibles)} camas</b>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            # -----------------------------------------------------------------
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
                pct_var_cumpl = var_info_activa['pct_cumplimiento']

                st.markdown(f"""
                <div style="background-color: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 6px; padding: 12px 16px; margin-top: 6px; display: flex; flex-wrap: wrap; gap: 16px; align-items: center; justify-content: space-between;">
                    <div>
                        <span style="font-size: 0.85rem; color: #64748B;">Especie Floral:</span>
                        <b style="font-size: 0.95rem; color: #047857; margin-left: 4px;">🌼 {flor_activa}</b>
                        <span style="margin-left: 12px; font-size: 0.85rem; color: #64748B;">Color:</span>
                        <b style="font-size: 0.90rem; color: #1E293B; margin-left: 4px;">🎨 {color_activo}</b>
                        <span style="margin-left: 12px; font-size: 0.85rem; color: #64748B;">Bloque Sugerido:</span>
                        <b style="font-size: 0.90rem; color: #0070F2; margin-left: 4px;">🏢 {var_info_activa.get('bloque_sugerido', '01')}</b>
                    </div>
                    <div style="display: flex; gap: 16px; align-items: center;">
                        <div>
                            <span style="font-size: 0.80rem; color: #64748B;">Total Enraizado:</span><br/>
                            <b style="font-size: 0.95rem; color: #1E293B;">{meta_pl_var:,d} pl. <small style="color: #64748B;">({meta_camas_var} c.)</small></b>
                        </div>
                        <div>
                            <span style="font-size: 0.80rem; color: #64748B;">Sembrado:</span><br/>
                            <b style="font-size: 0.95rem; color: #0070F2;">{pl_ejec_var:,d} pl. <small style="color: #64748B;">({camas_ejec_var} c. | {pct_var_cumpl:.1f}%)</small></b>
                        </div>
                        <div style="background-color: {'#ECFDF5' if saldo_var_activo > 0 else '#F1F5F9'}; padding: 4px 12px; border-radius: 6px; border: 1px solid {'#A7F3D0' if saldo_var_activo > 0 else '#CBD5E1'}; text-align: right;">
                            <span style="font-size: 0.76rem; font-weight: 600; color: {'#065F46' if saldo_var_activo > 0 else '#64748B'};">SALDO PENDIENTE:</span><br/>
                            <b style="font-size: 1.15rem; color: {'#047857' if saldo_var_activo > 0 else '#475569'};">{saldo_var_activo:,d} pl.</b>
                        </div>
                    </div>
                </div>
                """, unsafe_allow_html=True)

            # -----------------------------------------------------------------
            # PASO 2: ASIGNACIÓN DE CAMAS (INDIVIDUAL O EN BLOQUE / LOTE)
            # -----------------------------------------------------------------
            st.markdown("")
            with st.container(border=True):
                st.markdown(f"<span style='font-size: 0.92rem; font-weight: 700; color: #1E293B;'>🚜 2. Asignación de Camas para {var_nombre_activo} (Individual o Siembra en Bloque)</span>", unsafe_allow_html=True)

                col_flt_b, col_sel_camas = st.columns([1.2, 2.8], vertical_alignment="center")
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
                ]

                # Selector por Rango Rápido en Bloque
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
                            key=f"sel_camas_multi_{cod_sem_siembra}_{var_nombre_activo}_{filtro_b_sel}"
                        )

                if camas_elegidas:
                    # Si solo se seleccionó una cama, habilitar el calibrador físico si se requiere
                    if len(camas_elegidas) == 1:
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
                                        st.error(res_calib.get("message", "Error al calibrar"))

                    # Parámetros de labor aplicados al lote de camas
                    c_in1, c_in2, c_in3, c_in4 = st.columns([1.2, 1.2, 1.2, 1.4], vertical_alignment="bottom")

                    # Detección agronómica de densidad: si alguna cama tiene líneas altas (>250 líneas)
                    tiene_camas_altas = any(c['Lineas_Cortina'] > 26.0 for c in camas_elegidas)
                    densidad_sugerida = 17 if tiene_camas_altas else 24

                    with c_in1:
                        densidad_pl_linea = st.number_input(
                            "Pl / Línea (Campo):",
                            min_value=12,
                            max_value=36,
                            value=densidad_sugerida,
                            step=1,
                            key=f"pl_linea_in_batch_{cod_sem_siembra}_{var_nombre_activo}",
                            help="Dato real de densidad sembrada en campo. Para camas con más de 250 líneas se recomienda 16 o 17 pl/línea para no exceder ~4,600 plántulas."
                        )

                    with c_in2:
                        todas_libres = all(c['Estado'] == 'Libre' for c in camas_elegidas)
                        es_cama_completa = st.selectbox(
                            "¿Camas Completas?:",
                            options=["Si", "No"],
                            index=0 if todas_libres else 1,
                            key=f"cama_comp_in_batch_{cod_sem_siembra}_{var_nombre_activo}",
                            help="Si selecciona 'Si', cada cama toma todo su saldo restante disponible."
                        )

                    with c_in3:
                        if es_cama_completa == "Si":
                            st.text_input(
                                "Cortinas a Sembrar:",
                                value="Todo el saldo por cama",
                                disabled=True,
                                key=f"cort_disp_txt_batch_{cod_sem_siembra}"
                            )
                            cortinas_manual = None
                        else:
                            cortinas_manual = st.number_input(
                                "Cortinas por Cama:",
                                min_value=0.5,
                                max_value=10.0,
                                value=5.0,
                                step=0.5,
                                key=f"cort_parc_in_batch_{cod_sem_siembra}",
                                help="Ingrese las cortinas a sembrar por cama (se acota al saldo de cada una)."
                            )

                    # Cálculo en vivo para cada cama seleccionada
                    detalles_calculo = []
                    total_plantas_lote = 0
                    camas_con_sobredensidad = []

                    for c in camas_elegidas:
                        saldo_c = float(c['Saldo_Cortinas'])
                        lin_c = float(c['Lineas_Cortina'])
                        if es_cama_completa == "Si":
                            cort_c = saldo_c
                        else:
                            cort_c = min(float(cortinas_manual or 5.0), saldo_c)

                        pl_c = int(float(lin_c) * float(cort_c) * int(densidad_pl_linea))
                        total_plantas_lote += pl_c
                        llena_c = (cort_c >= (saldo_c - 0.001))

                        if pl_c > 5400:
                            camas_con_sobredensidad.append(f"{c['cod_cama']} ({pl_c:,d} pl.)")

                        detalles_calculo.append({
                            'cama_obj': c,
                            'cortinas': cort_c,
                            'lineas_cortina': lin_c,
                            'plantas': pl_c,
                            'llena': llena_c
                        })

                    # Control para no registrar más de lo enraizado
                    variedad_completada = (saldo_var_activo <= 0 and meta_pl_var > 0)
                    excede_enraizado = (total_plantas_lote > saldo_var_activo and saldo_var_activo > 0)

                    permitir_excedente = False
                    if excede_enraizado or variedad_completada:
                        if variedad_completada:
                            st.warning(f"⛔ **Variedad 100% Completada:** Ya se sembraron las {meta_pl_var:,d} plántulas enraizadas para {var_nombre_activo}.")
                        else:
                            st.warning(f"⚠️ **Exceso sobre lo Enraizado:** El lote calcula **{total_plantas_lote:,d} plántulas**, superando el saldo disponible (**{saldo_var_activo:,d} pl.**) en {total_plantas_lote - saldo_var_activo:,d} pl.")
                        permitir_excedente = st.checkbox("Autorizar registro de plántulas adicionales sobre el programa de enraizamiento", value=False, key=f"chk_exced_batch_{cod_sem_siembra}")

                    with c_in4:
                        btn_deshabilitado = (variedad_completada and not permitir_excedente) or (excede_enraizado and not permitir_excedente)
                        btn_asignar = st.button(
                            f"➕ Asignar Lote ({len(camas_elegidas)} camas)",
                            type="primary",
                            disabled=btn_deshabilitado,
                            width="stretch",
                            key=f"btn_asig_batch_{cod_sem_siembra}_{var_nombre_activo}",
                            help=f"Registra {len(camas_elegidas)} camas con un total de {total_plantas_lote:,d} plantas para {var_nombre_activo}."
                        )

                    # Advertencia agronómica si alguna cama excede la capacidad normal de ~5,200 pl.
                    if camas_con_sobredensidad:
                        st.info(f"💡 **Recomendación Agronómica de Campo:** Las siguientes camas calculan más de 5,400 plántulas: **{', '.join(camas_con_sobredensidad)}**. "
                                f"Debido a que cuentan con más de 250 líneas físicas, en campo se utiliza **16 o 17 pl/línea** para mantener la densidad estándar de ~4,600 a 4,900 plántulas.")

                    prom_cama = total_plantas_lote // len(camas_elegidas) if camas_elegidas else 0
                    st.markdown(f"""
                    <div style="font-size: 0.82rem; color: #334155; margin-top: 6px;">
                        🧮 <b>Resumen del Lote:</b> <b>{len(camas_elegidas)} camas seleccionadas</b> = <b style="color: #047857; font-size: 0.95rem;">{total_plantas_lote:,d} plántulas totales</b> (Promedio: {prom_cama:,d} pl/cama) | Fórmula Oficial RPA: INT( Lín/cort × Cortinas × Pl/Línea )
                    </div>
                    """, unsafe_allow_html=True)

                    if btn_asignar:
                        nuevas_filas = []
                        for d in detalles_calculo:
                            c_item = d['cama_obj']
                            nuevas_filas.append({
                                'Bloque': c_item['Bloque'],
                                'Lado': c_item['Lado'],
                                'Cama': c_item['Cama'],
                                'Flor': flor_activa,
                                'Variedad': var_nombre_activo,
                                'Fecha_Siembra': fecha_labor_str,
                                'Cama_Completa': "Si" if d['llena'] else "No",
                                'Plantas_Linea': int(densidad_pl_linea),
                                'Cortinas': float(d['cortinas']),
                                'Lineas_Cortina': float(d['lineas_cortina']),
                                'Plantas': int(d['plantas']),
                                'Observaciones': 'Siembra en bloque' if len(camas_elegidas) > 1 else ''
                            })
                        df_nueva_lista = pd.concat([df_ejec_actual, pd.DataFrame(nuevas_filas)], ignore_index=True)
                        st.session_state[session_key_det] = df_nueva_lista
                        if f"selected_camas_batch_{cod_sem_siembra}" in st.session_state:
                            del st.session_state[f"selected_camas_batch_{cod_sem_siembra}"]
                        st.success(f"✅ Se asignaron exitosamente {len(camas_elegidas)} camas a {var_nombre_activo} ({total_plantas_lote:,d} plantas). Saldo de variedad actualizado.")
                        st.rerun()

            # -----------------------------------------------------------------
            # PASO 3: TABLA DE CAMAS REGISTRADAS Y CONSOLIDADO DE LA SEMANA
            # -----------------------------------------------------------------
            st.markdown("")
            df_var_ejec_actual = df_ejec_actual[df_ejec_actual['Variedad'] == var_nombre_activo]
            tab_var_camas, tab_todo_plano = st.tabs([
                f"📋 Camas de {var_nombre_activo} ({len(df_var_ejec_actual)} camas | {pl_ejec_var:,d} pl.)",
                f"🌐 Plano Consolidado Semanal ({len(df_ejec_actual)} camas registradas)"
            ])

            with tab_var_camas:
                if df_var_ejec_actual.empty:
                    st.info(f"💡 Aún no se han asignado camas para **{var_nombre_activo}** en esta semana. Seleccione una o varias camas en el paso 2 y presione '➕ Asignar Lote'.")
                else:
                    cols_ver = ['Bloque', 'Lado', 'Cama', 'Fecha_Siembra', 'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina', 'Plantas']
                    cols_ver = [c for c in cols_ver if c in df_var_ejec_actual.columns]
                    st.dataframe(df_var_ejec_actual[cols_ver], hide_index=True, width="stretch")

                    c_del1, c_del2 = st.columns([3.0, 1.0])
                    with c_del2:
                        if st.button(f"🗑️ Limpiar Camas de {var_nombre_activo}", type="secondary", width="stretch", key=f"btn_clear_{var_nombre_activo}"):
                            df_restante = df_ejec_actual[df_ejec_actual['Variedad'] != var_nombre_activo].copy()
                            st.session_state[session_key_det] = df_restante
                            st.success(f"Camas de {var_nombre_activo} eliminadas.")
                            st.rerun()

            with tab_todo_plano:
                if df_ejec_actual.empty:
                    st.info("💡 No hay camas registradas para esta semana de siembra.")
                else:
                    cols_todo = ['Fecha_Siembra', 'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina', 'Plantas']
                    cols_todo = [c for c in cols_todo if c in df_ejec_actual.columns]
                    st.dataframe(df_ejec_actual[cols_todo], hide_index=True, width="stretch")

            # -----------------------------------------------------------------
            # PASO 4: BOTONERA DE GUARDADO, LIMPIEZA Y EMISIÓN PARA ROBOT RPA
            # -----------------------------------------------------------------
            st.markdown("")
            c_chk_sav, c_btn_sav, c_btn_rpa, c_btn_clean = st.columns([1.8, 1.0, 1.2, 1.0], vertical_alignment="center")

            with c_chk_sav:
                confirma_guardado = st.checkbox(
                    "🔒 **Confirmación:** Autorizo la fusión segura de la ejecución en la base de datos.",
                    value=False,
                    key=f"chk_confirma_siem_{cod_sem_siembra}",
                    help="Habilita el guardado asegurando que las camas no se dupliquen ni sobreescriban días previos de la semana."
                )

            with c_btn_sav:
                btn_save_act = st.button(
                    "💾 Guardar",
                    type="primary" if confirma_guardado else "secondary",
                    disabled=not confirma_guardado,
                    width="stretch",
                    key=f"btn_save_beds_{cod_sem_siembra}"
                )

            with c_btn_rpa:
                btn_rpa_act = st.button(
                    "🚀 Emitir RPA",
                    type="primary",
                    width="stretch",
                    key=f"btn_gen_rpa_main_{cod_sem_siembra}",
                    help="Genera el archivo oficial de ingesta para el robot RPA."
                )

            with c_btn_clean:
                btn_clean_all = st.button(
                    "🧹 Limpiar Todo",
                    type="secondary",
                    width="stretch",
                    key=f"btn_clean_all_beds_{cod_sem_siembra}",
                    help="Borra las siembras de prueba registradas para reiniciar la semana limpia."
                )

            if btn_clean_all:
                st.session_state[session_key_det] = pd.DataFrame(columns=[
                    'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad', 'Fecha_Siembra',
                    'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina',
                    'Plantas', 'Observaciones'
                ])
                cols_vacias = [
                    'Semana_Siembra', 'Fecha_Siembra', 'Bloque', 'Lado', 'Cama', 'Flor', 'Variedad',
                    'Cama_Completa', 'Plantas_Linea', 'Cortinas', 'Lineas_Cortina', 'Plantas',
                    'Observaciones', 'Fecha_Registro'
                ]
                pd.DataFrame(columns=cols_vacias).to_csv(ARCHIVO_EJECUCION_REAL_SIEMBRA_DETALLE, index=False, encoding='utf-8')
                try:
                    from app.core.database import SessionLocal
                    from app.models.models import EjecucionSiembraDetalle
                    db_cl = SessionLocal()
                    db_cl.query(EjecucionSiembraDetalle).delete()
                    db_cl.commit()
                    db_cl.close()
                except Exception:
                    pass
                if "df_camas_disp" in st.session_state:
                    del st.session_state["df_camas_disp"]
                st.success("🧹 Registro de siembras de la semana limpiado por completo.")
                st.rerun()

            if btn_save_act:
                filas_guardar = df_ejec_actual[
                    df_ejec_actual['Cama'].astype(str).str.strip().ne('') &
                    df_ejec_actual['Variedad'].astype(str).str.strip().ne('')
                ].copy()

                if filas_guardar.empty:
                    st.warning("⚠️ No hay camas registradas para guardar.")
                else:
                    res_det = guardar_detalle_ejecucion_siembra(cod_sem_siembra, filas_guardar)
                    if res_det.get("status") == "success":
                        if "df_camas_disp" in st.session_state:
                            del st.session_state["df_camas_disp"]
                        st.success(f"✅ {res_det['message']}")
                        st.rerun()
                    else:
                        st.error(f"❌ Error al guardar: {res_det.get('message', 'Error desconocido')}")

            if btn_rpa_act:
                filas_rpa = df_ejec_actual[
                    df_ejec_actual['Cama'].astype(str).str.strip().ne('') &
                    df_ejec_actual['Variedad'].astype(str).str.strip().ne('')
                ].copy()

                if filas_rpa.empty:
                    st.error("⛔ No hay camas registradas para generar el archivo del robot.")
                else:
                    df_proc, m_proc = verificar_y_completar_detalle_siembra(
                        filas_rpa, df_camas_global, {v['variedad']: v['flor'] for v in variedades_prog},
                        fecha_labor_str, dict_ocupadas=camas_ocupadas
                    )
                    res_rpa = generar_archivo_rpa_siembras(df_proc)
                    if res_rpa.get("status") == "success":
                        guardar_detalle_ejecucion_siembra(cod_sem_siembra, df_proc)
                        st.success(f"🎉 **¡Archivo oficial RPA generado exitosamente!** ({res_rpa['num_registros']} camas procesadas)")
                        if res_rpa.get("ruta_guardada"):
                            st.info(f"📂 **Depositado en SharePoint:** `{res_rpa.get('ruta_guardada') or RUTA_SHAREPOINT_SIEMBRAS}`.")

                        st.download_button(
                            label=f"⬇️ Descargar Copia ({res_rpa['nombre_archivo']})",
                            data=res_rpa['bytes'],
                            file_name=res_rpa['nombre_archivo'],
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            key=f"btn_down_rpa_{cod_sem_siembra}",
                            type="primary"
                        )
                    else:
                        st.error(f"❌ Error al generar archivo RPA: {res_rpa.get('message', 'Error desconocido')}")
'''

content_updated = content[:idx_start] + new_subtab_code + "\n\n" + content[idx_end:]

with open('app/ui/siembra_ui.py', 'w', encoding='utf-8') as f:
    f.write(content_updated)

print("Subtab 3.1 with multi-bed block planting updated successfully!")

