import streamlit as st
import pandas as pd
from app.models.models import DistribucionMVA, Variedad, FastTrackMVA
from sqlalchemy.orm import Session
from app.ui.styles import render_fiori_table_html

def render_actas_module(db: Session):
    finca_global = "CH"

    # Cargar registros de la base de datos
    dist_records = db.query(DistribucionMVA).filter(DistribucionMVA.finca.in_([finca_global, "ALL"])).all()
    ft_records = db.query(FastTrackMVA).filter(FastTrackMVA.finca.in_([finca_global, "ALL", "Todas las fincas"])).all()
    todas_variedades = db.query(Variedad).all()

    temporadas = sorted(list(set([r.temporada for r in dist_records])))
    if not temporadas:
        temporadas = ["EVERYDAY"]

    # Cálculo de métricas para tarjetas ejecutivas
    num_temporadas = len(temporadas)
    vars_mva_set = set([r.variedad_nombre for r in dist_records if r.variedad_nombre])
    num_vars_mva = len(vars_mva_set)
    num_fasttrack = len(ft_records)

    # Validar balance global de porcentajes (Flor + Color)
    desbalances = 0
    if dist_records:
        df_audit = pd.DataFrame([{
            "temporada": r.temporada,
            "flor": r.flor,
            "color": r.color,
            "pct": (r.porcentaje or 0.0) * 100.0
        } for r in dist_records])
        if not df_audit.empty:
            grp_audit = df_audit.groupby(["temporada", "flor", "color"])["pct"].sum().reset_index()
            desbalances = len(grp_audit[abs(grp_audit["pct"] - 100.0) > 0.1])

    lbl_bal = "100% Equilibrado" if desbalances == 0 else f"{desbalances} desbalances"
    bg_bal = "#ECFDF5" if desbalances == 0 else "#FFFBEB"
    col_bal = "#047857" if desbalances == 0 else "#D97706"
    sub_bal = "Todas las mezclas suman 100%" if desbalances == 0 else "Revisar sumas por Flor/Color"

    # 4 TARJETAS EJECUTIVAS HOMOGÉNEAS (122PX)
    st.markdown("#### 📄 Matriz de Distribución de Material Vegetal (MVA) y Fast Track")
    st.caption("Parametrización oficial de mezclas varietales y portafolio de novedades genéticas para proyección agronómica.")

    c_m1, c_m2, c_m3, c_m4 = st.columns(4)

    with c_m1:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🏆 Temporadas MVA</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #E8F4FD; color: #0057D2;">Activas</span>
                </div>
                <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {num_temporadas} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">temporadas</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: 100%; height: 100%; background-color: #0057D2; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    Matrices comerciales configuradas
                </div>
            </div>
            """, unsafe_allow_html=True)

    with c_m2:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🧬 Variedades en Matriz</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #F1F5F9; color: #475569;">Portafolio</span>
                </div>
                <div style="font-size: 1.45rem; font-weight: 700; color: #131E29; line-height: 1.2;">
                    {num_vars_mva} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">variedades</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: 100%; height: 100%; background-color: #64748B; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    Participación en mezclas comerciales
                </div>
            </div>
            """, unsafe_allow_html=True)

    with c_m3:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">⚖️ Balance de Mezcla</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: {bg_bal}; color: {col_bal};">{lbl_bal}</span>
                </div>
                <div style="font-size: 1.45rem; font-weight: 700; color: {col_bal}; line-height: 1.2;">
                    100.0% <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">por Flor/Color</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: 100%; height: 100%; background-color: {col_bal}; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    {sub_bal}
                </div>
            </div>
            """, unsafe_allow_html=True)

    with c_m4:
        with st.container(border=True):
            st.markdown(f"""
            <div style="min-height: 122px; height: 122px; display: flex; flex-direction: column; justify-content: space-between;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-size: 0.80rem; font-weight: 600; color: #475569;">🚀 Variedades Fast Track</span>
                    <span style="font-size: 0.70rem; font-weight: 600; padding: 2px 5px; border-radius: 4px; background: #FEF3C7; color: #B45309;">En Prueba</span>
                </div>
                <div style="font-size: 1.45rem; font-weight: 700; color: #B45309; line-height: 1.2;">
                    {num_fasttrack} <small style="font-size: 0.74rem; font-weight: 400; color: #64748B;">variedades</small>
                </div>
                <div style="width: 100%; height: 6px; background-color: #EDF0F2; border-radius: 3px; overflow: hidden;">
                    <div style="width: 100%; height: 100%; background-color: #D97706; border-radius: 3px;"></div>
                </div>
                <div style="font-size: 0.71rem; color: #475569; border-top: 1px solid #EDF0F2; padding-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    Introducciones genéticas de breeders
                </div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown("")

    # Barra de herramientas y modo edición
    col_bar1, col_bar2 = st.columns([3, 1.2], vertical_alignment="bottom")
    with col_bar1:
        st.markdown("##### 📊 Mezcla Varietal por Temporada Comercial")
        st.caption("Distribución porcentual por Flor y Color (cada combinación suma 100.0%).")
    with col_bar2:
        modo_edicion = st.toggle("✏️ Habilitar Modo Edición", key="modo_edicion_toggle")

    # Formulario para crear variedad en catálogo si está en modo edición
    if modo_edicion:
        with st.expander("➕ Crear Nueva Variedad en el Catálogo Institucional", expanded=False):
            with st.form("form_nueva_variedad", clear_on_submit=True):
                col1, col2, col3 = st.columns(3)
                nv_nombre = col1.text_input("Nombre de Variedad")
                nv_flor = col2.text_input("Flor (Ej: Cushion, Daisy)")
                nv_color = col3.text_input("Color (Ej: White, Yellow)")
                if st.form_submit_button("Guardar Nueva Variedad", type="primary"):
                    if nv_nombre and nv_flor and nv_color:
                        existe = db.query(Variedad).filter(Variedad.nombre.ilike(nv_nombre)).first()
                        if existe:
                            st.warning("Esa variedad ya existe en el catálogo.")
                        else:
                            nueva = Variedad(
                                nombre=nv_nombre.strip(),
                                flor=nv_flor.strip(),
                                color=nv_color.strip(),
                                dia_inicio=77,
                                dia_pico=84,
                                dias_desb=45,
                                aprov_pp=0.85,
                                c1=0.40,
                                c2=0.60,
                                activo=True
                            )
                            db.add(nueva)
                            db.commit()
                            st.success(f"Variedad '{nv_nombre}' agregada con fenología estándar (Día Inicio: 77, Pico: 84). Puedes calibrarla en el módulo de Curvas.")
                            st.rerun()
                    else:
                        st.error("Por favor completa todos los campos.")

        with st.expander("➕ Crear Nueva Temporada Comercial MVA", expanded=False):
            with st.form("form_nueva_temporada", clear_on_submit=True):
                c_t1, c_t2 = st.columns([2, 1])
                nueva_temp = c_t1.text_input("Nombre de la Nueva Temporada (ej. MADRES, VALENTINE'S DAY, SUMMER)")
                temp_base = c_t2.selectbox("Copiar estructura base desde:", options=temporadas)
                if st.form_submit_button("Crear Temporada MVA", type="primary"):
                    temp_clean = nueva_temp.strip().upper()
                    if temp_clean:
                        if temp_clean in [t.upper() for t in temporadas]:
                            st.warning(f"La temporada '{temp_clean}' ya existe.")
                        else:
                            base_recs = [r for r in dist_records if r.temporada == temp_base]
                            for br in base_recs:
                                db.add(DistribucionMVA(
                                    finca=finca_global,
                                    temporada=temp_clean,
                                    flor=br.flor,
                                    color=br.color,
                                    variedad_nombre=br.variedad_nombre,
                                    porcentaje=round(br.porcentaje, 4)
                                ))
                            db.commit()
                            st.success(f"Temporada '{temp_clean}' creada exitosamente a partir de '{temp_base}'.")
                            st.rerun()
                    else:
                        st.error("Por favor ingresa un nombre para la nueva temporada.")

    # Catálogos maestros para edición
    flores_list = sorted(list(set(
        [str(v.flor).strip() for v in todas_variedades if v.flor] + 
        [str(r.flor).strip() for r in dist_records if r.flor] + 
        [str(r.flor).strip() for r in ft_records if r.flor]
    )))
    flores_list = [x for x in flores_list if x]

    colores_list = sorted(list(set(
        [str(v.color).strip() for v in todas_variedades if v.color] + 
        [str(r.color).strip() for r in dist_records if r.color] + 
        [str(r.color).strip() for r in ft_records if r.color]
    )))
    colores_list = [x for x in colores_list if x]

    variedades_list = sorted(list(set(
        [str(v.nombre).strip() for v in todas_variedades if v.nombre] + 
        [str(r.variedad_nombre).strip() for r in dist_records if r.variedad_nombre] + 
        [str(r.variedad_nombre).strip() for r in ft_records if r.variedad_nombre]
    )))
    variedades_list = [x for x in variedades_list if x]

    if "mva_edits" not in st.session_state:
        st.session_state["mva_edits"] = {}

    tabs = st.tabs(temporadas)
    df_original_dict = {}

    for i, temp in enumerate(temporadas):
        with tabs[i]:
            temp_records = [r for r in dist_records if r.temporada == temp]
            df_temp = pd.DataFrame([{
                "Flor": str(r.flor).strip() if r.flor else None,
                "Color": str(r.color).strip() if r.color else None,
                "Variedad": str(r.variedad_nombre).strip() if r.variedad_nombre else None,
                "Participación (%)": round(r.porcentaje * 100, 2),
                "Nuevo Porcentaje (%)": None
            } for r in temp_records])

            if df_temp.empty:
                df_temp = pd.DataFrame(columns=["Flor", "Color", "Variedad", "Participación (%)", "Nuevo Porcentaje (%)"])

            df_original_dict[temp] = df_temp.copy()

            if modo_edicion:
                st.markdown(f"**Editando Temporada: {temp}**")
                st.caption("Ingresa los nuevos porcentajes. Si dejas el campo vacío, se conservará el valor actual.")
                df_edit_temp = df_temp.rename(columns={"Participación (%)": "Porcentaje Actual (%)"})
                edited_df = st.data_editor(
                    df_edit_temp,
                    num_rows="dynamic",
                    key=f"editor_{temp}",
                    column_config={
                        "Flor": st.column_config.SelectboxColumn("Flor", options=flores_list, required=True),
                        "Color": st.column_config.SelectboxColumn("Color", options=colores_list, required=True),
                        "Variedad": st.column_config.SelectboxColumn("Variedad", options=variedades_list, required=True),
                        "Porcentaje Actual (%)": st.column_config.NumberColumn("Porcentaje Actual (%)", disabled=True),
                        "Nuevo Porcentaje (%)": st.column_config.NumberColumn("Nuevo Porcentaje (%)", min_value=0.0, max_value=100.0)
                    },
                    width='stretch'
                )
                st.session_state["mva_edits"][temp] = edited_df
            else:
                # TABLA EN MODO CONSULTA CON FORMATO FIORI HORIZON OFICIAL
                df_display_fiori = df_temp.drop(columns=["Nuevo Porcentaje (%)"]).copy()
                cols_mva = ["Flor", "Color", "Variedad", "Participación (%)"]

                render_fiori_table_html(
                    df_display_fiori[cols_mva],
                    cols_order=cols_mva,
                    numeric_cols=["Participación (%)"],
                    format_dict={"Participación (%)": "{:.2f}%"},
                    total_col=None,
                    max_height="420px"
                )

    st.markdown("---")

    # SECCIÓN FAST TRACK
    st.markdown("#### 🚀 Variedades en Fast Track (Introducciones y Pruebas)")
    st.caption("Variedades en evaluación agronómica y seguimiento con obtentores/breeders.")

    ft_records = db.query(FastTrackMVA).filter(FastTrackMVA.finca.in_([finca_global, "ALL", "Todas las fincas"])).all()
    df_ft_original = pd.DataFrame([{
        "Flor": str(r.flor).strip() if r.flor else None,
        "Color": str(r.color).strip() if r.color else None,
        "Variedad": str(r.variedad_nombre).strip() if r.variedad_nombre else None,
        "Breeder": str(r.breeder).strip() if r.breeder else "",
        "Observaciones": str(r.observaciones).strip() if r.observaciones else ""
    } for r in ft_records])

    if df_ft_original.empty:
        df_ft_original = pd.DataFrame(columns=["Flor", "Color", "Variedad", "Breeder", "Observaciones"])

    if modo_edicion:
        edited_ft = st.data_editor(
            df_ft_original,
            num_rows="dynamic",
            key="editor_fasttrack",
            width='stretch',
            column_config={
                "Flor": st.column_config.SelectboxColumn("Flor", options=flores_list),
                "Color": st.column_config.SelectboxColumn("Color", options=colores_list),
                "Variedad": st.column_config.SelectboxColumn("Variedad", options=variedades_list, required=True),
                "Breeder": st.column_config.TextColumn("Breeder"),
                "Observaciones": st.column_config.TextColumn("Observaciones"),
            }
        )
        st.session_state["ft_edits"] = edited_ft

        if st.button("🗑️ Eliminar todos los registros Fast Track", type="secondary"):
            db.query(FastTrackMVA).filter(FastTrackMVA.finca.in_([finca_global, "ALL", "Todas las fincas"])).delete(synchronize_session=False)
            db.commit()
            st.success("Todos los registros de Fast Track han sido eliminados.")
            st.rerun()
    else:
        # TABLA FAST TRACK CON FORMATO FIORI HORIZON OFICIAL
        cols_ft = ["Flor", "Color", "Variedad", "Breeder", "Observaciones"]
        render_fiori_table_html(
            df_ft_original[cols_ft],
            cols_order=cols_ft,
            numeric_cols=[],
            format_dict={},
            total_col=None,
            max_height="320px"
        )

    # FLUJO DE VERIFICACIÓN Y GUARDADO DE CAMBIOS
    if modo_edicion:
        st.divider()
        if st.button("🔍 Verificar Cambios y Validar Sumas", type="primary"):
            st.session_state["show_mva_verification"] = True

    if st.session_state.get("show_mva_verification", False) and modo_edicion:
        st.markdown("### 🔍 Revisión de Cambios")

        cambios_detectados = False
        cambios_por_temporada = {}

        for temp in temporadas:
            df_edited = st.session_state["mva_edits"].get(temp)
            if df_edited is not None:
                df_orig = df_original_dict[temp]

                df_edited_clean = df_edited.copy()
                pct_col = "Porcentaje Actual (%)" if "Porcentaje Actual (%)" in df_edited_clean.columns else "Participación (%)"
                df_edited_clean["Nuevo Porcentaje (%)"] = df_edited_clean["Nuevo Porcentaje (%)"].fillna(df_edited_clean[pct_col]).fillna(0)

                df_orig_clean = df_orig.rename(columns={"Participación (%)": "Porcentaje Actual (%)"})
                if not df_orig_clean.empty:
                    df_comp = pd.merge(
                        df_orig_clean[["Flor", "Color", "Variedad", "Porcentaje Actual (%)"]],
                        df_edited_clean[["Flor", "Color", "Variedad", "Nuevo Porcentaje (%)"]],
                        on=["Flor", "Color", "Variedad"],
                        how="outer"
                    ).fillna(0)
                else:
                    df_comp = df_edited_clean[["Flor", "Color", "Variedad", "Nuevo Porcentaje (%)"]].copy()
                    df_comp["Porcentaje Actual (%)"] = 0

                df_comp = df_comp.rename(columns={
                    "Porcentaje Actual (%)": "_pct_num", 
                    "Nuevo Porcentaje (%)": "_pct_num_nuevo"
                })

                def get_status(row):
                    if row["_pct_num"] == 0 and row["_pct_num_nuevo"] > 0:
                        return "🟢 NUEVO"
                    elif row["_pct_num"] > 0 and row["_pct_num_nuevo"] == 0:
                        return "🔴 ELIMINADO"
                    elif row["_pct_num"] != row["_pct_num_nuevo"]:
                        return "🟡 CAMBIO"
                    return "⚪ IGUAL"

                df_comp["Estado"] = df_comp.apply(get_status, axis=1)
                df_cambios = df_comp[df_comp["Estado"] != "⚪ IGUAL"]

                if not df_cambios.empty:
                    cambios_detectados = True
                    cambios_por_temporada[temp] = df_comp

                    st.markdown(f"**Temporada {temp}:**")
                    df_display = df_cambios.sort_values(by="Estado").reset_index(drop=True)
                    df_display["Porcentaje Actual"] = df_display["_pct_num"].apply(lambda x: f"{x:.2f}%")
                    df_display["Porcentaje Nuevo"] = df_display["_pct_num_nuevo"].apply(lambda x: f"{x:.2f}%")
                    st.dataframe(
                        df_display[["Flor", "Color", "Variedad", "Porcentaje Actual", "Porcentaje Nuevo", "Estado"]],
                        hide_index=True,
                        width='stretch',
                        column_config={
                            "Flor": st.column_config.TextColumn("Flor", width="small"),
                            "Color": st.column_config.TextColumn("Color", width="small"),
                            "Variedad": st.column_config.TextColumn("Variedad", width="medium"),
                            "Porcentaje Actual": st.column_config.TextColumn("Porcentaje Actual", width="small"),
                            "Porcentaje Nuevo": st.column_config.TextColumn("Porcentaje Nuevo", width="small"),
                            "Estado": st.column_config.TextColumn("Estado", width="small"),
                        }
                    )

        # Fast Track
        if "ft_edits" in st.session_state:
            df_ft_edited = st.session_state["ft_edits"]
            if not df_ft_original.equals(df_ft_edited):
                cambios_detectados = True
                st.markdown("**Cambios detectados en Fast Track** (Se reemplazarán con la nueva tabla)")

        # Validar Sumas
        errores_suma = False
        st.markdown("### 🧮 Validación de Porcentajes (Flor + Color)")

        for temp in temporadas:
            df_edited = st.session_state["mva_edits"].get(temp)
            if df_edited is not None:
                df_edited_clean = df_edited.copy()
                pct_col = "Porcentaje Actual (%)" if "Porcentaje Actual (%)" in df_edited_clean.columns else "Participación (%)"
                df_edited_clean["Nuevo Porcentaje (%)"] = pd.to_numeric(df_edited_clean["Nuevo Porcentaje (%)"].fillna(df_edited_clean[pct_col]).fillna(0))

                if not df_edited_clean.empty:
                    resumen = df_edited_clean.groupby(["Flor", "Color"])["Nuevo Porcentaje (%)"].sum().reset_index()
                    resumen["Diferencia"] = round(abs(resumen["Nuevo Porcentaje (%)"] - 100.0), 2)

                    errores_temp = resumen[resumen["Diferencia"] > 0.01]

                    if not errores_temp.empty:
                        errores_suma = True
                        st.error(f"❌ **Error en la Temporada {temp}:** Existen colores cuya suma no es 100%.")
                        for _, err in errores_temp.iterrows():
                            st.write(f"  - **{err['Flor']} {err['Color']}**: Suma total = {err['Nuevo Porcentaje (%)']:.2f}%")
                    else:
                        st.success(f"✅ Temporada {temp}: Todas las agrupaciones suman 100%.")

        if cambios_detectados:
            if errores_suma:
                st.error("⚠️ No se puede aprobar la actualización hasta que todos los colores sumen exactamente 100%. Por favor corrige la tabla arriba y vuelve a Verificar Cambios.")
            else:
                col1, col2 = st.columns(2)
                if col1.button("✅ Aprobar y Actualizar Sistema", type="primary", width="stretch"):
                    try:
                        for temp, df_comp in cambios_por_temporada.items():
                            db.query(DistribucionMVA).filter(
                                DistribucionMVA.temporada == temp,
                                DistribucionMVA.finca.in_([finca_global, "ALL"])
                            ).delete(synchronize_session=False)

                            for _, row in df_comp[df_comp["_pct_num_nuevo"] > 0].iterrows():
                                new_mva = DistribucionMVA(
                                    finca=finca_global,
                                    temporada=temp,
                                    flor=row["Flor"],
                                    color=row["Color"],
                                    variedad_nombre=row["Variedad"],
                                    porcentaje=round(row["_pct_num_nuevo"] / 100.0, 4)
                                )
                                db.add(new_mva)

                                v_db = db.query(Variedad).filter(Variedad.nombre == row["Variedad"]).first()
                                if not v_db:
                                    new_var = Variedad(
                                        nombre=row["Variedad"],
                                        flor=row["Flor"],
                                        color=row["Color"],
                                        dia_inicio=77,
                                        dia_pico=84,
                                        dias_desb=45,
                                        aprov_pp=0.85,
                                        c1=0.40,
                                        c2=0.60,
                                        activo=True
                                    )
                                    db.add(new_var)

                        if "ft_edits" in st.session_state:
                            df_ft_edited = st.session_state["ft_edits"]
                            db.query(FastTrackMVA).filter(FastTrackMVA.finca.in_([finca_global, "ALL", "Todas las fincas"])).delete(synchronize_session=False)

                            for _, row in df_ft_edited.iterrows():
                                var_name = str(row.get("Variedad", "")).strip()
                                if var_name:
                                    new_ft = FastTrackMVA(
                                        finca=finca_global,
                                        flor=str(row.get("Flor", "")),
                                        color=str(row.get("Color", "")),
                                        variedad_nombre=var_name,
                                        breeder=str(row.get("Breeder", "")),
                                        observaciones=str(row.get("Observaciones", ""))
                                    )
                                    db.add(new_ft)

                                    v_db = db.query(Variedad).filter(Variedad.nombre == var_name).first()
                                    if not v_db:
                                        new_var = Variedad(
                                            nombre=var_name,
                                            flor=str(row.get("Flor", "")),
                                            color=str(row.get("Color", "")),
                                            dia_inicio=77,
                                            dia_pico=84,
                                            dias_desb=45,
                                            aprov_pp=0.85,
                                            c1=0.40,
                                            c2=0.60,
                                            activo=True
                                        )
                                        db.add(new_var)

                        db.commit()
                        st.session_state["show_mva_verification"] = False

                        # Redistribuir automáticamente el Plan Aprobado y sincronizar pedidos con la nueva mezcla MVA
                        from app.services.produccion_service import redistribuir_plan_produccion_con_mva
                        res_redis = redistribuir_plan_produccion_con_mva(db)
                        
                        # Limpiar caches de pedidos para reflejar inmediatamente los nuevos volúmenes
                        for k in ['df_pedido_firme_raw', 'df_pedido_firme_audit', 'df_extemporaneo_raw', 'df_cancelacion_raw']:
                            st.session_state.pop(k, None)

                        if res_redis.get("status") == "success":
                            n_s = res_redis.get("num_semanas", 0)
                            n_v = res_redis.get("variedades_distribuidas", 0)
                            s_min = res_redis.get("semana_min", "")
                            s_max = res_redis.get("semana_max", "")
                            st.session_state["flash_plan_save_success"] = f"✅ Matriz MVA aprobada. Se protegió intacto el Pedido en Piedra (< 24 sem) y se redistribuyeron los Pedidos en Firme futuros ({n_s} semanas de cosecha: {s_min} a {s_max}, {n_v} variedades) en Plan Aprobado y Pedidos."
                            st.toast("✅ Plan y Pedidos redistribuidos con nuevo MVA.")
                        else:
                            st.session_state["flash_plan_save_success"] = "✅ Base de datos MVA actualizada correctamente."

                        st.rerun()
                    except Exception as e:
                        db.rollback()
                        st.error(f"Error al actualizar la base de datos: {e}")

                if col2.button("❌ Cancelar", width="stretch"):
                    st.session_state["show_mva_verification"] = False
                    st.rerun()
        else:
            st.info("No se detectaron cambios en ninguna temporada.")
