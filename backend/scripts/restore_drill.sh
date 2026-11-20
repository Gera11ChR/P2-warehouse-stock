#!/usr/bin/env bash
# Restore drill aislado por base (REQ-MIGR-008, plan S01 §3.8 / T13).
#
# Restaura un dump PostgreSQL personalizado (-Fc) en una base NUEVA de un
# entorno aislado, compara la huella (conteo + hash ordenado) de cada tabla
# con la base de origen y deja intactas las demás bases. Sirve para un
# tenant individual o para la base de control.
#
# Requisitos: psql, pg_dump y pg_restore. Variables:
#   P2_ADMIN_DATABASE_URL   URL privilegiada a una base de mantenimiento
#   P2_CONTROL_DATABASE_URL URL de la base de control (modo control)
#   PG_BIN                  directorio de binarios de PostgreSQL (opcional)
#
# Uso:
#   restore_drill.sh --mode tenant --database dms_<slug> [--dump FILE] \
#     [--drill-db NAME] [--keep] [--drop]
#   restore_drill.sh --mode control [--dump FILE] [--drill-db NAME]
#
# --keep conserva la base del drill (por defecto también se conserva para
# inspección). --drop elimina únicamente la base del drill tras el PASS.
# No se elimina ninguna base de origen ni de otro tenant.

set -euo pipefail
IFS=$'\n\t'
umask 077

MODE=""
DATABASE=""
DRILL_DB=""
DUMP_FILE=""
DROP_DRILL=0

usage() {
    cat <<'EOF'
Uso: restore_drill.sh --mode tenant|control [opciones]

  --mode tenant      restaura una base operativa
  --mode control     restaura la base de control
  --database NAME    base operativa (obligatoria en modo tenant)
  --dump FILE        dump -Fc existente; si se omite, se genera al vuelo
  --drill-db NAME    nombre de la base aislada del drill
  --keep             conserva la base del drill (comportamiento por defecto)
  --drop             elimina la base del drill solo tras un PASS
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --mode)
            [[ $# -ge 2 ]] || { echo "ERROR: falta --mode" >&2; exit 2; }
            MODE="$2"; shift 2 ;;
        --database)
            [[ $# -ge 2 ]] || { echo "ERROR: falta --database" >&2; exit 2; }
            DATABASE="$2"; shift 2 ;;
        --drill-db)
            [[ $# -ge 2 ]] || { echo "ERROR: falta --drill-db" >&2; exit 2; }
            DRILL_DB="$2"; shift 2 ;;
        --dump)
            [[ $# -ge 2 ]] || { echo "ERROR: falta --dump" >&2; exit 2; }
            DUMP_FILE="$2"; shift 2 ;;
        --keep)
            DROP_DRILL=0; shift ;;
        --drop)
            DROP_DRILL=1; shift ;;
        -h|--help)
            usage; exit 0 ;;
        *)
            echo "ERROR: argumento no reconocido: $1" >&2
            exit 2 ;;
    esac
done

if [[ "$MODE" != "tenant" && "$MODE" != "control" ]]; then
    echo "ERROR: --mode debe ser 'tenant' o 'control'" >&2
    exit 2
fi

if [[ -n "${PG_BIN:-}" ]]; then
    PATH="${PG_BIN}:${PATH}"
fi
command -v psql >/dev/null 2>&1 || { echo "ERROR: psql no disponible" >&2; exit 2; }
command -v pg_dump >/dev/null 2>&1 || { echo "ERROR: pg_dump no disponible" >&2; exit 2; }
command -v pg_restore >/dev/null 2>&1 || { echo "ERROR: pg_restore no disponible" >&2; exit 2; }

ADMIN_URL="${P2_ADMIN_DATABASE_URL:-}"
CONTROL_URL="${P2_CONTROL_DATABASE_URL:-}"
if [[ -z "$ADMIN_URL" ]]; then
    echo "ERROR: P2_ADMIN_DATABASE_URL no está definida" >&2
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
if [[ "$MODE" == "control" ]]; then
    if [[ -z "$CONTROL_URL" ]]; then
        echo "ERROR: P2_CONTROL_DATABASE_URL no está definida" >&2
        exit 2
    fi
    SOURCE_URL="$CONTROL_URL"
    DEFAULT_DRILL_DB="dms_ctl_drill_${STAMP}"
else
    if [[ ! "$DATABASE" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
        echo "ERROR: --database no válido o ausente" >&2
        exit 2
    fi
    SOURCE_URL="${ADMIN_PREFIX}/${DATABASE}${ADMIN_QUERY}"
    DEFAULT_DRILL_DB="dms_drill_${STAMP}"
fi

DRILL_DB="${DRILL_DB:-$DEFAULT_DRILL_DB}"
if [[ ! "$DRILL_DB" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
    echo "ERROR: nombre de base de drill no válido" >&2
    exit 2
fi
if [[ "$DRILL_DB" == "$DATABASE" ]]; then
    echo "ERROR: la base del drill no puede ser la base de origen" >&2
    exit 2
fi
DRILL_URL="${ADMIN_PREFIX}/${DRILL_DB}${ADMIN_QUERY}"

TMP_DIR="$(mktemp -d)"
cleanup() {
    rm -rf "$TMP_DIR"
}
trap cleanup EXIT

if [[ -z "$DUMP_FILE" ]]; then
    DUMP_FILE="${TMP_DIR}/source.dump"
    echo "Dumping source for drill"
    pg_dump -Fc "$SOURCE_URL" -f "$DUMP_FILE"
fi
if [[ ! -f "$DUMP_FILE" ]]; then
    echo "ERROR: dump no encontrado: $DUMP_FILE" >&2
    exit 2
fi

echo "Creating isolated drill database ${DRILL_DB}"
psql "$ADMIN_URL" -v ON_ERROR_STOP=1 \
    -c "CREATE DATABASE \"${DRILL_DB}\" TEMPLATE template0"

echo "Restoring ${DUMP_FILE} into ${DRILL_DB}"
pg_restore --exit-on-error -d "$DRILL_URL" "$DUMP_FILE"

TABLES_RAW="$(psql "$SOURCE_URL" -Atc "
    SELECT table_name
      FROM information_schema.tables
     WHERE table_schema = 'public'
       AND table_type = 'BASE TABLE'
     ORDER BY table_name
")"
mapfile -t TABLES <<< "$TABLES_RAW"

FAILED=0
for table in "${TABLES[@]}"; do
    [[ -z "$table" ]] && continue
    if [[ ! "$table" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
        echo "ERROR: nombre de tabla no válido: $table" >&2
        FAILED=1
        break
    fi
    query="SELECT count(*)::text || ':' || md5(coalesce(string_agg(t::text, '|' ORDER BY t::text), '')) FROM \"${table}\" t"
    source_fp="$(psql "$SOURCE_URL" -Atc "$query")"
    drill_fp="$(psql "$DRILL_URL" -Atc "$query")"
    if [[ "$source_fp" != "$drill_fp" ]]; then
        echo "MISMATCH ${table}: source=${source_fp} drill=${drill_fp}" >&2
        FAILED=1
        break
    fi
done

if [[ "$FAILED" -ne 0 ]]; then
    echo "RESTORE DRILL FAILED: ${DRILL_DB} conservada para diagnóstico" >&2
    exit 1
fi

echo "RESTORE DRILL PASS: mode=${MODE} drill_db=${DRILL_DB}"
if [[ "$DROP_DRILL" -eq 1 ]]; then
    echo "Dropping isolated drill database ${DRILL_DB}"
    psql "$ADMIN_URL" -v ON_ERROR_STOP=1 \
        -c "DROP DATABASE \"${DRILL_DB}\""
fi
