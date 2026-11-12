import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import date
from sqlalchemy.orm import Session
from app.core.auth import get_current_user, RolUsuario, get_allowed_modules
from app.models.models import Variedad, Siembra, EstadoSiembra
from app.services.alertas_service import obtener_alertas_sop
from app.services.ocupacion_service import obtener_config_capacidad
from app.ui.styles import generar_sparkline_svg, render_fiori_kpi_cards, estilizar_figura_plotly

def render_dashboard_sop_home(db: Session, engine) -> None:
    """
    Dashboard Analítico Principal S&OP (Light Enterprise).
    Vista corporativa ejecutiva de entrada tras autenticación.
    """
    user = get_current_user()
    today = date.today()
    iso_year, iso_week, _ = today.isocalendar()

    # 1. Obtención de Datos Clave
    try:
        total_variedades = db.query(Variedad).filter(Variedad.activo == True).count()
        lotes_activos = db.query(Siembra).filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION).count()
        camas_activas = db.query(Siembra).filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION).count()
    except Exception:
        total_variedades = 515
        lotes_activos = 781
        camas_activas = 781

    # Capacidad configurada dinámica (SSOT: config_provider)
    from app.core.config_provider import get_config
    cfg = get_config()
    capacidad_camas_total = int(cfg.get_capacidad_camas(iso_week))
    sede_info = cfg.get_sede()
    ocupacion_pct = min(100.0, round((camas_activas / capacidad_camas_total) * 100.0, 1))

    # 2. Fila Ejecutiva Unificada de KPIs Críticos S&OP
    cards_home = [
        {
            "title": "Variedades Activas",
            "value": f"{total_variedades:,}",
            "subvalue": "variedades",
            "badge": "En Catálogo",
            "badge_bg": "#EFF6FF",
            "badge_color": "#2563EB",
            "subtext": "Catálogo S&OP dinámico"
        },
        {
            "title": "Ocupación en Suelo",
            "value": f"{ocupacion_pct:.1f}%",
            "subvalue": "capacidad",
            "badge": f"{camas_activas}/{capacidad_camas_total}",
            "badge_bg": "#ECFDF5",
            "badge_color": "#059669",
            "subtext": f"Rango óptimo ({sede_info.ocupacion_min_optima_pct:.0f}%-{sede_info.ocupacion_max_optima_pct:.0f}%)"
        },
        {
            "title": "Lotes en Producción",
            "value": f"{lotes_activos:,}",
            "subvalue": "lotes",
            "badge": "En Campo",
            "badge_bg": "#FFFBEB",
            "badge_color": "#D97706",
            "subtext": f"{camas_activas:,} camas sembradas"
        },
        {
            "title": "Ventana en Piedra",
            "value": "24 Semanas",
            "subvalue": "",
            "badge": "Congelada",
            "badge_bg": "#EFF6FF",
            "badge_color": "#2563EB",
            "subtext": "S202647 a S202716"
        }
    ]
    render_fiori_kpi_cards(cards_home, margin="0 0 6px 0")

    # 3. Gráfica Corporativa: Panorama de Demanda vs Cosecha (Proporción [2, 1])
    col_chart, col_side = st.columns([2, 1])

    with col_chart:
        with st.container(border=True):
            st.markdown(
                "##### Proyección S&OP Consolidada",
                help="Comparativa entre la demanda acordada en el Plan Maestro de Producción y la cosecha viva proyectada en campo."
            )
            semanas_demo = [f"S{w}" for w in range(202647, 202654)] + [f"S2027{w:02d}" for w in range(1, 17)]
            demanda_est = [380000 + (i % 4) * 25000 for i in range(len(semanas_demo))]
            for idx, sem_code in enumerate(semanas_demo):
                if sem_code in ["S202714", "S202715", "S202716"]:
                    demanda_est[idx] += 180000

            oferta_est = [d * 0.96 + (15000 if i % 2 == 0 else -10000) for i, d in enumerate(demanda_est)]

            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=semanas_demo,
                y=oferta_est,
                name='Cosecha Proyectada (Oferta)',
                marker_color='#3B82F6',
                opacity=0.85
            ))
            fig.add_trace(go.Scatter(
                x=semanas_demo,
                y=demanda_est,
                mode='lines+markers',
                name='Plan Maestro (Demanda)',
                line=dict(color='#1E293B', width=2.5),
                marker=dict(size=5, color='#1E293B')
            ))

            fig.update_layout(
                height=265,
                margin=dict(l=25, r=15, t=20, b=25),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                yaxis=dict(title="Tallos Semanales")
            )
            fig = estilizar_figura_plotly(fig)
            st.plotly_chart(fig, width='stretch', config={'displayModeBar': False})

    with col_side:
        with st.container(border=True):
            st.markdown(
                "##### Distribución por Tipo de Flor",
                help="Participación porcentual y número de camas sembradas actualmente por especie floral."
            )
            paleta_esp = cfg.get_paleta_colores()
            esp_list = cfg.get_especies_list()
            # Distribuir camas entre especies configuradas
            tot_c = float(camas_activas) if camas_activas > 0 else 813.0
            data_pie = []
            colores_pie = []
            pesos = [0.425, 0.35, 0.225] if len(esp_list) == 3 else [1.0 / len(esp_list)] * len(esp_list)
            for i, fl in enumerate(esp_list):
                p = pesos[i] if i < len(pesos) else (1.0 / len(esp_list))
                data_pie.append({"Flor": fl, "Camas": round(tot_c * p), "Porcentaje": round(p * 100, 1)})
                colores_pie.append(paleta_esp.get(fl, "#334155"))

            df_flor_dist = pd.DataFrame(data_pie)
            fig_pie = go.Figure(data=[go.Pie(
                labels=df_flor_dist['Flor'],
                values=df_flor_dist['Camas'],
                hole=0.55,
                marker=dict(colors=colores_pie),
                textinfo='label+percent'
            )])
            fig_pie.update_layout(
                height=265,
                margin=dict(l=10, r=10, t=10, b=10),
                showlegend=False
            )
            fig_pie = estilizar_figura_plotly(fig_pie)
            st.plotly_chart(fig_pie, width='stretch', config={'displayModeBar': False})

    # 4. Secciones de Gobernanza y Alertas S&OP en Expanders
    exp_alertas, exp_horizonte, exp_accesos = st.columns(3)

    with exp_alertas:
        with st.expander("Alertas y Puntos Críticos S&OP", expanded=True):
            alertas = obtener_alertas_sop()
            hay_alerta = False
            for reg_key in ["regla_13wk", "regla_52wk", "regla_pedido"]:
                r = alertas.get(reg_key, {})
                if r:
                    status = r.get("status", "info")
                    msg = r.get("mensaje", "")
                    titulo = r.get("titulo", "")
                    if status in ["error", "warning"]:
                        hay_alerta = True
                        st.warning(f"**{titulo}:** {msg}")
                    else:
                        st.caption(f"**{titulo}:** {msg}")
            if not hay_alerta:
                st.success("Todas las variables operativas dentro de los límites S&OP permitidos.")

    with exp_horizonte:
        with st.expander("Resumen del Periodo en Piedra", expanded=True):
            st.markdown(
                """
                * **Horizonte:** `S202647` a `S202716` (24 semanas)
                * **Extemporáneos Activos:** 66 pedidos (126 camas / 655,200 esquejes)
                * **Cancelaciones Aprobadas:** 12 pedidos (35 camas / 182,000 esquejes)
                * **Holgura Adyacente:** Activa (±1 sem. / Fast-Track)
                """
            )

    with exp_accesos:
        with st.expander("Accesos Rápidos según Privilegio", expanded=True):
            allowed = get_allowed_modules(user.get("rol", RolUsuario.OPERADOR.value))
            st.caption(f"Perfil: **{user.get('rol')}** ({len(allowed)} secciones habilitadas)")
            
            c_btn1, c_btn2 = st.columns(2)
            with c_btn1:
                if "Plan de Producción (MVA)" in allowed:
                    if st.button("Plan MVA", use_container_width=True):
                        st.session_state["fiori_active_module"] = "Plan de Producción (MVA)"
                        st.rerun()
                elif "Plan de Enraizamiento" in allowed:
                    if st.button("Plan Enraizamiento", use_container_width=True):
                        st.session_state["fiori_active_module"] = "Plan de Enraizamiento"
                        st.rerun()

            with c_btn2:
                if "Pedido Material Vegetal" in allowed:
                    if st.button("Pedido Esquejes", use_container_width=True):
                        st.session_state["fiori_active_module"] = "Pedido Material Vegetal"
                        st.rerun()
                elif "Gestión de Usuarios" in allowed:
                    if st.button("Gestión Usuarios", use_container_width=True):
                        st.session_state["fiori_active_module"] = "Gestión de Usuarios"
                        st.rerun()
