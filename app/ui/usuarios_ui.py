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
            "label": "TOTAL DE CUENTAS",
            "value": f"{tot_users}",
            "unit": "usuarios",
            "badge": "Sistema",
            "status": "info",
            "caption": "Cuentas registradas"
        },
        {
            "label": "CUENTAS ACTIVAS",
            "value": f"{activos_users}",
            "unit": f"de {tot_users}",
            "badge": f"{inactivos_users} bloq.",
            "status": "success" if inactivos_users == 0 else "neutral",
            "caption": "Acceso operativo vigente"
        },
        {
            "label": "ADMINISTRADORES",
            "value": f"{admins}",
            "unit": "cuentas",
            "badge": "Seguridad",
            "status": "neutral",
            "caption": "Control total del sistema"
        },
        {
            "label": "PLANEADORES / OPERADORES",
            "value": f"{planeadores} / {operadores}",
            "unit": "perfiles",
            "badge": "S&OP",
            "status": "neutral",
            "caption": "Roles operativos activos"
        }
    ]
    render_fiori_kpi_cards(kpis)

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
            render_fiori_table_html(df_usuarios, max_height="380px")

    # -------------------------------------------------------------------------
    # TAB 2: REGISTRAR NUEVO USUARIO
    # -------------------------------------------------------------------------
    with tab_crear:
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
                            st.success(f"Usuario '{new_user}' ({new_rol}) creado exitosamente.")
                            st.rerun()
                        except Exception as e_add:
                            db.rollback()
                            st.error(f"Error al registrar usuario: {e_add}")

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
                            st.success(f"Contraseña reseteada con éxito para '{u_sel.username}'.")
                        except Exception as e_res:
                            db.rollback()
                            st.error(f"Error al resetear contraseña: {e_res}")
