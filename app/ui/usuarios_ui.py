import streamlit as st
import pandas as pd
from datetime import datetime
from sqlalchemy.orm import Session
from app.models.models import Usuario, RolUsuario
from app.core.auth import (
    hash_password,
    validate_username,
    validate_password_strength,
    get_current_user
)
from app.ui.styles import render_fiori_table_html, render_fiori_kpi_cards
from app.services.auditoria_service import registrar_evento_auditoria, obtener_historial_auditoria

def render_usuarios_module(db: Session) -> None:
    """
    Módulo Administrativo de Gestión de Usuarios y Control de Acceso (RBAC).
    Exclusivo para usuarios con Rol de Administrador.
    """
    user_actual = get_current_user()
    if user_actual.get("rol") != RolUsuario.ADMINISTRADOR.value:
        st.error("**Acceso Restringido:** Esta sección está reservada exclusivamente para Administradores del Sistema.")
        st.info("Si requieres permisos adicionales, por favor solicita la elevación de tu rol a la Gerencia de Operaciones.")
        return

    # 1. Métricas Principales de Seguridad
    usuarios_db = db.query(Usuario).order_by(Usuario.id.asc()).all()
    tot_users = len(usuarios_db)
    activos_users = sum(1 for u in usuarios_db if u.activo)
    inactivos_users = tot_users - activos_users
    admins = sum(1 for u in usuarios_db if u.rol == RolUsuario.ADMINISTRADOR.value)
    planeadores = sum(1 for u in usuarios_db if u.rol == RolUsuario.PLANEADOR.value)
    operadores = sum(1 for u in usuarios_db if u.rol == RolUsuario.OPERADOR.value)

    kpis = [
        {
            "title": "TOTAL DE CUENTAS",
            "value": f"{tot_users}",
            "subvalue": "usuarios",
            "badge": "Sistema",
            "badge_bg": "#EFF6FF",
            "badge_color": "#1E40AF",
            "status": "info",
            "subtext": "Usuarios registrados en sistema"
        },
        {
            "title": "CUENTAS ACTIVAS",
            "value": f"{activos_users}",
            "subvalue": f"de {tot_users}",
            "badge": f"{inactivos_users} bloq." if inactivos_users > 0 else "100% activas",
            "badge_bg": "#ECFDF5" if inactivos_users == 0 else "#FEF2F2",
            "badge_color": "#047857" if inactivos_users == 0 else "#B91C1C",
            "status": "success" if inactivos_users == 0 else "neutral",
            "subtext": "Con acceso habilitado"
        },
        {
            "title": "ADMINISTRADORES",
            "value": f"{admins}",
            "subvalue": "cuentas",
            "badge": "Seguridad",
            "badge_bg": "#F1F5F9",
            "badge_color": "#334155",
            "status": "neutral",
            "subtext": "Privilegio de control total"
        },
        {
            "title": "ROLES OPERATIVOS",
            "value": f"{planeadores} / {operadores}",
            "subvalue": "perfiles",
            "badge": "S&OP",
            "badge_bg": "#F8FAFC",
            "badge_color": "#475569",
            "status": "neutral",
            "subtext": "Planeadores / Operadores"
        }
    ]
    render_fiori_kpi_cards(kpis, margin="0 0 16px 0")

    # 2. Pestañas de Gestión
    tab_dir, tab_crear, tab_editar = st.tabs([
        "Directorio de Usuarios",
        "Registrar Nuevo Usuario",
        "Modificar Rol y Credenciales"
    ])

    # -------------------------------------------------------------------------
    # TAB 1: DIRECTORIO DE USUARIOS
    # -------------------------------------------------------------------------
    with tab_dir:
        if not usuarios_db:
            st.info("No se encontraron usuarios en la base de datos.")
        else:
            data_tabla = []
            for u in usuarios_db:
                data_tabla.append({
                    "ID": u.id,
                    "Usuario": u.username,
                    "Nombre_Completo": u.nombre_completo,
                    "Email": u.email or "Sin email",
                    "Rol": u.rol,
                    "Estado": "Activo" if u.activo else "Bloqueado",
                    "Ultimo_Acceso": u.ultimo_login or "Nunca",
                    "Fecha_Creacion": u.creado_en or "Inicial"
                })
            df_usuarios = pd.DataFrame(data_tabla)

            c_dir1, c_dir2 = st.columns([4, 1], vertical_alignment="bottom")
            with c_dir1:
                st.markdown("##### Directorio Oficial de Cuentas y Accesos")
                st.caption(f"Total de {tot_users} cuentas registradas bajo modelo de seguridad RBAC.")
            with c_dir2:
                csv_users = df_usuarios.to_csv(index=False).encode('utf-8')
                st.download_button(
                    label="Descargar Directorio (CSV)",
                    data=csv_users,
                    file_name="directorio_usuarios_sop.csv",
                    mime="text/csv",
                    use_container_width=True
                )

            render_fiori_table_html(df_usuarios, max_height=None)

            # Matriz RBAC Oficial y Políticas de Seguridad Criptográfica
            st.markdown("---")
            c_rbac_left, c_rbac_right = st.columns([1.618, 1.0])
            with c_rbac_left:
                badge_total = '<span style="background-color: #ECFDF5; color: #047857; padding: 2px 7px; border-radius: 4px; font-weight: 700; font-size: 0.75rem; border: 1px solid #A7F3D0;">Control Total</span>'
                badge_op = '<span style="background-color: #EFF6FF; color: #1D4ED8; padding: 2px 7px; border-radius: 4px; font-weight: 600; font-size: 0.75rem; border: 1px solid #BFDBFE;">Lectura y Operación</span>'
                badge_ro = '<span style="background-color: #F8FAFC; color: #475569; padding: 2px 7px; border-radius: 4px; font-weight: 600; font-size: 0.75rem; border: 1px solid #CBD5E1;">Solo Lectura</span>'
                badge_na = '<span style="background-color: #FEF2F2; color: #B91C1C; padding: 2px 7px; border-radius: 4px; font-weight: 600; font-size: 0.75rem; border: 1px solid #FECACA;">Sin Acceso</span>'

                matriz_data = [
                    {"Módulo S&OP": "1. Balance de Oferta y Demanda S&OP", "Administrador": badge_total, "Planeador": badge_total, "Operador": badge_ro},
                    {"Módulo S&OP": "2. Programación de Enraizamiento", "Administrador": badge_total, "Planeador": badge_total, "Operador": badge_op},
                    {"Módulo S&OP": "3. Abastecimiento de Esquejes", "Administrador": badge_total, "Planeador": badge_total, "Operador": badge_op},
                    {"Módulo S&OP": "4. Programación y Corte Diario", "Administrador": badge_total, "Planeador": badge_total, "Operador": badge_op},
                    {"Módulo S&OP": "5. Forecast Accuracy y WAPE", "Administrador": badge_total, "Planeador": badge_op, "Operador": badge_ro},
                    {"Módulo S&OP": "6. Optimización de Capacidad (Camas)", "Administrador": badge_total, "Planeador": badge_total, "Operador": badge_ro},
                    {"Módulo S&OP": "7. Curvas e Índices - Campo", "Administrador": badge_total, "Planeador": badge_total, "Operador": badge_ro},
                    {"Módulo S&OP": "8. Comité y Actas S&OP", "Administrador": badge_total, "Planeador": badge_op, "Operador": badge_ro},
                    {"Módulo S&OP": "9. Dashboard Ejecutivo S&OP", "Administrador": badge_total, "Planeador": badge_op, "Operador": badge_ro},
                    {"Módulo S&OP": "10. Parametrización y Gobernanza", "Administrador": badge_total, "Planeador": badge_ro, "Operador": badge_na},
                    {"Módulo S&OP": "11. Gestión de Usuarios", "Administrador": badge_total, "Planeador": badge_na, "Operador": badge_na}
                ]
                df_rbac = pd.DataFrame(matriz_data)

                c_rm1, c_rm2 = st.columns([3, 1.5], vertical_alignment="bottom")
                with c_rm1:
                    st.markdown("###### Matriz Oficial de Control de Acceso por Rol (RBAC — 11 Módulos S&OP)")
                    st.caption("Políticas granulares de acceso y privilegios según el perfil de seguridad asignado.")
                with c_rm2:
                    df_rbac_clean = pd.DataFrame([
                        {
                            "Módulo S&OP": r["Módulo S&OP"],
                            "Administrador": "Control Total",
                            "Planeador": "Control Total" if "Control Total" in r["Planeador"] else ("Lectura y Operación" if "Lectura" in r["Planeador"] else ("Solo Lectura" if "Solo" in r["Planeador"] else "Sin Acceso")),
                            "Operador": "Lectura y Operación" if "Lectura y Operación" in r["Operador"] else ("Solo Lectura" if "Solo Lectura" in r["Operador"] else "Sin Acceso")
                        }
                        for r in matriz_data
                    ])
                    csv_rbac = df_rbac_clean.to_csv(index=False).encode('utf-8')
                    st.download_button(
                        label="Descargar Matriz RBAC (CSV)",
                        data=csv_rbac,
                        file_name="matriz_rbac_sop_11_modulos.csv",
                        mime="text/csv",
                        use_container_width=True,
                        key="btn_down_rbac_matriz"
                    )

                render_fiori_table_html(
                    df_rbac,
                    cols_order=["Módulo S&OP", "Administrador", "Planeador", "Operador"],
                    numeric_cols=[],
                    format_dict={},
                    total_col=None,
                    max_height=None
                )

            with c_rbac_right:
                st.markdown("###### Políticas Activas de Seguridad Criptográfica y Sesión")
                politicas_html = """
                <div style="background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px; padding: 14px 16px; box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);">
                    <div style="margin-bottom: 10px; border-bottom: 1px solid #E2E8F0; padding-bottom: 6px;">
                        <span style="font-size: 0.70rem; color: #64748B; display: block; font-weight: 600;">ALGORITMO DE HASHING</span>
                        <span style="font-size: 0.80rem; font-weight: 700; color: #1E293B;">Bcrypt 12 Rounds con Salt Aleatorio</span>
                    </div>
                    <div style="margin-bottom: 10px; border-bottom: 1px solid #E2E8F0; padding-bottom: 6px;">
                        <span style="font-size: 0.70rem; color: #64748B; display: block; font-weight: 600;">TIEMPO DE INACTIVIDAD</span>
                        <span style="font-size: 0.80rem; font-weight: 700; color: #1E293B;">Auto-Logout tras 10 min de Inactividad</span>
                    </div>
                    <div style="margin-bottom: 10px; border-bottom: 1px solid #E2E8F0; padding-bottom: 6px;">
                        <span style="font-size: 0.70rem; color: #64748B; display: block; font-weight: 600;">COMPLEJIDAD DE CONTRASEÑA</span>
                        <span style="font-size: 0.80rem; font-weight: 700; color: #1E293B;">Mínimo 6 chars • Validación Regex Alfanumérica</span>
                    </div>
                    <div style="margin-bottom: 10px; border-bottom: 1px solid #E2E8F0; padding-bottom: 6px;">
                        <span style="font-size: 0.70rem; color: #64748B; display: block; font-weight: 600;">PREVENCIÓN DE BLOQUEO</span>
                        <span style="font-size: 0.80rem; font-weight: 700; color: #166534;">Anti-Auto-Lockout de Administrador en Sesión</span>
                    </div>
                    <div style="font-size: 0.69rem; color: #64748B; background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 4px; padding: 8px 10px; line-height: 1.35;">
                        <b>Estándar Corporativo:</b> Arquitectura alineada a normativas ISO/IEC 27001 y directrices OWASP Top 10 para prevención de fugas y control de sesiones seguras.
                    </div>
                </div>
                """
                st.markdown(politicas_html, unsafe_allow_html=True)

    # -------------------------------------------------------------------------
    # TAB 2: REGISTRAR NUEVO USUARIO
    # -------------------------------------------------------------------------
    with tab_crear:
        c_crear_form, c_crear_scope = st.columns([1.618, 1.0])
        with c_crear_form:
            with st.form("form_crear_usuario", clear_on_submit=True):
                st.markdown("##### Alta de Nueva Cuenta en el Sistema")
                c_nu1, c_nu2 = st.columns(2)
                with c_nu1:
                    new_user = st.text_input("Usuario (Login):", placeholder="ej: j.perez").strip().lower()
                    new_nombre = st.text_input("Nombre Completo:", placeholder="ej: Juan Pérez").strip()
                    new_email = st.text_input("Correo Electrónico:", placeholder="juan.perez@flores.com").strip()
                with c_nu2:
                    new_rol = st.selectbox(
                        "Rol Asignado (Privilegio RBAC):",
                        [RolUsuario.OPERADOR.value, RolUsuario.PLANEADOR.value, RolUsuario.ADMINISTRADOR.value]
                    )
                    new_pass = st.text_input("Contraseña Temporal:", type="password", placeholder="Mínimo 6 caracteres").strip()
                    new_pass_conf = st.text_input("Confirmar Contraseña:", type="password").strip()

                btn_crear = st.form_submit_button("Crear y Habilitar Usuario", type="primary", use_container_width=True)

                if btn_crear:
                    ok_u, msg_u = validate_username(new_user)
                    ok_p, msg_p = validate_password_strength(new_pass)

                    if not ok_u:
                        st.error(f"{msg_u}")
                    elif not new_nombre:
                        st.error("El nombre completo es obligatorio.")
                    elif not ok_p:
                        st.error(f"{msg_p}")
                    elif new_pass != new_pass_conf:
                        st.error("Las contraseñas no coinciden.")
                    else:
                        existe = db.query(Usuario).filter(Usuario.username == new_user).first()
                        if existe:
                            st.error(f"El nombre de usuario '{new_user}' ya se encuentra registrado.")
                        else:
                            try:
                                nuevo_u = Usuario(
                                    username=new_user,
                                    nombre_completo=new_nombre,
                                    email=new_email,
                                    password_hash=hash_password(new_pass),
                                    rol=new_rol,
                                    activo=True,
                                    creado_en=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                )
                                db.add(nuevo_u)
                                db.commit()
                                registrar_evento_auditoria(
                                    db=db,
                                    usuario=user_actual.get("username", "admin"),
                                    nombre=user_actual.get("nombre", "Administrador"),
                                    rol=user_actual.get("rol", "Administrador"),
                                    evento=f"Alta de Nuevo Usuario: {new_user} ({new_rol})"
                                )
                                st.success(f"Usuario '{new_user}' ({new_rol}) creado exitosamente.")
                                st.rerun()
                            except Exception as e_add:
                                db.rollback()
                                st.error(f"Error al registrar usuario: {e_add}")

        with c_crear_scope:
            st.markdown("###### Alcance de Privilegios por Perfil RBAC")
            scope_card_html = """
            <div style="background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px; padding: 14px 16px; box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);">
                <div style="margin-bottom: 10px; border-bottom: 1px solid #E2E8F0; padding-bottom: 8px;">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
                        <span style="font-size: 0.78rem; font-weight: 700; color: #047857; background: #ECFDF5; border: 1px solid #A7F3D0; padding: 2px 7px; border-radius: 4px;">ADMINISTRADOR</span>
                        <span style="font-size: 0.68rem; color: #64748B;">Acceso Universal</span>
                    </div>
                    <div style="font-size: 0.72rem; color: #334155; line-height: 1.35;">
                        Control absoluto sobre los 11 módulos S&OP, gestión de usuarios, calibración de curvas, cambio de infraestructura física y firma de actas de comité.
                    </div>
                </div>
                <div style="margin-bottom: 10px; border-bottom: 1px solid #E2E8F0; padding-bottom: 8px;">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
                        <span style="font-size: 0.78rem; font-weight: 700; color: #1D4ED8; background: #EFF6FF; border: 1px solid #BFDBFE; padding: 2px 7px; border-radius: 4px;">PLANEADOR</span>
                        <span style="font-size: 0.68rem; color: #64748B;">Operación Táctica</span>
                    </div>
                    <div style="font-size: 0.72rem; color: #334155; line-height: 1.35;">
                        Balance S&OP, optimización de camas, abastecimiento de esquejes, programación de enraizamiento y corte. Lectura en actas y gobernanza.
                    </div>
                </div>
                <div>
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
                        <span style="font-size: 0.78rem; font-weight: 700; color: #475569; background: #F8FAFC; border: 1px solid #CBD5E1; padding: 2px 7px; border-radius: 4px;">OPERADOR</span>
                        <span style="font-size: 0.68rem; color: #64748B;">Captura en Campo</span>
                    </div>
                    <div style="font-size: 0.72rem; color: #334155; line-height: 1.35;">
                        Registro diario de corte de tallos, avance operativo de enraizamiento y visualización solo lectura de balances ejecutivos. Sin acceso a gobernanza.
                    </div>
                </div>
            </div>
            """
            st.markdown(scope_card_html, unsafe_allow_html=True)

        st.markdown("---")
        st.markdown("###### Guía Rápida de Gobernanza de Cuentas y Seguridad de Acceso")
        c_g1, c_g2, c_g3 = st.columns(3)
        with c_g1:
            st.markdown("""
            <div style="background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 6px; padding: 12px 14px; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);">
                <div style="font-weight: 700; font-size: 0.78rem; color: #0F172A; margin-bottom: 4px;">1. Solicitud y Aprobación</div>
                <div style="font-size: 0.71rem; color: #475569; line-height: 1.35;">Toda alta de nuevo usuario debe contar con visto bueno del Director de Operaciones o Gerente de Planta.</div>
            </div>
            """, unsafe_allow_html=True)
        with c_g2:
            st.markdown("""
            <div style="background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 6px; padding: 12px 14px; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);">
                <div style="font-weight: 700; font-size: 0.78rem; color: #0F172A; margin-bottom: 4px;">2. Principio de Menor Privilegio</div>
                <div style="font-size: 0.71rem; color: #475569; line-height: 1.35;">Asignar el rol mínimo necesario (Operador para campo/empaque, Planeador para S&OP, Administrador solo IT/Gobernanza).</div>
            </div>
            """, unsafe_allow_html=True)
        with c_g3:
            st.markdown("""
            <div style="background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 6px; padding: 12px 14px; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);">
                <div style="font-weight: 700; font-size: 0.78rem; color: #0F172A; margin-bottom: 4px;">3. Trazabilidad y Baja de Cuentas</div>
                <div style="font-size: 0.71rem; color: #475569; line-height: 1.35;">Las cuentas inactivas o de personal retirado deben ser bloqueadas inmediatamente desde la Pestaña 3.</div>
            </div>
            """, unsafe_allow_html=True)

    # -------------------------------------------------------------------------
    # TAB 3: MODIFICAR ROL Y CREDENCIALES
    # -------------------------------------------------------------------------
    with tab_editar:
        st.markdown("##### Mantenimiento de Cuentas y Reseteo de Credenciales")
        mapa_users = {f"{u.id} - {u.username} ({u.nombre_completo})": u for u in usuarios_db}
        sel_label = st.selectbox("Seleccionar Usuario a Modificar:", list(mapa_users.keys()), key="sel_user_mod")
        u_sel = mapa_users[sel_label]

        col_ed1, col_ed2 = st.columns(2)
        with col_ed1:
            st.markdown(f"**Usuario:** `{u_sel.username}`")
            st.markdown(f"**Nombre:** {u_sel.nombre_completo}")
            st.markdown(f"**Último Acceso:** {u_sel.ultimo_login or 'Sin registro'}")

            nuevo_rol_sel = st.selectbox(
                "Modificar Rol:",
                [RolUsuario.OPERADOR.value, RolUsuario.PLANEADOR.value, RolUsuario.ADMINISTRADOR.value],
                index=[RolUsuario.OPERADOR.value, RolUsuario.PLANEADOR.value, RolUsuario.ADMINISTRADOR.value].index(u_sel.rol)
            )

            estado_activo = st.toggle("Cuenta Activa / Habilitada", value=bool(u_sel.activo), key=f"tog_act_{u_sel.id}")

            if st.button("Guardar Cambios de Perfil", type="primary", use_container_width=True):
                if u_sel.username == user_actual.get("username") and not estado_activo:
                    st.error("No puedes deshabilitar tu propia cuenta mientras estás en sesión.")
                else:
                    try:
                        u_sel.rol = nuevo_rol_sel
                        u_sel.activo = estado_activo
                        db.commit()
                        registrar_evento_auditoria(
                            db=db,
                            usuario=user_actual.get("username", "admin"),
                            nombre=user_actual.get("nombre", "Administrador"),
                            rol=user_actual.get("rol", "Administrador"),
                            evento=f"Modificación Perfil: {u_sel.username} -> {nuevo_rol_sel} (Activo={estado_activo})"
                        )
                        st.success(f"Perfil de '{u_sel.username}' actualizado.")
                        st.rerun()
                    except Exception as e_up:
                        db.rollback()
                        st.error(f"Error actualizando perfil: {e_up}")

        with col_ed2:
            st.markdown("###### Reseteo Forzoso de Contraseña")
            with st.form(f"form_reset_{u_sel.id}"):
                p_reset1 = st.text_input("Nueva Contraseña:", type="password").strip()
                p_reset2 = st.text_input("Confirmar Nueva Contraseña:", type="password").strip()
                btn_reset = st.form_submit_button("Aplicar Nueva Contraseña", use_container_width=True)

                if btn_reset:
                    ok_pr, msg_pr = validate_password_strength(p_reset1)
                    if not ok_pr:
                        st.error(f"{msg_pr}")
                    elif p_reset1 != p_reset2:
                        st.error("Las contraseñas no coinciden.")
                    else:
                        try:
                            u_sel.password_hash = hash_password(p_reset1)
                            db.commit()
                            registrar_evento_auditoria(
                                db=db,
                                usuario=user_actual.get("username", "admin"),
                                nombre=user_actual.get("nombre", "Administrador"),
                                rol=user_actual.get("rol", "Administrador"),
                                evento=f"Reseteo Forzoso de Credenciales: {u_sel.username}"
                            )
                            st.success(f"Contraseña reseteada con éxito para '{u_sel.username}'.")
                        except Exception as e_res:
                            db.rollback()
                            st.error(f"Error al resetear contraseña: {e_res}")

        st.markdown("---")
        # Auditoría de Últimos Accesos y Estado de Sesiones RBAC
        c_aud_head, c_aud_btn = st.columns([3.5, 1.5], vertical_alignment="bottom")
        with c_aud_head:
            st.markdown("###### Auditoría de Últimos Accesos y Estado de Sesiones RBAC")
            st.caption("Registro histórico de trazabilidad de inicios de sesión y estado criptográfico de tokens de usuario.")

        df_aud = obtener_historial_auditoria(db)

        with c_aud_btn:
            if not df_aud.empty:
                df_aud_clean = pd.DataFrame([
                    {
                        "ID": r["ID"],
                        "Usuario": r["Usuario"],
                        "Nombre": r["Nombre"],
                        "Rol Asignado": r["Rol Asignado"],
                        "Evento": r["Evento Registrado"],
                        "Estado": "Habilitada" if "Habilitada" in str(r["Estado de Cuenta"]) else "Bloqueada",
                        "Fecha": r["Fecha y Hora"],
                        "Terminal": r["Terminal / Origen"],
                        "Token": "Activo" if "Activo" in str(r["Estado de Token"]) else "Cerrada",
                        "Cifrado": r["Cifrado"]
                    }
                    for _, r in df_aud.iterrows()
                ])
                csv_aud = df_aud_clean.to_csv(index=False).encode('utf-8')
            else:
                csv_aud = b"ID,Usuario,Nombre,Rol Asignado,Evento,Estado,Fecha,Terminal,Token,Cifrado\n"
            st.download_button(
                label="Descargar Auditoría de Sesiones (CSV)",
                data=csv_aud,
                file_name="auditoria_sesiones_rbac.csv",
                mime="text/csv",
                use_container_width=True,
                key="btn_down_aud_sesiones"
            )

        render_fiori_table_html(
            df_aud,
            cols_order=["ID", "Usuario", "Nombre", "Rol Asignado", "Evento Registrado", "Estado de Cuenta", "Fecha y Hora", "Terminal / Origen", "Estado de Token", "Cifrado"],
            numeric_cols=["ID"],
            format_dict={},
            total_col=None,
            max_height=None
        )
