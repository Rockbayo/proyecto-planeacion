from unittest.mock import patch
from fastapi.testclient import TestClient
from api.main import app

_CLAIMS_ADMIN = {
    "sub": "qa_backup_admin",
    "nombre": "QA Backup Admin",
    "rol": "Super Admin",
    "jti": "qa-backup-jti",
}
_HEADERS = {"Authorization": "Bearer qa_backup_tok"}


def _auth_patches():
    return (
        patch("app.core.auth.decode_access_token", return_value=_CLAIMS_ADMIN),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    )


def test_backup_requires_auth():
    client = TestClient(app)
    assert client.get("/api/parametrizacion/backup/download").status_code == 401


def test_backup_download_returns_valid_sqlite():
    client = TestClient(app)
    p1, p2 = _auth_patches()
    with p1, p2:
        resp = client.get("/api/parametrizacion/backup/download", headers=_HEADERS)
        assert resp.status_code == 200
        assert resp.content.startswith(b"SQLite format 3\x00")
        assert "planeacion_backup_" in resp.headers.get("content-disposition", "")


_CLAIMS_OPERADOR = {
    "sub": "qa_backup_op",
    "nombre": "QA Backup Operador",
    "rol": "Operador",
    "jti": "qa-backup-op-jti",
}


def test_backup_operador_forbidden():
    client = TestClient(app)
    with (
        patch("app.core.auth.decode_access_token", return_value=_CLAIMS_OPERADOR),
        patch("app.core.auth.verify_active_session_jti", return_value=True),
    ):
        assert client.get("/api/parametrizacion/backup/download", headers=_HEADERS).status_code == 403
        resp_rest = client.post(
            "/api/parametrizacion/backup/restore",
            headers=_HEADERS,
            files={"file": ("x.db", b"SQLite format 3\x00dummy", "application/octet-stream")},
        )
        assert resp_rest.status_code == 403


def test_backup_restore_rejects_invalid_file():
    client = TestClient(app)
    p1, p2 = _auth_patches()
    with p1, p2:
        resp = client.post(
            "/api/parametrizacion/backup/restore",
            headers=_HEADERS,
            files={"file": ("invalido.db", b"not-a-sqlite-file", "application/octet-stream")},
        )
        assert resp.status_code == 400
        assert "SQLite" in resp.json().get("detail", "")


def test_backup_restore_valid_registers_audit():
    import sqlite3
    import tempfile
    from pathlib import Path
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker
    from app.core.database import get_db

    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        tmp_db = td_path / "planeacion_restore_test.db"
        conn = sqlite3.connect(str(tmp_db))
        try:
            conn.executescript(
                """
                CREATE TABLE usuarios (id INTEGER PRIMARY KEY, username TEXT);
                CREATE TABLE sedes_config (id INTEGER PRIMARY KEY, finca TEXT);
                CREATE TABLE variedades (id INTEGER PRIMARY KEY, nombre TEXT);
                CREATE TABLE auditoria_eventos_sop (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    usuario TEXT,
                    nombre TEXT,
                    rol TEXT,
                    evento TEXT,
                    estado_cuenta TEXT,
                    fecha_hora TEXT,
                    terminal TEXT,
                    estado_token TEXT,
                    cifrado TEXT
                );
                """
            )
            conn.commit()
        finally:
            conn.close()

        payload_bytes = tmp_db.read_bytes()
        tmp_engine = create_engine(f"sqlite:///{tmp_db}", connect_args={"check_same_thread": False})
        TmpSession = sessionmaker(bind=tmp_engine, autocommit=False, autoflush=False)

        def _override_get_db():
            s = TmpSession()
            try:
                yield s
            finally:
                s.close()

        app.dependency_overrides[get_db] = _override_get_db
        client = TestClient(app)
        p1, p2 = _auth_patches()
        try:
            with (
                p1,
                p2,
                patch("app.core.paths.get_db_path", return_value=tmp_db),
                patch("app.core.database.engine", tmp_engine),
                patch("app.core.database.SessionLocal", TmpSession),
            ):
                resp = client.post(
                    "/api/parametrizacion/backup/restore",
                    headers=_HEADERS,
                    files={"file": ("valido_qa.db", payload_bytes, "application/octet-stream")},
                )
            assert resp.status_code == 200, resp.text
            assert resp.json().get("ok") is True
            with TmpSession() as s:
                rows = s.execute(
                    text("SELECT evento FROM auditoria_eventos_sop WHERE evento LIKE '%valido_qa.db%'")
                ).fetchall()
            assert len(rows) == 1
        finally:
            app.dependency_overrides.clear()
            tmp_engine.dispose()
