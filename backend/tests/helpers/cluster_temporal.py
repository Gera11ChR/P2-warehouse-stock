"""Clúster PostgreSQL temporal aislado para pruebas que necesitan bases
propias (cadena de control, escritor de auditoría, T6+).

Crea un clúster con `initdb` en un directorio temporal (auth trust, solo
socket local privado), lo inicia con `pg_ctl` y lo detiene y elimina al
salir del contexto. Nunca toca el clúster real del proyecto (`p2`,
`p2_test`).
"""

import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

PG_BIN_DIR = Path("/usr/lib/postgresql/18/bin")


def pg_tool(nombre: str) -> str | None:
    candidato = PG_BIN_DIR / nombre
    if candidato.exists():
        return str(candidato)
    return shutil.which(nombre)


@contextmanager
def cluster_temporal() -> Iterator[dict[str, str]]:
    initdb = pg_tool("initdb")
    pg_ctl = pg_tool("pg_ctl")
    if initdb is None or pg_ctl is None:
        raise RuntimeError(
            "binarios de PostgreSQL (initdb/pg_ctl) no disponibles"
        )

    base = Path(tempfile.mkdtemp(prefix="p2_tmp_pg_", dir="/tmp/opencode"))
    data = base / "data"
    sock = base / "sock"
    data.mkdir()
    sock.mkdir(mode=0o700)

    r = subprocess.run(
        [
            initdb,
            "-D",
            str(data),
            "-U",
            "p2admin",
            "--auth=trust",
            "--encoding=UTF8",
            "--locale=C",
        ],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        shutil.rmtree(base, ignore_errors=True)
        raise RuntimeError(f"initdb falló: {r.stderr[-500:]}")

    r = subprocess.run(
        [
            pg_ctl,
            "-D",
            str(data),
            "-l",
            str(base / "postgres.log"),
            "-o",
            f"-k {sock} -c listen_addresses='' -c unix_socket_permissions=0700",
            "-w",
            "start",
        ],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        shutil.rmtree(base, ignore_errors=True)
        raise RuntimeError(f"pg_ctl start falló: {r.stderr[-500:]}")

    try:
        yield {
            "admin_url": f"postgresql://p2admin@/postgres?host={sock}",
            "sock": str(sock),
        }
    finally:
        subprocess.run(
            [pg_ctl, "-D", str(data), "-m", "fast", "-w", "stop"],
            capture_output=True,
        )
        shutil.rmtree(base, ignore_errors=True)
