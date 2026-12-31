"""SEC-AUTH-01 — Pruebas de blindaje de autenticación y aislamiento por sede.

Cubre los criterios de aceptación del ticket:
  1. Login con sede inexistente (clave buena o mala) NO crea carpeta ni .db de esa sede.
  2. login/login-pin/movil-pin usan SIEMPRE credenciales de CH aunque llegue X-Sede-Id/?sede_id.
  3. Admin (no super) en endpoints de backup CH/ALL -> 403; Super Admin -> pasa RBAC.
  4. CH + ?sede_id=<otra> (mismatch con X-Sede-Id) -> 400.
  5. Token de usuario inexistente/inactivo en CH -> 401.
  6. Usuario CH con PIN entra por login-pin y movil-pin.
  7. No quedan credenciales sembradas por defecto (admin2026*/plan2026*/campo2026*) en api/ ni app/.

Todas las pruebas trabajan sobre un SOP_DATA_DIR temporal: NUNCA tocan data/ real.
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from api.main import app
from app.core import database as db_mod
from app.core.auth import hash_password
from app.core.config_provider import invalidate_config_cache
from app.core.paths import get_sede_db_path
from app.models.config_models import SedeConfig
from app.models.models import Usuario


def _upsert_usuario(db, username, rol, pwd, sede="CH"):
    """Crea o actualiza (idempotente) un usuario de prueba en la BD indicada."""
    u = db.query(Usuario).filter(Usuario.username == username).first()
    if u is None:
        u = Usuario(username=username, nombre_completo=username, sede_codigo=sede)
        db.add(u)
    u.password_hash = hash_password(pwd)
    u.rol = rol
    u.sede_codigo = sede
    u.activo = True
    return u


@pytest.fixture()
def ch_tmp(tmp_path: Path, monkeypatch):
    """SOP_DATA_DIR temporal: CH se materializa copiando la semilla del bundle (data/planeacion.db),
    por lo que NUNCA se toca el data/ real. Se siembran (idempotente) un Super Admin, un Admin y un
    Piloto, y se reapunta el registro de engines al tmp, restaurándolo al terminar."""
    monkeypatch.setenv("SOP_DATA_DIR", str(tmp_path))
    invalidate_config_cache()
    # Forzar que CH (y cualquier sede) se recree contra el SOP_DATA_DIR temporal.
    with db_mod._SEDE_LOCK:
        db_mod._SEDE_ENGINES.clear()
    try:
        with db_mod.unit_of_work("CH") as db:
            _upsert_usuario(db, "super", "Super Administrador", "Secret#2026-ok", sede="ALL")
            _upsert_usuario(db, "adm", "Administrador", "Secret#2026-ok", sede="CH")
            _upsert_usuario(db, "pilo", "Capturador Piloto (APK)", "4321", sede="CH")
        yield tmp_path
    finally:
        with db_mod._SEDE_LOCK:
            db_mod._SEDE_ENGINES.clear()
        invalidate_config_cache()


def _claims(sub, rol, **extra):
    base = {"sub": sub, "nombre": sub, "rol": rol, "jti": f"{sub}-jti"}
    base.update(extra)
    return base


# ---------------------------------------------------------------------------
# 1 + 2. Login siempre contra CH; sede inexistente no materializa carpeta/.db
# ---------------------------------------------------------------------------
def test_login_sede_inexistente_no_crea_db_ni_carpeta(ch_tmp):
    client = TestClient(app)
    sede_falsa = "QZZT1"
    # Ruta construida a mano: get_sede_db_path() hace mkdir al resolver, así que no sirve para
    # comprobar que el login no crea nada. Lo que se verifica es que el LOGIN no materializa la sede.
    p_falsa = ch_tmp / "fincas" / sede_falsa / "planeacion.db"
    assert not p_falsa.exists()

    # Clave CORRECTA de CH pero con X-Sede-Id de una sede que no existe -> login valida en CH igual,
    # y NO debe crearse la BD/carpeta de la sede falsa (get_db_ch ignora X-Sede-Id).
    r_ok = client.post(
        "/api/auth/login",
        json={"username": "adm", "password": "Secret#2026-ok"},
        headers={"X-Sede-Id": sede_falsa},
    )
    assert r_ok.status_code == 200, r_ok.text

    # Clave INCORRECTA con sede falsa -> 401, tampoco crea nada.
    r_bad = client.post(
        "/api/auth/login",
        json={"username": "adm", "password": "clave-mala"},
        headers={"X-Sede-Id": sede_falsa},
    )
    assert r_bad.status_code == 401

    # Usuario inexistente con sede falsa -> 401, tampoco crea nada.
    r_bad2 = client.post(
        "/api/auth/login",
        json={"username": "no-existe", "password": "x"},
        headers={"X-Sede-Id": sede_falsa},
    )
    assert r_bad2.status_code == 401

    assert not p_falsa.exists(), "El login NO debe materializar la BD de una sede inexistente"
    assert not p_falsa.parent.exists(), "El login NO debe crear la carpeta de una sede inexistente"


def test_login_con_sede_valida_usa_credenciales_de_ch(ch_tmp):
    """Aun registrando QAROSA, el login con X-Sede-Id=QAROSA usa credenciales de CH y QAROSA no gana usuarios."""
    client = TestClient(app)
    sede = "QAT1"
    with db_mod.unit_of_work("CH") as db:
        if db.query(SedeConfig).filter(SedeConfig.codigo == sede).first() is None:
            db.add(SedeConfig(codigo=sede, nombre="QA Test 1", activa=True))

    r = client.post(
        "/api/auth/login",
        json={"username": "adm", "password": "Secret#2026-ok"},
        headers={"X-Sede-Id": sede},
    )
    assert r.status_code == 200, r.text  # autenticó con el 'adm' de CH

    # La sede no debe ganar usuarios (el login no escribió en su BD).
    with db_mod.unit_of_work(sede) as db_q:
        assert db_q.query(Usuario).count() == 0


# ---------------------------------------------------------------------------
# 5. Token de usuario inexistente / inactivo en CH -> 401
# ---------------------------------------------------------------------------
def test_token_usuario_inexistente_en_ch_da_401(ch_tmp):
    client = TestClient(app)
    with (
        patch("app.core.auth.decode_access_token", return_value=_claims("fantasma", "Administrador")),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        r = client.get("/api/usuarios", headers={"Authorization": "Bearer t"})
    assert r.status_code == 401


def test_token_usuario_inactivo_en_ch_da_401(ch_tmp):
    client = TestClient(app)
    with db_mod.unit_of_work("CH") as db:
        db.add(Usuario(
            username="suspendido", nombre_completo="Suspendido",
            password_hash=hash_password("Secret#2026-ok"), rol="Administrador",
            sede_codigo="CH", activo=False,
        ))
    with (
        patch("app.core.auth.decode_access_token", return_value=_claims("suspendido", "Administrador")),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        r = client.get("/api/usuarios", headers={"Authorization": "Bearer t"})
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# 4. Mismatch X-Sede-Id vs ?sede_id -> 400
# ---------------------------------------------------------------------------
def test_mismatch_header_y_query_da_400(ch_tmp):
    client = TestClient(app)
    with (
        patch("app.core.auth.decode_access_token", return_value=_claims("super", "Super Administrador")),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        r = client.get(
            "/api/usuarios?sede_id=QAROSA",
            headers={"Authorization": "Bearer t", "X-Sede-Id": "CH"},
        )
    assert r.status_code == 400


# ---------------------------------------------------------------------------
# 3. Backup CH/ALL: Admin (no super) 403; Super Admin pasa RBAC.
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("ruta", [
    "/api/parametrizacion/backup",
    "/api/parametrizacion/backup/download",
])
def test_backup_ch_admin_no_super_403(ch_tmp, ruta):
    client = TestClient(app)
    with (
        patch("app.core.auth.decode_access_token", return_value=_claims("adm", "Administrador")),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        r = client.get(ruta, headers={"Authorization": "Bearer t", "X-Sede-Id": "CH"})
    assert r.status_code == 403, r.text


def test_backup_restore_ch_admin_no_super_403(ch_tmp):
    client = TestClient(app)
    with (
        patch("app.core.auth.decode_access_token", return_value=_claims("adm", "Administrador")),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        r = client.post(
            "/api/parametrizacion/backup/restore",
            headers={"Authorization": "Bearer t", "X-Sede-Id": "CH"},
            files={"file": ("x.db", b"SQLite format 3\x00rest", "application/octet-stream")},
        )
    assert r.status_code == 403, r.text


def test_backup_download_super_admin_pasa_rbac(ch_tmp):
    """Super Admin NO recibe 403 en backup de CH (pasa RBAC; 200 con la BD temporal)."""
    client = TestClient(app)
    with (
        patch("app.core.auth.decode_access_token", return_value=_claims("super", "Super Administrador")),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        r = client.get(
            "/api/parametrizacion/backup/download",
            headers={"Authorization": "Bearer t", "X-Sede-Id": "CH"},
        )
    assert r.status_code == 200, r.text
    assert r.content.startswith(b"SQLite format 3\x00")


def test_restore_super_admin_en_otra_sede_no_altera_ch(ch_tmp):
    """Super Admin restaurando una sede != CH NO debe alterar la BD de CH (hash antes == después)."""
    import hashlib
    import sqlite3
    import tempfile

    client = TestClient(app)
    sede = "QAT2"
    with db_mod.unit_of_work("CH") as db:
        if db.query(SedeConfig).filter(SedeConfig.codigo == sede).first() is None:
            db.add(SedeConfig(codigo=sede, nombre="QA Test 2", activa=True))
    # Materializar la BD de la sede destino (para que exista antes del restore).
    with db_mod.unit_of_work(sede):
        pass

    ch_path = ch_tmp / "planeacion.db"
    hash_antes = hashlib.sha256(ch_path.read_bytes()).hexdigest()

    # Construir un .db SQLite válido con las tablas esenciales que exige el validador del restore.
    fd, tmp_name = tempfile.mkstemp(suffix=".db")
    import os as _os
    _os.close(fd)
    conn = sqlite3.connect(tmp_name)
    conn.execute("CREATE TABLE usuarios (id INTEGER PRIMARY KEY, username TEXT)")
    conn.execute("CREATE TABLE sedes_config (codigo TEXT PRIMARY KEY)")
    conn.execute("CREATE TABLE variedades (id INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()
    payload = Path(tmp_name).read_bytes()
    Path(tmp_name).unlink(missing_ok=True)

    with (
        patch("app.core.auth.decode_access_token", return_value=_claims("super", "Super Administrador")),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        r = client.post(
            "/api/parametrizacion/backup/restore",
            headers={"Authorization": "Bearer t", "X-Sede-Id": sede},
            files={"file": ("qat2.db", payload, "application/octet-stream")},
        )
    assert r.status_code == 200, r.text

    hash_despues = hashlib.sha256(ch_path.read_bytes()).hexdigest()
    assert hash_antes == hash_despues, "El restore de otra sede NO debe modificar la BD de CH"


# ---------------------------------------------------------------------------
# 6. Usuario CH con PIN entra por login-pin y movil-pin
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("ruta", ["/api/auth/login-pin", "/api/campo/movil-pin"])
def test_login_pin_y_movil_pin_usuario_ch(ch_tmp, ruta):
    client = TestClient(app)
    r = client.post(ruta, json={"username": "pilo", "pin": "4321"})
    assert r.status_code == 200, r.text
    assert r.json().get("access_token")


# ---------------------------------------------------------------------------
# 7. No quedan credenciales sembradas por defecto en el código
# ---------------------------------------------------------------------------
def test_no_quedan_credenciales_por_defecto_en_codigo():
    import re
    raiz = Path(__file__).resolve().parents[1]
    patron = re.compile(r"(admin2026|plan2026|campo2026)")
    ofensores = []
    for base in ("api", "app"):
        for py in (raiz / base).rglob("*.py"):
            try:
                txt = py.read_text(encoding="utf-8")
            except Exception:
                continue
            if patron.search(txt):
                ofensores.append(str(py.relative_to(raiz)))
    assert not ofensores, f"Credenciales por defecto encontradas en: {ofensores}"
