import streamlit as st
import pandas as pd
from datetime import datetime
from sqlalchemy.orm import Session
from app.models.models import Usuario, RolUsuario
from app.core.auth import (
    ALL_SOP_MODULES,
    hash_password,
    validate_username,
    validate_password_strength,
    get_current_user,
    asegurar_roles_base,
    listar_roles_rbac,
    guardar_rol_rbac,
    eliminar_rol_rbac,
)
from app.ui.styles import render_fiori_table_html, render_fiori_kpi_cards, render_boton_exportar_erp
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
    asegurar_roles_base(db)
    roles_rbac = listar_roles_rbac(db)
    nombres_roles = [r["nombre"] for r in roles_rbac]

    usuarios_db = db.query(Usuario).order_by(Usuario.id.asc()).all()
    tot_users = len(usuarios_db)
    activos_users = sum(1 for u in usuarios_db if u.activo)
    inactivos_users = tot_users - activos_users
    admins = sum(1 for u in usuarios_db if u.rol == RolUsuario.ADMINISTRADOR.value)
    roles_custom = sum(1 for r in roles_rbac if not r.get("es_sistema", False))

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
            "title": "ROLES RBAC",
            "value": f"{len(roles_rbac)}",
            "subvalue": "roles",
            "badge": f"{roles_custom} pers." if roles_custom > 0 else "Base",
            "badge_bg": "#F8FAFC",
            "badge_color": "#475569",
            "status": "neutral",
            "subtext": "Perfiles configurados en SQLite"
        }
    ]
    render_fiori_kpi_cards(kpis, margin="0 0 16px 0")

    # 2. Pestañas de Gestión
    tab_dir, tab_crear, tab_editar, tab_roles = st.tabs([
        "Directorio de Usuarios",
        "Registrar Nuevo Usuario",
        "Modificar Rol y Credenciales",
        "Roles y Permisos RBAC"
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

            c_dir1, c_dir2 = st.columns([2.618, 1.0], vertical_alignment="bottom")
            with c_dir1:
                st.markdown("##### Directorio Oficial de Cuentas y Accesos")
                st.caption(f"Total de {tot_users} cuentas registradas bajo modelo de seguridad RBAC.")
            with c_dir2:
                render_boton_exportar_erp(
                    df=df_usuarios,
                    titulo="Directorio Oficial de Cuentas y Accesos",
                    filename_base="directorio_usuarios_sop",
                    key="btn_erp_directorio_usuarios",
                    sheet_name="Usuarios_SOP"
                )

            render_fiori_table_html(df_usuarios, max_height=None)

            # Matriz RBAC Oficial y Políticas de Seguridad Criptográfica
            st.markdown("---")
            c_rbac_left, c_rbac_right = st.columns([1.618, 1.0])
            with c_rbac_left:
                badge_ok = '<span style="background-color: #ECFDF5; color: #047857; padding: 2px 7px; border-radius: 4px; font-weight: 700; font-size: 0.75rem; border: 1px solid #A7F3D0;">Acceso</span>'
                badge_na = '<span style="background-color: #FEF2F2; color: #B91C1C; padding: 2px 7px; border-radius: 4px; font-weight: 600; font-size: 0.75rem; border: 1px solid #FECACA;">Sin Acceso</span>'

                matriz_data = []
                matriz_clean = []
                for idx_m, mod_name in enumerate(ALL_SOP_MODULES, start=1):
                    row_html = {"Módulo S&OP": f"{idx_m}. {mod_name}"}
                    row_xls = {"Módulo S&OP": f"{idx_m}. {mod_name}"}
                    for r_info in roles_rbac:
                        r_nom = r_info["nombre"]
                        tiene = mod_name in r_info["modulos"]
                        row_html[r_nom] = badge_ok if tiene else badge_na
                        row_xls[r_nom] = "Acceso" if tiene else "Sin Acceso"
                    matriz_data.append(row_html)
                    matriz_clean.append(row_xls)

                df_rbac = pd.DataFrame(matriz_data)
                df_rbac_clean = pd.DataFrame(matriz_clean)

                c_rm1, c_rm2 = st.columns([1.618, 1.0], vertical_alignment="bottom")
                with c_rm1:
                    st.markdown(f"###### Matriz Oficial de Control de Acceso por Rol (RBAC — {len(ALL_SOP_MODULES)} Módulos)")
                    st.caption("Permisos activos por módulo leídos en tiempo real desde SQLite.")
                with c_rm2:
                    render_boton_exportar_erp(
                        df=df_rbac_clean,
                        titulo="Matriz Oficial de Control de Acceso por Rol (RBAC)",
                        filename_base="matriz_rbac_sop_modulos",
                        key="btn_erp_rbac_matriz",
                        sheet_name="Matriz_RBAC"
                    )

                render_fiori_table_html(
                    df_rbac,
                    cols_order=["Módulo S&OP"] + nombres_roles,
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
                        nombres_roles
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
            bloques_roles = []
            for r_info in roles_rbac:
                r_nom = r_info["nombre"]
                r_desc = r_info.get("descripcion") or "Perfil configurado en matriz RBAC."
                n_mods = len(r_info.get("modulos", []))
                bloques_roles.append(
                    f'<div style="margin-bottom: 10px; border-bottom: 1px solid #E2E8F0; padding-bottom: 8px;">'
                    f'<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">'
                    f'<span style="font-size: 0.78rem; font-weight: 700; color: #1E40AF; background: #EFF6FF; border: 1px solid #BFDBFE; padding: 2px 7px; border-radius: 4px;">{r_nom.upper()}</span>'
                    f'<span style="font-size: 0.68rem; color: #64748B;">{n_mods} / {len(ALL_SOP_MODULES)} módulos</span>'
                    f'</div>'
                    f'<div style="font-size: 0.72rem; color: #334155; line-height: 1.35;">{r_desc}</div>'
                    f'</div>'
                )
            scope_card_html = (
                '<div style="background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px; padding: 14px 16px; box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);">'
                + "".join(bloques_roles)
                + '</div>'
            )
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

            idx_rol_actual = nombres_roles.index(u_sel.rol) if u_sel.rol in nombres_roles else 0
            nuevo_rol_sel = st.selectbox(
                "Modificar Rol:",
                nombres_roles,
                index=idx_rol_actual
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
        c_aud_head, c_aud_btn = st.columns([2.618, 1.0], vertical_alignment="bottom")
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
            else:
                df_aud_clean = pd.DataFrame(columns=["ID", "Usuario", "Nombre", "Rol Asignado", "Evento", "Estado", "Fecha", "Terminal", "Token", "Cifrado"])
            render_boton_exportar_erp(
                df=df_aud_clean,
                titulo="Auditoría de Sesiones y Trazabilidad RBAC",
                filename_base="auditoria_sesiones_rbac",
                key="btn_erp_aud_sesiones",
                sheet_name="Auditoria_RBAC"
            )

        render_fiori_table_html(
            df_aud,
            cols_order=["ID", "Usuario", "Nombre", "Rol Asignado", "Evento Registrado", "Estado de Cuenta", "Fecha y Hora", "Terminal / Origen", "Estado de Token", "Cifrado"],
            numeric_cols=["ID"],
            format_dict={},
            total_col=None,
            max_height=None
        )

    # -------------------------------------------------------------------------
    # TAB 4: ROLES Y PERMISOS RBAC
    # -------------------------------------------------------------------------
    with tab_roles:
        st.markdown("##### Administración de Roles y Permisos por Módulo")
        st.caption("Crea roles personalizados, define exactamente qué módulos puede abrir cada rol o ajusta los permisos de roles existentes.")

        c_rol_new, c_rol_edit = st.columns([1.0, 1.618], vertical_alignment="top")

        with c_rol_new:
            with st.container(border=True):
                st.markdown("###### Crear Nuevo Rol")
                with st.form("form_crear_rol_rbac", clear_on_submit=True):
                    rol_nuevo_nombre = st.text_input("Nombre del Rol:", placeholder="ej: Supervisor Poscosecha")
                    rol_nuevo_desc = st.text_input("Descripción breve:", placeholder="ej: Consulta de corte diario y curvas")
                    rol_nuevo_mods = st.multiselect(
                        "Módulos Permitidos:",
                        options=ALL_SOP_MODULES,
                        default=["Inicio / Dashboard S&OP"]
                    )
                    if st.form_submit_button("Crear Rol RBAC", type="primary", use_container_width=True):
                        ok_r, msg_r = guardar_rol_rbac(
                            db=db,
                            nombre=rol_nuevo_nombre,
                            modulos=rol_nuevo_mods,
                            descripcion=rol_nuevo_desc,
                            es_nuevo=True
                        )
                        if ok_r:
                            registrar_evento_auditoria(
                                db=db,
                                usuario=user_actual.get("username", "admin"),
                                nombre=user_actual.get("nombre", "Administrador"),
                                rol=user_actual.get("rol", "Administrador"),
                                evento=f"Creación de Rol RBAC: {rol_nuevo_nombre.strip()} ({len(rol_nuevo_mods)} módulos)"
                            )
                            st.success(msg_r)
                            st.rerun()
                        else:
                            st.error(msg_r)

        with c_rol_edit:
            with st.container(border=True):
                st.markdown("###### Modificar Accesos de Rol Existente")
                rol_edit_sel = st.selectbox("Seleccionar Rol a Configurar:", options=nombres_roles, key="sel_rol_edit_rbac")
                info_rol_sel = next((r for r in roles_rbac if r["nombre"] == rol_edit_sel), {"descripcion": "", "modulos": [], "es_sistema": True})

                desc_edit = st.text_input("Descripción del Rol:", value=info_rol_sel.get("descripcion", ""), key=f"desc_rol_{rol_edit_sel}")
                mods_edit = st.multiselect(
                    "Módulos Habilitados para este Rol:",
                    options=ALL_SOP_MODULES,
                    default=info_rol_sel.get("modulos", []),
                    key=f"mods_rol_{rol_edit_sel}"
                )

                c_btn_r1, c_btn_r2 = st.columns([1.618, 1.0])
                with c_btn_r1:
                    if st.button("Guardar Permisos del Rol", type="primary", use_container_width=True, key="btn_save_rol_rbac"):
                        ok_upd, msg_upd = guardar_rol_rbac(
                            db=db,
                            nombre=rol_edit_sel,
                            modulos=mods_edit,
                            descripcion=desc_edit,
                            es_nuevo=False
                        )
                        if ok_upd:
                            registrar_evento_auditoria(
                                db=db,
                                usuario=user_actual.get("username", "admin"),
                                nombre=user_actual.get("nombre", "Administrador"),
                                rol=user_actual.get("rol", "Administrador"),
                                evento=f"Actualización Permisos Rol RBAC: {rol_edit_sel} ({len(mods_edit)} módulos)"
                            )
                            st.success(msg_upd)
                            st.rerun()
                        else:
                            st.error(msg_upd)
                with c_btn_r2:
                    if not info_rol_sel.get("es_sistema", True):
                        if st.button("Eliminar Rol", type="secondary", use_container_width=True, key="btn_del_rol_rbac"):
                            ok_del, msg_del = eliminar_rol_rbac(db, rol_edit_sel)
                            if ok_del:
                                registrar_evento_auditoria(
                                    db=db,
                                    usuario=user_actual.get("username", "admin"),
                                    nombre=user_actual.get("nombre", "Administrador"),
                                    rol=user_actual.get("rol", "Administrador"),
                                    evento=f"Eliminación Rol RBAC: {rol_edit_sel}"
                                )
                                st.success(msg_del)
                                st.rerun()
                            else:
                                st.error(msg_del)
                    else:
                        st.caption("Rol base del sistema (protegido contra eliminación).")
