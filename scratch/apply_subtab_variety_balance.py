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
                            <b style="font-size: 0.95rem; color: #1E293B;">{meta_pl_var:,d} pl.</b>
                        </div>
                        <div>
                            <span style="font-size: 0.80rem; color: #64748B;">Sembrado:</span><br/>
                            <b style="font-size: 0.95rem; color: #0070F2;">{pl_ejec_var:,d} pl. ({camas_ejec_var} camas)</b>
                        </div>
                        <div style="background-color: {'#ECFDF5' if saldo_var_activo > 0 else '#F1F5F9'}; padding: 4px 12px; border-radius: 6px; border: 1px solid {'#A7F3D0' if saldo_var_activo > 0 else '#CBD5E1'}; text-align: right;">
                            <span style="font-size: 0.76rem; font-weight: 600; color: {'#065F46' if saldo_var_activo > 0 else '#64748B'};">SALDO PENDIENTE:</span><br/>
                            <b style="font-size: 1.15rem; color: {'#047857' if saldo_var_activo > 0 else '#475569'};">{saldo_var_activo:,d} pl.</b>
                        </div>
                    </div>
                </div>
                """, unsafe_allow_html=True)

            # -----------------------------------------------------------------
            # PASO 2: ASIGNACIÓN CAMA A CAMA PARA LA VARIEDAD SELECCIONADA
            # -----------------------------------------------------------------
            st.markdown("")
            with st.container(border=True):
                st.markdown(f"<span style='font-size: 0.92rem; font-weight: 700; color: #1E293B;'>🚜 2. Asignar Cama a Cama para {var_nombre_activo}</span>", unsafe_allow_html=True)

                col_flt_b, col_sel_cama = st.columns([1.2, 2.8], vertical_alignment="center")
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

                if not camas_candidatas:
                    st.warning("⚠️ No hay camas libres o parciales con saldo disponible en el bloque seleccionado.")
                    cama_obj_elegida = None
                else:
                    with col_sel_cama:
                        cama_obj_elegida = st.selectbox(
                            "Seleccione Cama Libre o Parcial Disponible:",
                            options=camas_candidatas,
                            format_func=lambda c: c['label'],
                            key=f"sel_cama_cand_{cod_sem_siembra}_{var_nombre_activo}"
                        )

                if cama_obj_elegida:
                    concat_cama = cama_obj_elegida['Concat']
                    cap_cort = float(cama_obj_elegida['Capacidad_Cortinas'])
                    saldo_cort = float(cama_obj_elegida['Saldo_Cortinas'])
                    lin_cort_cama = float(cama_obj_elegida['Lineas_Cortina'])
                    estado_cama = cama_obj_elegida['Estado']

                    with st.expander(f"📐 Parametrización y Calibración Física de la Cama {cama_obj_elegida['cod_cama']}", expanded=False):
                        st.caption("Si las cortinas o líneas/cortina no están parametrizadas o cambiaron en campo, calíbrelas aquí para guardarlas en la base de datos.")
                        p_col1, p_col2, p_col3 = st.columns([1.5, 1.5, 1.5], vertical_alignment="bottom")
                        with p_col1:
                            cort_calib = st.number_input(
                                "Cortinas Totales de Cama:",
                                min_value=1.0,
                                max_value=20.0,
                                value=float(cap_cort) if cap_cort > 0 else 10.0,
                                step=0.5,
                                key=f"calib_cort_{concat_cama}"
                            )
                        with p_col2:
                            lin_cort_calib = st.number_input(
                                "Líneas por Cortina:",
                                min_value=5.0,
                                max_value=40.0,
                                value=float(lin_cort_cama) if lin_cort_cama > 0 else 21.3,
                                step=0.1,
                                key=f"calib_lincort_{concat_cama}"
                            )
                        with p_col3:
                            if st.button("💾 Calibrar Cama", key=f"btn_calib_{concat_cama}", width="stretch"):
                                res_calib = actualizar_geometria_cama_en_db(concat_cama, cort_calib, lin_cort_calib)
                                if res_calib.get("status") == "success":
                                    if "df_informacion_camas" in st.session_state:
                                        del st.session_state["df_informacion_camas"]
                                    if "df_camas_disp" in st.session_state:
                                        del st.session_state["df_camas_disp"]
                                    st.success(res_calib["message"])
                                    st.rerun()
                                else:
                                    st.error(res_calib.get("message", "Error al calibrar"))

                    c_in1, c_in2, c_in3, c_in4 = st.columns([1.2, 1.2, 1.2, 1.4], vertical_alignment="bottom")

                    with c_in1:
                        densidad_pl_linea = st.number_input(
                            "Pl / Línea (Campo):",
                            min_value=12,
                            max_value=36,
                            value=24,
                            step=1,
                            key=f"pl_linea_in_{concat_cama}",
                            help="Dato real de densidad sembrada en campo reportada por la cuadrilla (comúnmente 16, 17, 20 o 24 según variedad)."
                        )

                    with c_in2:
                        es_cama_completa = st.selectbox(
                            "¿Cama Completa?:",
                            options=["Si", "No"],
                            index=0 if estado_cama == 'Libre' else 1,
                            key=f"cama_comp_in_{concat_cama}",
                            help="Si selecciona 'Si', se asigna todo el saldo restante de la cama."
                        )

                    with c_in3:
                        if es_cama_completa == "Si":
                            cortinas_a_sembrar = saldo_cort
                            st.text_input(
                                "Cortinas a Sembrar:",
                                value=f"{cortinas_a_sembrar:.1f} (Todo el saldo)",
                                disabled=True,
                                key=f"cort_disp_txt_{concat_cama}"
                            )
                        else:
                            cortinas_a_sembrar = st.number_input(
                                "Cortinas a Sembrar:",
                                min_value=0.5,
                                max_value=float(saldo_cort),
                                value=min(5.0, float(saldo_cort)),
                                step=0.5,
                                key=f"cort_parc_in_{concat_cama}",
                                help=f"Ingrese las cortinas reales sembradas (Máximo disponible: {saldo_cort:.1f})"
                            )

                    # Cálculo exacto de plantas conforme a la fórmula oficial de Siembras RPA
                    plantas_calculadas = int(float(lin_cort_cama) * float(cortinas_a_sembrar) * int(densidad_pl_linea))

                    # Control para no registrar más de lo enraizado
                    variedad_completada = (saldo_var_activo <= 0 and meta_pl_var > 0)
                    excede_enraizado = (plantas_calculadas > saldo_var_activo and saldo_var_activo > 0)

                    permitir_excedente = False
                    if excede_enraizado or variedad_completada:
                        cort_sug = max(0.5, round(saldo_var_activo / (lin_cort_cama * densidad_pl_linea), 1)) if saldo_var_activo > 0 else 0.0
                        if variedad_completada:
                            st.warning(f"⛔ **Variedad 100% Completada:** Ya se sembraron las {meta_pl_var:,d} plántulas enraizadas para {var_nombre_activo}.")
                        else:
                            st.warning(f"⚠️ **Exceso sobre lo Enraizado:** Esta cama calcula **{plantas_calculadas:,d} plántulas**, superando el saldo disponible (**{saldo_var_activo:,d} pl.**). "
                                       f"Para saldar exactamente sin exceder, siembre **{cort_sug:.1f} cortinas**.")
                        permitir_excedente = st.checkbox("Autorizar registro de plántulas adicionales sobre el programa de enraizamiento", value=False, key=f"chk_exced_{concat_cama}")

                    with c_in4:
                        btn_deshabilitado = (variedad_completada and not permitir_excedente) or (excede_enraizado and not permitir_excedente)
                        btn_asignar = st.button(
                            "➕ Asignar Cama",
                            type="primary",
                            disabled=btn_deshabilitado,
                            width="stretch",
                            key=f"btn_asig_cama_{concat_cama}_{var_nombre_activo}",
                            help=f"Registra esta cama con {plantas_calculadas:,d} plantas para {var_nombre_activo}."
                        )

                    quedara_llena = (cortinas_a_sembrar >= (saldo_cort - 0.001))
                    alerta_bloqueo = "🔒 **Esta cama completará el 100% de su capacidad y quedará bloqueada para futuras siembras.**" if quedara_llena else f"ℹ️ Esta cama quedará con un saldo de **{saldo_cort - cortinas_a_sembrar:.1f} cortinas** disponible para otra variedad."
                    st.markdown(f"""
                    <div style="font-size: 0.82rem; color: #334155; margin-top: 6px;">
                        🧮 <b>Fórmula Oficial RPA:</b> INT( {lin_cort_cama:.2f} lín/cort × {cortinas_a_sembrar:.1f} cortinas × {densidad_pl_linea} pl/lín ) = <b style="color: #047857; font-size: 0.90rem;">{plantas_calculadas:,d} plantas</b> | {alerta_bloqueo}
                    </div>
                    """, unsafe_allow_html=True)

                    if btn_asignar:
                        nueva_fila = {
                            'Bloque': cama_obj_elegida['Bloque'],
                            'Lado': cama_obj_elegida['Lado'],
                            'Cama': cama_obj_elegida['Cama'],
                            'Flor': flor_activa,
                            'Variedad': var_nombre_activo,
                            'Fecha_Siembra': fecha_labor_str,
                            'Cama_Completa': "Si" if quedara_llena else "No",
                            'Plantas_Linea': int(densidad_pl_linea),
                            'Cortinas': float(cortinas_a_sembrar),
                            'Lineas_Cortina': float(lin_cort_cama),
                            'Plantas': int(plantas_calculadas),
                            'Observaciones': ''
                        }
                        df_nueva_lista = pd.concat([df_ejec_actual, pd.DataFrame([nueva_fila])], ignore_index=True)
                        st.session_state[session_key_det] = df_nueva_lista
                        st.success(f"✅ Cama {cama_obj_elegida['cod_cama']} asignada exitosamente a {var_nombre_activo} ({plantas_calculadas:,d} plantas). Saldo restante de variedad actualizado.")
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
                    st.info(f"💡 Aún no se han asignado camas para **{var_nombre_activo}** en esta semana. Seleccione una cama en el paso 2 y presione '➕ Asignar Cama'.")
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
                # Limpiar archivo y SQLite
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

print("Subtab 3.1 updated with variety balance and clean tool successfully!")

