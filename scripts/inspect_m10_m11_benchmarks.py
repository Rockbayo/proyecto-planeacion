"""
Benchmarks y diagnóstico de backend para Módulos 10 y 11:
- M10: Parametrización y Gobernanza S&OP
- M11: Gestión de Usuarios y Seguridad RBAC
"""
import time
from app.core.database import SessionLocal
from app.core.config_provider import get_config, invalidate_config_cache
from app.models.config_models import TenantBrandConfig, SedeConfig, EspecieCultivoConfig, OperacionGobernanzaConfig
from app.models.models import Usuario, RolUsuario
from app.core.auth import hash_password, verify_password, get_allowed_modules, has_permission

def main():
    print("=== BENCHMARKS Y DIAGNÓSTICO M10 Y M11 ===")
    db = SessionLocal()
    try:
        # 1. Config Provider (M10)
        invalidate_config_cache()
        t0 = time.perf_counter()
        cfg_cold = get_config(db)
        t_cfg_cold = (time.perf_counter() - t0) * 1000.0
        print(f"1. get_config (Cold): {t_cfg_cold:.2f} ms")

        t0 = time.perf_counter()
        cfg_warm = get_config(db)
        t_cfg_warm = (time.perf_counter() - t0) * 1000.0
        print(f"2. get_config (Warm Singleton): {t_cfg_warm:.4f} ms")

        # 2. Consultas Relacionales M10
        t0 = time.perf_counter()
        esp_all = db.query(EspecieCultivoConfig).all()
        t_esp = (time.perf_counter() - t0) * 1000.0
        print(f"3. EspecieCultivoConfig.all ({len(esp_all)} rows): {t_esp:.2f} ms")

        t0 = time.perf_counter()
        sede = db.query(SedeConfig).filter_by(codigo="CH").first()
        t_sede = (time.perf_counter() - t0) * 1000.0
        print(f"4. SedeConfig.filter_by(CH): {t_sede:.2f} ms")

        t0 = time.perf_counter()
        gob = db.query(OperacionGobernanzaConfig).first()
        t_gob = (time.perf_counter() - t0) * 1000.0
        print(f"5. OperacionGobernanzaConfig.first: {t_gob:.2f} ms")

        # 3. Directorio de Usuarios (M11)
        t0 = time.perf_counter()
        users = db.query(Usuario).order_by(Usuario.id.asc()).all()
        t_users = (time.perf_counter() - t0) * 1000.0
        print(f"6. Usuario.all ({len(users)} cuentas): {t_users:.2f} ms")
        for u in users:
            print(f"   - User ID {u.id}: '{u.username}' | Rol: {u.rol} | Activo: {u.activo}")

        # 4. Criptografía Bcrypt (M11)
        t0 = time.perf_counter()
        h = hash_password("test_pwd_2026*")
        t_hash = (time.perf_counter() - t0) * 1000.0
        print(f"7. Bcrypt hash_password (12 rounds salt): {t_hash:.2f} ms")

        t0 = time.perf_counter()
        v_ok = verify_password("test_pwd_2026*", h)
        t_ver = (time.perf_counter() - t0) * 1000.0
        print(f"8. Bcrypt verify_password (match={v_ok}): {t_ver:.2f} ms")

        # 5. RBAC Permisos (M11)
        t0 = time.perf_counter()
        for r in ["administrador", "planeador", "operador"]:
            mods = get_allowed_modules(r)
            perm_m10 = has_permission("Parametrización y Gobernanza", r)
            perm_m11 = has_permission("Gestión de Usuarios", r)
            print(f"   RBAC '{r}': {len(mods)} módulos permitidos | Acceso M10: {perm_m10} | Acceso M11: {perm_m11}")
        t_rbac = (time.perf_counter() - t0) * 1000.0
        print(f"9. RBAC checks evaluation: {t_rbac:.4f} ms")

    finally:
        db.close()

if __name__ == "__main__":
    main()
