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
