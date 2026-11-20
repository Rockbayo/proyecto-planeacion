"""
Módulo Ejecutivo de Parametrización y Gobernanza S&OP
Permite la administración integral de identidad corporativa, catálogo dinámico de cultivos,
capacidad física de finca, mano de obra, calendarios y gobierno S&OP.
"""

import os
import json
import base64
from datetime import datetime
import pandas as pd
import streamlit as st
from sqlalchemy.orm import Session

from app.core.config_provider import get_config, invalidate_config_cache
from app.models.config_models import (
    TenantBrandConfig,
    SedeConfig,
    EspecieCultivoConfig,
    OperacionGobernanzaConfig
)
from app.ui.styles import render_fiori_kpi_cards, render_fiori_table_html, render_boton_exportar_erp
from app.ui.fiori_components import get_ingor_logo_svg


def render_parametrizacion_module(db: Session):
    """Punto de entrada principal para el módulo de Parametrización y Gobernanza."""
    cfg = get_config(db)

    # -------------------------------------------------------------------------
    # NIVEL 1: ENCABEZADO Y KPIS EJECUTIVOS SATINADOS
    # -------------------------------------------------------------------------
    especies_activas = cfg.get_especies_list(solo_activas=True)
    sede_ch = cfg.get_sede("CH")

    kpis_header = [
        {
            "title": "Organización Activa",
            "value": cfg.brand.nombre_comercial,
            "subvalue": cfg.brand.app_title,
            "badge": "White-Label",
            "badge_bg": "#EFF6FF",
            "badge_color": "#1D4ED8",
            "subtext": f"Razón Social: {cfg.brand.razon_social[:25]}..."
        },
        {
            "title": "Capacidad Comercial",
            "value": f"{sede_ch.camas_comerciales_actual:,.0f}",
            "subvalue": "camas",
            "badge": f"Corte S{sede_ch.semana_corte_reduccion}",
            "badge_bg": "#ECFDF5",
            "badge_color": "#047857",
            "subtext": f"Post-reducción: {sede_ch.camas_comerciales_reducida:,.0f} camas"
        },
        {
            "title": "Catálogo de Cultivos",
            "value": str(len(especies_activas)),
            "subvalue": "tipos",
            "badge": "Dinámico",
            "badge_bg": "#F1F5F9",
            "badge_color": "#334155",
            "subtext": ", ".join(especies_activas)
        },
        {
            "title": "Ventana de Congelamiento",
            "value": f"{cfg.gobernanza.semanas_piedra}",
            "subvalue": "semanas",
            "badge": "Piedra S&OP",
            "badge_bg": "#FEF3C7",
            "badge_color": "#B45309",
            "subtext": f"Techo: {cfg.gobernanza.buffer_cap_pct:.0f}% capacidad"
        }
    ]
    render_fiori_kpi_cards(kpis_header, margin="0 0 16px 0")

    # -------------------------------------------------------------------------
    # 5 PESTAÑAS ESTRUCTURALES DE GOBERNANZA
    # -------------------------------------------------------------------------
    tab_marca, tab_cultivos, tab_capacidad, tab_labor, tab_gob = st.tabs([
        "Identidad y Marca",
        "Cultivos y Fenología",
        "Capacidad e Infraestructura",
        "Mano de Obra y Calendario",
        "Gobernanza S&OP y Datos Maestros"
    ])

    # =========================================================================
    # PESTAÑA 1: IDENTIDAD Y MARCA
    # =========================================================================
    with tab_marca:
        st.markdown("##### Identidad Corporativa y White-Labeling")
        st.caption("Configura el título de la plataforma, razón social, logotipo y unidades de medida de la empresa.")

        with st.form("form_identidad_marca"):
            c1, c2 = st.columns(2)
            with c1:
                razon_social = st.text_input("Razón Social Legal:", value=cfg.brand.razon_social)
                nombre_comercial = st.text_input("Nombre Comercial / Sede Principal:", value=cfg.brand.nombre_comercial)
                app_title = st.text_input("Título de Aplicación (Top Bar):", value=cfg.brand.app_title)
                app_subtitle = st.text_input("Subtítulo de Aplicación:", value=cfg.brand.app_subtitle)

            with c2:
                monogram = st.text_input("Monograma (Sigla de 2 a 4 caracteres):", value=cfg.brand.monogram, max_chars=6)
                app_version = st.text_input("Versión del Sistema:", value=cfg.brand.app_version)
                copyright_text = st.text_input("Aviso de Derechos de Autor:", value=cfg.brand.copyright_text)
                logo_path = st.text_input("Ruta Local de Logotipo (Opcional):", value=cfg.brand.logo_path or "")

            st.markdown("###### Unidades de Dominio del Negocio")
            u1, u2, u3, u4 = st.columns(4)
            with u1:
                unidad_area = st.text_input("Unidad de Área:", value=cfg.brand.unidad_area)
            with u2:
                unidad_prop = st.text_input("Unidad de Propagación:", value=cfg.brand.unidad_propagacion)
            with u3:
                unidad_cosecha = st.text_input("Unidad de Cosecha:", value=cfg.brand.unidad_cosecha)
            with u4:
                unidad_envase = st.text_input("Unidad de Envase/Empaque:", value=cfg.brand.unidad_envase)

            submit_marca = st.form_submit_button("Guardar Identidad y Marca")

            if submit_marca:
                brand_row = db.query(TenantBrandConfig).first()
                if not brand_row:
                    brand_row = TenantBrandConfig()
                    db.add(brand_row)

                brand_row.razon_social = razon_social.strip()
                brand_row.nombre_comercial = nombre_comercial.strip()
                brand_row.app_title = app_title.strip()
                brand_row.app_subtitle = app_subtitle.strip()
                brand_row.monogram = monogram.strip()
                brand_row.app_version = app_version.strip()
                brand_row.copyright_text = copyright_text.strip()
                brand_row.logo_path = logo_path.strip()
                brand_row.unidad_area = unidad_area.strip()
                brand_row.unidad_propagacion = unidad_prop.strip()
                brand_row.unidad_cosecha = unidad_cosecha.strip()
                brand_row.unidad_envase = unidad_envase.strip()
                brand_row.updated_at = datetime.utcnow()

                db.commit()
                invalidate_config_cache()
                st.success("Identidad y marca guardadas exitosamente.")
                st.rerun()

        st.markdown("---")
        c_prev_left, c_prev_right = st.columns([1.618, 1.0])
        with c_prev_left:
            st.markdown("###### Previsualización en Vivo del Membrete Institucional y ShellBar")
            logo_prev = get_ingor_logo_svg("horizontal", height=24, uid="prev-m10")
            preview_html = f"""
            <div style="background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px; padding: 14px 18px; box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);">
                <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #0F172A; padding-bottom: 10px; margin-bottom: 12px;">
                    <div style="display: flex; align-items: center; gap: 12px;">
                        {logo_prev}
                        <span style="color: #CBD5E1; font-size: 1.1rem; font-weight: 300;">|</span>
                        <div>
                            <div style="font-weight: 800; font-size: 0.95rem; color: #0F172A; letter-spacing: -0.01em;">{cfg.brand.app_title}</div>
                            <div style="font-size: 0.72rem; color: #64748B;">{cfg.brand.app_subtitle} &bull; {cfg.brand.razon_social}</div>
                        </div>
                    </div>
                    <div style="text-align: right;">
                        <span style="background: #F1F5F9; color: #0F172A; border: 1px solid #CBD5E1; font-size: 0.70rem; font-weight: 700; padding: 3px 8px; border-radius: 4px;">{cfg.brand.app_version}</span>
                        <div style="font-size: 0.68rem; color: #94A3B8; margin-top: 4px;">{cfg.brand.copyright_text}</div>
                    </div>
                </div>
                <div style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; font-size: 0.75rem; color: #334155; background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 6px; padding: 10px 12px; margin-bottom: 10px;">
                    <div><span style="color: #64748B; display: block; font-size: 0.68rem;">ÁREA CULTIVO</span><b>{cfg.brand.unidad_area}</b></div>
                    <div><span style="color: #64748B; display: block; font-size: 0.68rem;">PROPAGACIÓN</span><b>{cfg.brand.unidad_propagacion}</b></div>
                    <div><span style="color: #64748B; display: block; font-size: 0.68rem;">COSECHA FLOR</span><b>{cfg.brand.unidad_cosecha}</b></div>
                    <div><span style="color: #64748B; display: block; font-size: 0.68rem;">EMPAQUE / EXPORT</span><b>{cfg.brand.unidad_envase}</b></div>
                </div>
                <div style="background: #F8FAFC; border-left: 3px solid #EA580C; border-radius: 4px; padding: 6px 10px; font-size: 0.72rem; color: #475569; display: flex; justify-content: space-between; align-items: center;">
                    <span>Certificación de Arquitectura y Propiedad Intelectual: <strong style="color: #0F172A;">INGOR &bull; Ing. Oscar Robayo</strong></span>
                    <span style="font-size: 0.68rem; color: #64748B;">Licenciatario Exclusivo: <b>Jardines de Chía S.A.S.</b></span>
                </div>
            </div>
            """
            st.markdown(preview_html, unsafe_allow_html=True)

        with c_prev_right:
            st.markdown("###### Parámetros y Factores de Conversión de Dominio")
            df_factores = pd.DataFrame([
                {"Parámetro de Dominio": "Densidad Estándar por Cama", "Valor Oficial": "5,200 esquejes / cama", "Unidad": "Cama física"},
                {"Parámetro de Dominio": "Capacidad Bandeja Propagación", "Valor Oficial": "112 alvéolos / bandeja", "Unidad": "Bandeja 112"},
                {"Parámetro de Dominio": "Bandejas por Cama Estándar", "Valor Oficial": "46.43 bandejas (46 band)", "Unidad": "Ratio Cama"},
                {"Parámetro de Dominio": "Horas Ordinarias Laborales", "Valor Oficial": "41.5 h/semana (Ley 2101)", "Unidad": "Jornada semanal"},
                {"Parámetro de Dominio": "Ventana Congelada (Piedra)", "Valor Oficial": "24 semanas continuas", "Unidad": "Horizonte S&OP"}
            ])
            render_fiori_table_html(
                df_factores,
                cols_order=["Parámetro de Dominio", "Valor Oficial", "Unidad"],
                numeric_cols=[],
                format_dict={},
                total_col=None,
                max_height="220px"
            )

    # =========================================================================
    # PESTAÑA 2: CULTIVOS Y FENOLOGÍA
    # =========================================================================
    with tab_cultivos:
        # Tabla resumen actual con Fiori Table Toolbar
        especies_all = db.query(EspecieCultivoConfig).all()
        data_esp = []
        if especies_all:
            for e in especies_all:
                data_esp.append({
                    "Estado": "Activa" if e.activa else "Inactiva",
                    "Tipo / Flor": e.nombre,
                    "Color Plotly": e.color_hex,
                    "Densidad Estándar": f"{e.densidad_estandar:,.0f}",
                    "Densidad Real Plantas": f"{e.densidad_ponderada_plantas:,.0f}",
                    "Densidad Real Esquejes": f"{e.densidad_ponderada_esquejes:,.0f}",
                    "Días Ciclo": e.dias_ciclo,
                    "Sem. Cosecha": e.semanas_a_cosecha,
                    "Día Pico": e.dia_pico,
                    "Días Desbotone": e.dias_desbotone,
                    "Alpha Calibrado": f"{e.alpha_calibrado:.2f}",
                    "Ciclos Eval.": e.num_ciclos_calibrado,
                    "WAPE %": f"{e.wape_pct:.1f}%" if e.wape_pct is not None else "-"
                })
        df_esp_ui = pd.DataFrame(data_esp)

        c_title_esp, c_btn_esp = st.columns([3.8, 1.2], vertical_alignment="bottom")
        with c_title_esp:
            st.markdown("##### Catálogo Dinámico de Tipos y Fenología")
            st.caption("Administra las tipologías florales activas, sus densidades agronómicas y sus ciclos biológicos sin modificar código fuente.")
        with c_btn_esp:
            render_boton_exportar_erp(
                df=df_esp_ui,
                titulo="Catálogo Dinámico de Tipos y Fenología",
                filename_base=f"Catalogo_Tipos_SOP_{datetime.now().strftime('%Y%m%d')}",
                key="btn_erp_catalogo_tipos",
                sheet_name="Catalogo_Tipos"
            )

        if not df_esp_ui.empty:
            render_fiori_table_html(
                df_esp_ui,
                cols_order=[
                    "Estado", "Tipo / Flor", "Color Plotly", "Densidad Estándar",
                    "Densidad Real Plantas", "Densidad Real Esquejes", "Días Ciclo",
                    "Sem. Cosecha", "Día Pico", "Días Desbotone", "Alpha Calibrado",
                    "Ciclos Eval.", "WAPE %"
                ],
                numeric_cols=["Días Ciclo", "Sem. Cosecha", "Día Pico", "Días Desbotone", "Ciclos Eval."],
                format_dict={},
                total_col=None,
                max_height=None
            )

        st.markdown("---")
        st.markdown("###### Edición o Incorporación de Cultivo")

        nombres_existentes = [e.nombre for e in especies_all]
        opciones_cultivo = ["+ Nuevo Cultivo..."] + nombres_existentes
        sel_cultivo = st.selectbox("Seleccione el cultivo para editar o crear:", opciones_cultivo)

        esp_sel = None
        if sel_cultivo != "+ Nuevo Cultivo...":
            esp_sel = next((e for e in especies_all if e.nombre == sel_cultivo), None)

        with st.form("form_cultivo_dinamico"):
            ec1, ec2, ec3 = st.columns(3)
            with ec1:
                nuevo_nombre = st.text_input("Nombre del Tipo:", value=esp_sel.nombre if esp_sel else "")
                color_hex = st.color_picker("Color en Gráficos:", value=esp_sel.color_hex if esp_sel else "#2563EB")
                activa = st.checkbox("Tipo Activo en Operaciones", value=esp_sel.activa if esp_sel else True)

            with ec2:
                dens_std = st.number_input("Densidad Estándar (esquejes/cama):", value=float(esp_sel.densidad_estandar if esp_sel else 5200.0), step=100.0)
                dens_plantas = st.number_input("Densidad Ponderada Real (plantas/cama):", value=float(esp_sel.densidad_ponderada_plantas if esp_sel else 4639.0), step=50.0)
                dens_esquejes = st.number_input("Densidad Ponderada Real (esquejes/cama):", value=float(esp_sel.densidad_ponderada_esquejes if esp_sel else 4871.0), step=50.0)
                cav_bandeja = st.number_input("Cavidades por Bandeja:", value=int(esp_sel.cavidades_por_bandeja if esp_sel else 112), step=1)
                band_cama = st.number_input("Bandejas por Cama:", value=float(esp_sel.bandejas_por_cama if esp_sel else 46.0), step=1.0)

            with ec3:
                dias_ciclo = st.number_input("Días de Ciclo Vegetativo:", value=int(esp_sel.dias_ciclo if esp_sel else 84), step=7)
                sems_cosecha = st.number_input("Semanas a Floración/Cosecha:", value=int(esp_sel.semanas_a_cosecha if esp_sel else 11), step=1)
                dia_pico = st.number_input("Día Pico de Cosecha:", value=int(esp_sel.dia_pico if esp_sel else 70), step=1)
                dias_desb = st.number_input("Días al Desbotone:", value=int(esp_sel.dias_desbotone if esp_sel else 35), step=1)
                sems_enr = st.number_input("Semanas de Enraizamiento:", value=int(esp_sel.semanas_enraizamiento if esp_sel else 3), step=1)
                alpha_cal = st.number_input("Alpha Suavizado Calibrado:", value=float(esp_sel.alpha_calibrado if esp_sel else 1.0), min_value=0.01, max_value=1.0, step=0.05)

            btn_save_esp = st.form_submit_button("Guardar Parámetros de Cultivo")

            if btn_save_esp:
                if not nuevo_nombre.strip():
                    st.error("El nombre del cultivo no puede estar vacío.")
                else:
                    target_esp = esp_sel
                    if not target_esp:
                        target_esp = db.query(EspecieCultivoConfig).filter_by(nombre=nuevo_nombre.strip()).first()
                        if not target_esp:
                            target_esp = EspecieCultivoConfig(nombre=nuevo_nombre.strip())
                            db.add(target_esp)

                    target_esp.nombre = nuevo_nombre.strip()
                    target_esp.color_hex = color_hex
                    target_esp.activa = activa
                    target_esp.densidad_estandar = float(dens_std)
                    target_esp.densidad_ponderada_plantas = float(dens_plantas)
                    target_esp.densidad_ponderada_esquejes = float(dens_esquejes)
                    target_esp.cavidades_por_bandeja = int(cav_bandeja)
                    target_esp.bandejas_por_cama = float(band_cama)
                    target_esp.dias_ciclo = int(dias_ciclo)
                    target_esp.semanas_a_cosecha = int(sems_cosecha)
                    target_esp.dia_pico = int(dia_pico)
                    target_esp.dias_desbotone = int(dias_desb)
                    target_esp.semanas_enraizamiento = int(sems_enr)
                    target_esp.alpha_calibrado = float(alpha_cal)
                    target_esp.updated_at = datetime.utcnow()

                    db.commit()
                    invalidate_config_cache()
                    st.success(f"Cultivo '{nuevo_nombre.strip()}' actualizado exitosamente.")
                    st.rerun()

        st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown("###### Parámetros Agroclimáticos para Motor Predictivo ML")
            st.caption("Configuración de Grados-Día base y variables agroclimáticas satelitales vinculadas a la calibración unificada de M02.")

            with st.form("form_agroclima_ml"):
                c_gdd, c_vars = st.columns([1.2, 2.8])
                with c_gdd:
                    gdd_base_in = st.number_input(
                        "Temperatura Base GDD (°C):",
                        value=float(getattr(cfg.gobernanza, 'temp_base_gdd', 10.0)),
                        min_value=0.0,
                        max_value=25.0,
                        step=0.5,
                        help="Temperatura mínima base biológica para acumulación de Grados-Día (ej. 10.0 °C para crisantemo)."
                    )
                with c_vars:
                    st.markdown("<div style='font-size: 13px; font-weight: 600; margin-bottom: 6px;'>Variables Agroclimáticas Activas en ML:</div>", unsafe_allow_html=True)
                    raw_vars = getattr(cfg.gobernanza, 'clima_vars_activas_json', '[]')
                    try:
                        vars_activas = json.loads(raw_vars) if raw_vars else []
                    except Exception:
                        vars_activas = ["gdd_base", "radiacion_mj", "precipitacion_mm", "humedad_relativa", "amplitud_termica"]

                    vc1, vc2, vc3 = st.columns(3)
                    with vc1:
                        chk_gdd = st.checkbox("Grados-Día (GDD)", value="gdd_base" in vars_activas)
                        chk_rad = st.checkbox("Radiación Solar (MJ/m²)", value="radiacion_mj" in vars_activas)
                    with vc2:
                        chk_lluvia = st.checkbox("Precipitación (mm)", value="precipitacion_mm" in vars_activas)
                        chk_hum = st.checkbox("Humedad Relativa (%)", value="humedad_relativa" in vars_activas)
                    with vc3:
                        chk_amp = st.checkbox("Amplitud Térmica (°C)", value="amplitud_termica" in vars_activas)

                btn_save_clima = st.form_submit_button("Guardar Parámetros Agroclimáticos")
                if btn_save_clima:
                    nuevas_vars = []
                    if chk_gdd: nuevas_vars.append("gdd_base")
                    if chk_rad: nuevas_vars.append("radiacion_mj")
                    if chk_lluvia: nuevas_vars.append("precipitacion_mm")
                    if chk_hum: nuevas_vars.append("humedad_relativa")
                    if chk_amp: nuevas_vars.append("amplitud_termica")

                    gob_row = db.query(OperacionGobernanzaConfig).first()
                    if gob_row:
                        gob_row.temp_base_gdd = float(gdd_base_in)
                        gob_row.clima_vars_activas_json = json.dumps(nuevas_vars)
                        gob_row.updated_at = datetime.utcnow()
                        db.commit()
                        invalidate_config_cache()
                        st.success("Parámetros agroclimáticos actualizados exitosamente.")
                        st.rerun()

    # =========================================================================
    # PESTAÑA 3: CAPACIDAD E INFRAESTRUCTURA
    # =========================================================================
    with tab_capacidad:
        st.markdown("##### Infraestructura Física y Capacidad Nominal")
        st.caption("Gestiona la transición de capacidad de camas, superficies cultivables y umbrales de saturación.")

        with st.form("form_capacidad_infra"):
            sc1, sc2 = st.columns(2)
            with sc1:
                st.markdown("###### Capacidad de Camas Físicas")
                camas_act = st.number_input("Camas Comerciales Vigentes:", value=float(sede_ch.camas_comerciales_actual), step=8.0)
                camas_red = st.number_input("Camas Comerciales Post-Reducción:", value=float(sede_ch.camas_comerciales_reducida), step=8.0)
                camas_inv = st.number_input("Camas Reservadas I+D (INV):", value=float(sede_ch.camas_inv), step=8.0)
                sem_corte = st.number_input("Semana de Corte de Reducción:", value=int(sede_ch.semana_corte_reduccion), step=1)
                camas_errad = st.number_input("Camas Dadas de Baja:", value=float(sede_ch.camas_reducidas), step=8.0)
                naves_errad = st.number_input("Naves Dadas de Baja:", value=int(sede_ch.naves_reducidas), step=1)

            with sc2:
                st.markdown("###### Superficies y Metas Presupuestales")
                area_act = st.number_input("Área Productiva Vigente (m²):", value=float(sede_ch.area_productiva_actual_m2), step=100.0)
                area_red = st.number_input("Área Post-Reducción (m²):", value=float(sede_ch.area_productiva_reducida_m2), step=100.0)
                ancho_cama = st.number_input("Ancho Estándar de Cama (m):", value=float(sede_ch.ancho_cama_m), step=0.05)
                largo_cama = st.number_input("Largo Estándar de Cama (m):", value=float(sede_ch.largo_cama_m), step=1.0)
                meta_tallos_m2 = st.number_input("Meta Productividad (tallos/m²/año):", value=float(sede_ch.meta_tallos_m2_anual), step=5.0)
                plan_anual = st.number_input("Plan Corporativo Anual (tallos):", value=float(sede_ch.plan_tallos_anual_default), step=100000.0)
                ciclos_prom = st.number_input("Rotación Promedio Anual (ciclos):", value=float(sede_ch.ciclos_anuales_promedio), step=0.1)

            st.markdown("###### Geolocalización y Telemetría Satelital por Sede")
            gc1, gc2, gc3, gc4 = st.columns(4)
            with gc1:
                mun_ciudad = st.text_input("Municipio / Ciudad:", value=str(getattr(sede_ch, 'municipio_ciudad', 'Chía, Cundinamarca') or 'Chía, Cundinamarca'))
            with gc2:
                lat_val = st.number_input("Latitud (° Decimal):", value=float(getattr(sede_ch, 'latitud', 4.86) or 4.86), format="%.4f", step=0.01)
            with gc3:
                lon_val = st.number_input("Longitud (° Decimal):", value=float(getattr(sede_ch, 'longitud', -74.06) or -74.06), format="%.4f", step=0.01)
            with gc4:
                tz_val = st.text_input("Zona Horaria IANA:", value=str(getattr(sede_ch, 'timezone', 'America/Bogota') or 'America/Bogota'))

            st.markdown("###### Umbrales de Semáforo de Ocupación")
            oc1, oc2, oc3 = st.columns(3)
            with oc1:
                min_opt = st.number_input("Límite Inferior Óptimo (%):", value=float(sede_ch.ocupacion_min_optima_pct), step=1.0)
            with oc2:
                max_opt = st.number_input("Límite Superior Óptimo (%):", value=float(sede_ch.ocupacion_max_optima_pct), step=1.0)
            with oc3:
                cap_techo = st.number_input("Capacidad Techo Buffer (%):", value=float(sede_ch.capacidad_techo_pct), step=1.0)

            btn_save_cap = st.form_submit_button("Guardar Infraestructura y Capacidad")

            if btn_save_cap:
                sede_row = db.query(SedeConfig).filter_by(codigo="CH").first()
                if sede_row:
                    sede_row.camas_comerciales_actual = float(camas_act)
                    sede_row.camas_comerciales_reducida = float(camas_red)
                    sede_row.camas_inv = float(camas_inv)
                    sede_row.camas_totales_instaladas = float(camas_act + camas_inv)
                    sede_row.camas_totales_post_reduccion = float(camas_red + camas_inv)
                    sede_row.semana_corte_reduccion = int(sem_corte)
                    sede_row.camas_reducidas = float(camas_errad)
                    sede_row.naves_reducidas = int(naves_errad)
                    sede_row.area_productiva_actual_m2 = float(area_act)
                    sede_row.area_productiva_reducida_m2 = float(area_red)
                    sede_row.ancho_cama_m = float(ancho_cama)
                    sede_row.largo_cama_m = float(largo_cama)
                    sede_row.area_neta_cama_m2 = float(ancho_cama * largo_cama)
                    sede_row.meta_tallos_m2_anual = float(meta_tallos_m2)
                    sede_row.plan_tallos_anual_default = float(plan_anual)
                    sede_row.ciclos_anuales_promedio = float(ciclos_prom)
                    sede_row.municipio_ciudad = mun_ciudad.strip()
                    sede_row.latitud = float(lat_val)
                    sede_row.longitud = float(lon_val)
                    sede_row.timezone = tz_val.strip()
                    sede_row.ocupacion_min_optima_pct = float(min_opt)
                    sede_row.ocupacion_max_optima_pct = float(max_opt)
                    sede_row.capacidad_techo_pct = float(cap_techo)
                    sede_row.updated_at = datetime.utcnow()

                    db.commit()
                    invalidate_config_cache()
                    st.success("Infraestructura física y capacidades actualizadas.")
                    st.rerun()

    # =========================================================================
    # PESTAÑA 4: MANO DE OBRA Y CALENDARIO
    # =========================================================================
    with tab_labor:
        st.markdown("##### Rendimientos de Cuadrilla, Jornadas y Calendario")
        st.caption("Estandariza los rendimientos unificados eliminando las discrepancias de mano de obra.")

        with st.form("form_labor_config"):
            lc1, lc2 = st.columns(2)
            with lc1:
                st.markdown("###### Jornadas Laborales Semanales Efectivas")
                j_prop_std = st.number_input("Propagación / Enraizamiento Estándar (h/semana):", value=float(cfg.gobernanza.jornada_prop_estandar_h), step=0.5)
                j_prop_temp = st.number_input("Propagación / Enraizamiento Temporada Alta (h/semana):", value=float(cfg.gobernanza.jornada_prop_temporada_h), step=0.5)
                j_corte_std = st.number_input("Cosecha / Corte Estándar (h/semana):", value=float(cfg.gobernanza.jornada_corte_estandar_h), step=0.5)
                j_corte_temp = st.number_input("Cosecha / Corte Temporada Alta (h/semana):", value=float(cfg.gobernanza.jornada_corte_temporada_h), step=0.5)

            with lc2:
                st.markdown("###### Rendimientos Nominales Unificados (esquejes/hora)")
                r_norm = st.number_input("Operario Estándar / Normal:", value=float(cfg.gobernanza.rend_prop_normal), step=50.0)
                r_ref = st.number_input("Operario de Refuerzo:", value=float(cfg.gobernanza.rend_prop_refuerzo), step=50.0)
                r_apr = st.number_input("Operario en Aprendizaje:", value=float(cfg.gobernanza.rend_prop_aprendizaje), step=50.0)
                r_siem = st.number_input("Rendimiento Cuadrilla Siembra Campo:", value=float(cfg.gobernanza.rend_siembra_campo), step=50.0)

            btn_save_labor = st.form_submit_button("Guardar Jornadas y Rendimientos")

            if btn_save_labor:
                gob_row = db.query(OperacionGobernanzaConfig).first()
                if gob_row:
                    gob_row.jornada_prop_estandar_h = float(j_prop_std)
                    gob_row.jornada_prop_temporada_h = float(j_prop_temp)
                    gob_row.jornada_corte_estandar_h = float(j_corte_std)
                    gob_row.jornada_corte_temporada_h = float(j_corte_temp)
                    gob_row.rend_prop_normal = float(r_norm)
                    gob_row.rend_prop_refuerzo = float(r_ref)
                    gob_row.rend_prop_aprendizaje = float(r_apr)
                    gob_row.rend_siembra_campo = float(r_siem)
                    gob_row.updated_at = datetime.utcnow()

                    db.commit()
                    invalidate_config_cache()
                    st.success("Jornadas y rendimientos unificados guardados.")
                    st.rerun()

        # Visualizador de festivos y distribución de jornada
        st.markdown("---")
        c_lab_left, c_lab_right = st.columns([1.618, 1.0])
        with c_lab_left:
            festivos_dict = cfg.get_festivos()
            df_fest = pd.DataFrame([{"Fecha": k, "Festividad": v} for k, v in sorted(festivos_dict.items())]) if festivos_dict else pd.DataFrame(columns=["Fecha", "Festividad"])
            c_fhead, c_fbtn = st.columns([3, 1.5], vertical_alignment="bottom")
            with c_fhead:
                st.markdown("###### Calendario Oficial de Días Festivos en Colombia (Ley Emiliani)")
                st.caption(f"Total de {len(df_fest)} días feriados reconocidos para el cómputo de horas laborales.")
            with c_fbtn:
                render_boton_exportar_erp(
                    df=df_fest,
                    titulo="Calendario Oficial de Días Festivos",
                    filename_base="festivos_colombia_emiliani",
                    key="btn_erp_festivos_param",
                    sheet_name="Festivos_Colombia"
                )
            render_fiori_table_html(
                df_fest,
                cols_order=["Fecha", "Festividad"],
                numeric_cols=[],
                format_dict={},
                total_col=None,
                max_height="340px"
            )

        with c_lab_right:
            st.markdown("###### Distribución de Jornada Ordinaria por Día (Tabla SQLite jornadas_laborales)")
            st.caption("Estructura de turnos semanales y recargos según Ley 2101 de 2021.")
            df_jornadas = pd.DataFrame([
                {"Día": "Lunes", "Horas Ordinarias": "8.0 h", "Tipo de Jornada": "Ordinaria Diurna", "Recargo Legal": "1.00 (Base)"},
                {"Día": "Martes", "Horas Ordinarias": "8.0 h", "Tipo de Jornada": "Ordinaria Diurna", "Recargo Legal": "1.00 (Base)"},
                {"Día": "Miércoles", "Horas Ordinarias": "8.0 h", "Tipo de Jornada": "Ordinaria Diurna", "Recargo Legal": "1.00 (Base)"},
                {"Día": "Jueves", "Horas Ordinarias": "8.0 h", "Tipo de Jornada": "Ordinaria Diurna", "Recargo Legal": "1.00 (Base)"},
                {"Día": "Viernes", "Horas Ordinarias": "8.0 h", "Tipo de Jornada": "Ordinaria Diurna", "Recargo Legal": "1.00 (Base)"},
                {"Día": "Sábado", "Horas Ordinarias": "1.5 h", "Tipo de Jornada": "Ajuste Ley 2101", "Recargo Legal": "1.00 (Base)"},
                {"Día": "Domingo", "Horas Ordinarias": "0.0 h", "Tipo de Jornada": "Descanso Dominical", "Recargo Legal": "1.75 (Festivo)"},
                {"Día": "TOTAL SEMANAL", "Horas Ordinarias": "41.5 h", "Tipo de Jornada": "Jornada Completa", "Recargo Legal": "Sin horas extras"}
            ])
            render_fiori_table_html(
                df_jornadas,
                cols_order=["Día", "Horas Ordinarias", "Tipo de Jornada", "Recargo Legal"],
                numeric_cols=[],
                format_dict={},
                total_col=None,
                max_height="340px"
            )

    # =========================================================================
    # PESTAÑA 5: GOBERNANZA S&OP Y DATOS MAESTROS
    # =========================================================================
    with tab_gob:
        st.markdown("##### Reglas de Gobernanza S&OP y Sincronización Maestra")
        st.caption("Configura ventanas de congelamiento, horizontes de planeación y sincroniza los archivos maestros con SQLite.")

        with st.form("form_sop_governance"):
            gc1, gc2, gc3 = st.columns(3)
            with gc1:
                st.markdown("###### Horizontes de Planeación (Semanas)")
                h_corto = st.number_input("Corto Plazo (Webflowers):", value=int(cfg.gobernanza.horizonte_corto_plazo_semanas), step=1)
                h_medio = st.number_input("Mediano Plazo (Piedra):", value=int(cfg.gobernanza.horizonte_mediano_plazo_semanas), step=1)
                h_largo = st.number_input("Largo Plazo (Corporativo Anual):", value=int(cfg.gobernanza.horizonte_largo_plazo_semanas), step=1)

            with gc2:
                st.markdown("###### Ventana Congelada y Buffers")
                sem_piedra = st.number_input("Semanas en Piedra (Congeladas):", value=int(cfg.gobernanza.semanas_piedra), step=1)
                buf_cap = st.number_input("Techo Máximo de Asignación (%):", value=float(cfg.gobernanza.buffer_cap_pct), step=1.0)
                tol_canc = st.number_input("Tolerancia de Cancelación (%):", value=float(cfg.gobernanza.tolerancia_cancelacion_pct), step=1.0)

            with gc3:
                st.markdown("###### Umbrales de Compensación")
                umb_desp = st.number_input("Diferencia Despreciable (esquejes):", value=float(cfg.gobernanza.umbral_diferencia_despreciable), step=50.0)
                min_comp = st.number_input("Mínimo Cama Completa (esquejes):", value=float(cfg.gobernanza.minimo_compensacion_esquejes), step=100.0)
                alpha_glob = st.number_input("Alpha Global de Respaldo:", value=float(cfg.gobernanza.alpha_global_default), min_value=0.01, max_value=1.0, step=0.05)

            btn_save_gob = st.form_submit_button("Guardar Reglas de Gobernanza S&OP")

            if btn_save_gob:
                gob_row = db.query(OperacionGobernanzaConfig).first()
                if gob_row:
                    gob_row.horizonte_corto_plazo_semanas = int(h_corto)
                    gob_row.horizonte_mediano_plazo_semanas = int(h_medio)
                    gob_row.horizonte_largo_plazo_semanas = int(h_largo)
                    gob_row.semanas_piedra = int(sem_piedra)
                    gob_row.buffer_cap_pct = float(buf_cap)
                    gob_row.tolerancia_cancelacion_pct = float(tol_canc)
                    gob_row.umbral_diferencia_despreciable = float(umb_desp)
                    gob_row.minimo_compensacion_esquejes = float(min_comp)
                    gob_row.alpha_global_default = float(alpha_glob)
                    gob_row.updated_at = datetime.utcnow()

                    db.commit()
                    invalidate_config_cache()
                    st.success("Reglas de gobernanza S&OP actualizadas.")
                    st.rerun()

        # Monitor de Integridad Referencial y Tablas Maestras SQLite (planeacion.db)
        st.markdown("---")
        from app.services.sistema_service import obtener_reporte_integridad_sqlite, generar_backup_sqlite_bytes

        df_integ, df_integ_clean = obtener_reporte_integridad_sqlite(db)

        c_sync_head, c_sync_csv, c_sync_bak = st.columns([2.2, 1.4, 1.4], vertical_alignment="bottom")
        with c_sync_head:
            st.markdown("###### Monitor de Integridad Referencial y Tablas Maestras SQLite (planeacion.db)")
            st.caption("Supervisión en tiempo real de consistencia ACID, llaves foráneas y registros consolidados en la Base de Datos Única (SSOT).")
        with c_sync_csv:
            render_boton_exportar_erp(
                df=df_integ_clean,
                titulo="Reporte de Integridad Relacional SQLite",
                filename_base="reporte_integridad_sqlite_sop",
                key="btn_erp_integ_sqlite",
                sheet_name="Integridad_SQLite"
            )
        with c_sync_bak:
            backup_db_bytes = generar_backup_sqlite_bytes(db)

            st.download_button(
                label="Descargar Backup SQLite (.db)",
                data=backup_db_bytes,
                file_name=f"planeacion_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db",
                mime="application/x-sqlite3",
                use_container_width=True,
                key="btn_down_backup_sqlite"
            )

        render_fiori_table_html(
            df_integ,
            cols_order=["ENTIDAD S&OP", "TABLA SQLITE", "REGISTROS ACTIVOS", "INTEGRIDAD REFERENCIAL (FK)", "MODO DE PERSISTENCIA", "DESCRIPCIÓN DE DOMINIO"],
            numeric_cols=["REGISTROS ACTIVOS"],
            format_dict={},
            total_col=None,
            max_height=None
        )

        # Carga Manual de Insumos Maestros (Excel / CSV)
        st.markdown("---")
        st.markdown("###### Carga y Actualización de Archivos Maestros")
        st.caption("Carga nuevas versiones de archivos operativos para actualizar el catálogo de variedades, plano de siembras o pedido consolidado.")

        col_ins1, col_ins2, col_ins3 = st.columns(3)
        with col_ins1:
            with st.container(border=True):
                st.markdown("##### Catálogo de Variedades", help="Maestro oficial de tipos, colores y variedades.")
                from app.models.models import Variedad
                from app.services.variedad_service import procesar_archivos_variedades
                total_catalog = db.query(Variedad).count()
                st.info(f"**Registradas:** {total_catalog:,} variedades")

                if "ver_upload_vars_param" not in st.session_state:
                    st.session_state["ver_upload_vars_param"] = 0

                uploaded_vars = st.file_uploader(
                    "Cargar Listado(s) de Variedades",
                    type=["xlsx", "xls"],
                    accept_multiple_files=True,
                    key=f"upload_vars_param_{st.session_state['ver_upload_vars_param']}"
                )
                if uploaded_vars:
                    if st.button("Procesar Catálogo de Variedades", use_container_width=True, key="btn_proc_vars_param"):
                        with st.spinner("Procesando listados de variedades..."):
                            res = procesar_archivos_variedades(uploaded_vars, db)
                            st.session_state["ver_upload_vars_param"] += 1
                            st.success(f"Catálogo actualizado: {res.get('total_en_db', 0)} variedades.")
                            st.toast("Catálogo de Variedades actualizado exitosamente.")
                            st.rerun()

        with col_ins2:
            with st.container(border=True):
                st.markdown("##### Plano de Siembra", help="Inventario vivo actual en camas de cultivo.")
                from app.models.models import Siembra
                total_siembras = db.query(Siembra).count() if db else 0
                st.info(f"**Registradas:** {total_siembras:,} camas en suelo")

                if "ver_upload_siembras_param" not in st.session_state:
                    st.session_state["ver_upload_siembras_param"] = 0

                uploaded_file = st.file_uploader(
                    "Cargar nuevo archivo de Siembras",
                    type=["xlsx", "xls"],
                    key=f"upload_siembras_param_{st.session_state['ver_upload_siembras_param']}"
                )
                if uploaded_file is not None:
                    if st.button("Procesar Siembras", use_container_width=True, key="btn_proc_siembras_param"):
                        with st.spinner("Validando y procesando archivo de siembras..."):
                            import openpyxl
                            uploaded_file.seek(0)
                            wb_chk = openpyxl.load_workbook(uploaded_file, read_only=True)
                            sheets_chk = wb_chk.sheetnames
                            wb_chk.close()
                            if "Export" not in sheets_chk:
                                st.error(f"El archivo '{uploaded_file.name}' no tiene la hoja 'Export'.")
                            else:
                                file_path = "Siembra Actual (16).xlsx"
                                uploaded_file.seek(0)
                                with open(file_path, "wb") as f:
                                    f.write(uploaded_file.getbuffer())
                                from scripts.ingestar_siembra import ingestar_siembra_actual
                                ingestar_siembra_actual()
                                st.session_state["ver_upload_siembras_param"] += 1
                                st.success(f"Datos de siembra actualizados desde '{uploaded_file.name}'.")
                                st.toast("Archivo de siembras actualizado exitosamente.")
                                st.rerun()

        with col_ins3:
            with st.container(border=True):
                st.markdown("##### Pedido Consolidado", help="Compromisos de entrega y horizonte MVA.")
                from app.models.models import PedidoConsolidado
                total_pedidos = db.query(PedidoConsolidado).count() if db else 0
                st.info(f"**Registrados:** {total_pedidos:,} registros de pedido")

                if "ver_upload_pedido_param" not in st.session_state:
                    st.session_state["ver_upload_pedido_param"] = 0

                uploaded_pedido = st.file_uploader(
                    "Cargar nuevo Pedido Consolidado",
                    type=["xlsx", "xls"],
                    key=f"upload_pedido_param_{st.session_state['ver_upload_pedido_param']}"
                )
                if uploaded_pedido is not None:
                    if st.button("Procesar y Sincronizar Pedido", type="primary", use_container_width=True, key="btn_proc_pedido_param"):
                        with st.spinner("Sincronizando pedido consolidado..."):
                            from app.services.mva_service import sincronizar_pedido_consolidado_master
                            res_sync = sincronizar_pedido_consolidado_master(uploaded_pedido)
                            if res_sync.get("status") == "success":
                                st.cache_data.clear()
                                st.session_state["ver_upload_pedido_param"] += 1
                                st.success("Pedido Consolidado sincronizado exitosamente.")
                                st.toast("Pedido Consolidado sincronizado con éxito.")
                                st.rerun()
                            else:
                                st.error(f"Error procesando pedido: {res_sync.get('message', 'Desconocido')}")
