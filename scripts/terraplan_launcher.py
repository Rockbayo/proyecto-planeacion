"""
Lanzador silencioso de TerraPlan S&OP para entornos Windows portables / instalados.
- Evita doble arranque si el puerto ya está activo (abre el navegador directamente).
- Redirige datos a %LOCALAPPDATA%/TerraPlanSOP/data si SOP_DATA_DIR no está definido.
- Levanta Uvicorn sin ventana de consola y abre http://localhost:<SOP_PORT>.
"""

import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent


def _default_app_base() -> Path:
    local_app = os.environ.get("LOCALAPPDATA")
    base = Path(local_app) if local_app else Path.home()
    return base / "TerraPlanSOP"


def _port_is_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _wait_for_health(port: int, timeout_sec: float = 25.0) -> bool:
    url = f"http://127.0.0.1:{port}/api/health"
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.4)
    return False


def _stop_existing(pid_file: Path) -> None:
    if not pid_file.exists():
        return
    try:
        pid = int(pid_file.read_text(encoding="utf-8").strip())
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            os.kill(pid, 15)
    except Exception:
        pass
    try:
        pid_file.unlink(missing_ok=True)
    except Exception:
        pass


def main() -> int:
    app_base = _default_app_base()
    pid_file = app_base / "terraplan.pid"
    if "--stop" in sys.argv:
        _stop_existing(pid_file)
        return 0

    port = int(os.environ.get("SOP_PORT", "8000"))
    target_url = f"http://localhost:{port}"

    if _port_is_open(port):
        webbrowser.open(target_url)
        return 0

    data_dir = Path(os.environ.get("SOP_DATA_DIR") or (app_base / "data"))
    log_dir = app_base / "logs"
    data_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["SOP_DATA_DIR"] = str(data_dir)
    env["PYTHONPATH"] = str(ROOT_DIR)

    py_exe = sys.executable
    if os.name == "nt" and py_exe.lower().endswith("pythonw.exe"):
        py_console = str(Path(py_exe).with_name("python.exe"))
        if Path(py_console).exists():
            py_exe = py_console

    log_path = log_dir / "server.log"
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

    with open(log_path, "a", encoding="utf-8") as log_fh:
        proc = subprocess.Popen(
            [py_exe, "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", str(port)],
            cwd=str(ROOT_DIR),
            env=env,
            stdout=log_fh,
            stderr=log_fh,
            creationflags=creation_flags,
        )

    app_base.mkdir(parents=True, exist_ok=True)
    pid_file.write_text(str(proc.pid), encoding="utf-8")

    if _wait_for_health(port):
        webbrowser.open(target_url)

    return proc.wait()


if __name__ == "__main__":
    raise SystemExit(main())
