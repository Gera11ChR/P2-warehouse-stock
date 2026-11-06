#!/usr/bin/env bash
# Backup manual por base (REQ-MIGR-008, plan S01 §3.8 / T13).
#
# Genera un dump PostgreSQL personalizado (-Fc) separado para la base de
# control y para cada base operativa registrada en `organizations`. No
# imprime ni escribe URLs, contraseñas, secretos TOTP ni credenciales en
# los archivos; los dumps operativos no contienen credenciales en claro.
#
# Requisitos: psql y pg_dump (preferiblemente con PG_BIN apuntando al
# directorio de binarios de PostgreSQL). Variables:
#   P2_ADMIN_DATABASE_URL   URL privilegiada a una base de mantenimiento
#                           (su nombre de base se reemplaza por cada tenant)
#   P2_CONTROL_DATABASE_URL URL de la base de control (admite +psycopg)
#   P2_BACKUP_DIR           directorio de salida (opcional)
#
# Uso:
#   P2_ADMIN_DATABASE_URL=... P2_CONTROL_DATABASE_URL=... \
#     backend/scripts/backup.sh [--output DIR]
#
# El operador debe ejecutarlo en una ventana sin escrituras para que un
# restore drill inmediato pueda comparar exactamente el punto del dump.

set -euo pipefail
IFS=$'\n\t'
umask 077

usage() {
    cat <<'EOF'
Uso: backup.sh [--output DIR]

Variables obligatorias:
  P2_ADMIN_DATABASE_URL    URL privilegiada a una base de mantenimiento
  P2_CONTROL_DATABASE_URL  URL de la base de control

Variables opcionales:
  P2_BACKUP_DIR            directorio de salida
  PG_BIN                   directorio de binarios de PostgreSQL
EOF
}

OUTPUT_DIR="${P2_BACKUP_DIR:-}"
while [[ $# -gt 0 ]]; do
    case "$1" in
        --output)
            [[ $# -ge 2 ]] || { echo "ERROR: falta el valor de --output" >&2; exit 2; }
            OUTPUT_DIR="$2"
            shift 2
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "ERROR: argumento no reconocido: $1" >&2
            exit 2
            ;;
    esac
done

if [[ -n "${PG_BIN:-}" ]]; then
    PATH="${PG_BIN}:${PATH}"
fi
command -v psql >/dev/null 2>&1 || { echo "ERROR: psql no disponible" >&2; exit 2; }
command -v pg_dump >/dev/null 2>&1 || { echo "ERROR: pg_dump no disponible" >&2; exit 2; }

ADMIN_URL="${P2_ADMIN_DATABASE_URL:-}"
CONTROL_URL="${P2_CONTROL_DATABASE_URL:-}"
if [[ -z "$ADMIN_URL" ]]; then
    echo "ERROR: P2_ADMIN_DATABASE_URL no está definida" >&2
    exit 2
fi
if [[ -z "$CONTROL_URL" ]]; then
    echo "ERROR: P2_CONTROL_DATABASE_URL no está definida" >&2
    exit 2
fi

ADMIN_URL="${ADMIN_URL/postgresql+psycopg/postgresql}"
CONTROL_URL="${CONTROL_URL/postgresql+psycopg/postgresql}"

ADMIN_BASE="${ADMIN_URL%%\?*}"
ADMIN_QUERY=""
if [[ "$ADMIN_URL" == *\?* ]]; then
    ADMIN_QUERY="?${ADMIN_URL#*\?}"
fi
ADMIN_REST="${ADMIN_BASE#*://}"
if [[ "$ADMIN_BASE" == "$ADMIN_REST" || "$ADMIN_REST" != */* ]]; then
    echo "ERROR: P2_ADMIN_DATABASE_URL debe incluir una base de datos" >&2
    exit 2
fi
ADMIN_PREFIX="${ADMIN_BASE%/*}"

STAMP="$(date -u +%Y%m%dT%H%M%S%NZ)"
OUTPUT_DIR="${OUTPUT_DIR:-./backups/$STAMP}"
if [[ -e "$OUTPUT_DIR" ]] && [[ -n "$(ls -A "$OUTPUT_DIR" 2>/dev/null || true)" ]]; then
    echo "ERROR: el directorio de salida no está vacío: $OUTPUT_DIR" >&2
    exit 2
fi
mkdir -p "$OUTPUT_DIR"

dump_database() {
    local url="$1"
    local name="$2"
    if [[ ! "$name" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
        echo "ERROR: nombre de base no válido: $name" >&2
        return 2
    fi
    echo "Dumping ${name}"
    pg_dump -Fc "$url" -f "${OUTPUT_DIR}/${name}.dump"
}

CONTROL_DB="$(psql "$CONTROL_URL" -Atc "SELECT current_database()")"
if [[ -z "$CONTROL_DB" ]]; then
    echo "ERROR: no se pudo identificar la base de control" >&2
    exit 2
fi
dump_database "$CONTROL_URL" "$CONTROL_DB"

TENANTS_RAW="$(psql "$CONTROL_URL" -Atc "SELECT db_name FROM organizations ORDER BY db_name")"
mapfile -t TENANTS <<< "$TENANTS_RAW"
for database in "${TENANTS[@]}"; do
    [[ -z "$database" ]] && continue
    if [[ ! "$database" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
        echo "ERROR: db_name no válido en el registro: $database" >&2
        exit 2
    fi
    tenant_url="${ADMIN_PREFIX}/${database}${ADMIN_QUERY}"
    dump_database "$tenant_url" "$database"
done

if command -v sha256sum >/dev/null 2>&1; then
    (
        cd "$OUTPUT_DIR"
        sha256sum ./*.dump > SHA256SUMS
    )
fi

echo "Backup complete: ${OUTPUT_DIR}"
