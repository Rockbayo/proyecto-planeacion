"""Pruebas aisladas de RBAC para App Móvil / Captura en Campo (APK) y separación Oficina vs Móvil."""
from contextlib import contextmanager
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api.main import app
from app.core.auth import ALL_SOP_MODULES, ROLE_PERMISSIONS, asegurar_roles_base, hash_password
from app.core.database import Base, get_db
from app.models.config_models import SedeConfig, TenantBrandConfig
from app.models.models import Usuario


@pytest.fixture()
def isolated_rbac_movil(tmp_path):
    db_file = tmp_path / "rbac_movil.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    SessionTest = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    with SessionTest() as db:
        db.add(TenantBrandConfig(nombre_comercial="Finca Móvil"))
        db.add(SedeConfig(codigo="CH", nombre="Finca Principal", activa=True))
        # Usuarios del claim registrados en CH (SEC-AUTH-01: el middleware exige que el usuario
        # exista y esté activo en CH para roles no-super; se crean aquí en la BD temporal).
        for _u, _rol in (
            ("admin", "Administrador"),
            ("plan1", "Planeador"),
            ("op_movil", "Operador Móvil (APK)"),
            ("op_piloto", "Capturador Piloto (APK)"),
        ):
            db.add(Usuario(
                username=_u,
                nombre_completo=_u,
                password_hash=hash_password("Seed#2026-ok"),
                rol=_rol,
                sede_codigo="CH",
                activo=True,
            ))
        db.commit()
        asegurar_roles_base(db)

    def _override_get_db():
        db = SessionTest()
        try:
            yield db
        finally:
            db.close()

    @contextmanager
    def _override_uow(_sede_id="CH"):
        db = SessionTest()
        try:
            yield db
            db.commit()
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with patch("app.core.database.unit_of_work", _override_uow):
        yield TestClient(app)

    app.dependency_overrides.clear()
    eng.dispose()


def test_modulo_apk_en_catalogo_y_rol_predefinido(isolated_rbac_movil):
    assert "App Móvil / Captura en Campo (APK)" in ALL_SOP_MODULES
    assert "App Móvil: Camas Piloto" in ALL_SOP_MODULES
    assert "App Móvil / Captura en Campo (APK)" in ROLE_PERMISSIONS.get("Operador Móvil (APK)", [])
    assert ROLE_PERMISSIONS.get("Capturador Piloto (APK)") == [
        "App Móvil / Captura en Campo (APK)",
        "App Móvil: Camas Piloto",
    ]

    admin_claims = {"sub": "admin", "rol": "Administrador", "sede_codigo": "ALL", "jti": "adm-jti"}
    with (
        patch("app.core.auth.decode_access_token", return_value=admin_claims),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        r = isolated_rbac_movil.get("/api/usuarios", headers={"Authorization": "Bearer t"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert "App Móvil / Captura en Campo (APK)" in body["modulos_disponibles"]
        rol_names = {x["nombre"] for x in body["roles"]}
        assert "Operador Móvil (APK)" in rol_names


def test_captura_movil_exige_permiso_apk(isolated_rbac_movil):
    # Planeador sin permiso APK -> 403 Forbidden
    planner_claims = {"sub": "plan1", "rol": "Planeador", "sede_codigo": "CH", "jti": "pl-jti"}
    with (
        patch("app.core.auth.decode_access_token", return_value=planner_claims),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        r_forb = isolated_rbac_movil.get("/api/campo/captura-movil", headers={"Authorization": "Bearer t"})
        assert r_forb.status_code == 403
        r_post_forb = isolated_rbac_movil.post(
            "/api/campo/captura-movil",
            json={"bloque": "01", "variedad": "VAR_X", "tallos_cosechados": 100},
            headers={"Authorization": "Bearer t"},
        )
        assert r_post_forb.status_code == 403

    # Operador Móvil (APK) -> 200 OK
    movil_claims = {"sub": "op_movil", "rol": "Operador Móvil (APK)", "sede_codigo": "CH", "jti": "mv-jti"}
    with (
        patch("app.core.auth.decode_access_token", return_value=movil_claims),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        r_ok = isolated_rbac_movil.get("/api/campo/captura-movil", headers={"Authorization": "Bearer t"})
        assert r_ok.status_code == 200, r_ok.text
        r_post_ok = isolated_rbac_movil.post(
            "/api/campo/captura-movil",
            json={"bloque": "01", "variedad": "VAR_X", "tallos_cosechados": 120},
            headers={"Authorization": "Bearer t"},
        )
        assert r_post_ok.status_code == 200, r_post_ok.text


def test_permisos_granulares_movil_camas_piloto(isolated_rbac_movil):
    piloto_claims = {"sub": "op_piloto", "rol": "Capturador Piloto (APK)", "sede_codigo": "CH", "jti": "pl-only"}
    with (
        patch("app.core.auth.decode_access_token", return_value=piloto_claims),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        # Permitido: captura de camas piloto
        r_pil = isolated_rbac_movil.post(
            "/api/campo/captura-movil",
            json={"bloque": "01", "variedad": "VAR_X", "tallos_cosechados": 80},
            headers={"Authorization": "Bearer t"},
        )
        assert r_pil.status_code == 200, r_pil.text

        # Bloqueados: otros módulos móviles
        assert isolated_rbac_movil.post(
            "/api/campo/poscosecha",
            json={"bloque": "01", "variedad": "VAR_X", "tallos_recepcion": 50},
            headers={"Authorization": "Bearer t"},
        ).status_code == 403
        assert isolated_rbac_movil.post(
            "/api/campo/mipe/monitoreo",
            json={"bloque": "01"},
            headers={"Authorization": "Bearer t"},
        ).status_code == 403
        assert isolated_rbac_movil.get(
            "/api/campo/mipe",
            headers={"Authorization": "Bearer t"},
        ).status_code == 403


def test_sesiones_simultaneas_pc_y_apk(tmp_path):
    from app.core.auth import (
        asegurar_roles_base,
        inicializar_usuarios_base,
        set_active_session_jti,
        verify_active_session_jti,
    )

    db_file = tmp_path / "multi_sess.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    SessionTest = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    with SessionTest() as db:
        asegurar_roles_base(db)
        inicializar_usuarios_base(db)
        set_active_session_jti(db, "admin", "jti-pc-1", canal="web")
        set_active_session_jti(db, "admin", "jti-apk-1", canal="apk")
        assert verify_active_session_jti("admin", "jti-pc-1") is True
        assert verify_active_session_jti("admin", "jti-apk-1") is True

        # Un segundo PC reemplaza al primer PC, pero mantiene intacta la APK
        set_active_session_jti(db, "admin", "jti-pc-2", canal="web")
        assert verify_active_session_jti("admin", "jti-pc-1") is False
        assert verify_active_session_jti("admin", "jti-pc-2") is True
        assert verify_active_session_jti("admin", "jti-apk-1") is True

        # Una segunda APK reemplaza a la primera APK, pero mantiene intacto el PC
        set_active_session_jti(db, "admin", "jti-apk-2", canal="apk")
        assert verify_active_session_jti("admin", "jti-apk-1") is False
        assert verify_active_session_jti("admin", "jti-apk-2") is True
        assert verify_active_session_jti("admin", "jti-pc-2") is True

        # Cerrar sesión solo en APK no cierra la del PC
        set_active_session_jti(db, "admin", None, remove_jti="jti-apk-2")
        assert verify_active_session_jti("admin", "jti-pc-2") is True
        assert verify_active_session_jti("admin", "jti-apk-2") is False
    eng.dispose()
