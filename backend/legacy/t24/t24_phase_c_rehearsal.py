"""Owner-run T24 account-deferred rehearsal. Import is offline and inert.

The sole sudo operation is a file-only reader of the fixed retained v2 evidence.
PostgreSQL runs as the invoking unprivileged OS user in a new, never-reused root.
No production URL, workspace override, automatic retry, or destructive cleanup.
"""

import argparse
import base64
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pwd
import re
import signal
import stat
import subprocess
import sys


REPO = Path(__file__).resolve().parent
ROOT = Path("/tmp/opencode/s01-t24-rehearsal")
SOURCE = Path("/var/lib/postgresql/t24-actor-discovery-v2")
SOURCE_SYSTEM = "7707700825039416280"
PRODUCTION_SYSTEM = "7675862123398147199"
BIN = Path("/usr/lib/postgresql/18/bin")
PORT = 65425
TENANT = "p2_t24_rehearsal"
CONTROL = "dms_t24_control"
ROLLBACK = "p2_t24_rollback"
ADMIN = "t24_rehearsal_admin"
OWNER = "dms_t24_rehearsal_own"
TENANT_RT = "dms_t24_rehearsal_rt"
CONTROL_RT = "dms_t24_control_rt"
CERTIFICATE = "check_verification_retry2.json"
CERTIFICATE_LOG = "check_verification_retry2_postgres.log"
BASE_FILES = ("p2.dump", "execution_evidence.json", "source_baseline.json",
              "restored_baseline.json", "postgres.log", "readback_evidence.json",
              "readback_postgres.log", "actor_inventory.json", "inventory_postgres.log")
OLD_RESULTS = ("check_verification.json", "check_verification_retry1.json")
OLD_LOGS = ("check_verification_postgres.log", "check_verification_retry1_postgres.log")
CHECK_NAMES = frozenset(("ck_actas_reportes_tipo", "ck_importaciones_estado",
    "ck_importaciones_formato", "ck_movimientos_cabecera_estado", "ck_movimientos_cabecera_tipo",
    "ck_secciones_tipo", "ck_seguimientos_estado", "ck_skus_tipo",
    "ck_stock_movements_type", "ck_stock_transfers_status"))
ACTOR_FIELDS = (("administradores", "actor_id"), ("actor_almacen_scopes", "actor_id"),
    ("equipos_integrantes", "usuario"), ("auditoria_eventos", "usuario"),
    ("operaciones_idempotencia", "actor"), ("movimientos_cabecera", "usuario"),
    ("seguimientos", "usuario"), ("actividades_reportes", "usuario"),
    ("historial_importaciones", "usuario"))
# Pins the complete staged backend/migration/helper dependency closure, excluding .env/tests.
CODE_SHA256 = "b380e0fb15fac4370fab67e47a966a4ba35a71f9b841ade7c7432566798f4932"
MAX_FILE = 64 << 20
MAX_BUNDLE = 192 << 20


class Blocked(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise Blocked(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_private(path, uid, *, strict=True):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == uid
                and (not strict or stat.S_IMODE(info.st_mode) == 0o600)
                and info.st_size <= MAX_FILE, "input file metadata differs")
        data = stream.read(MAX_FILE + 1)
    require(len(data) <= MAX_FILE, "input file exceeds bound")
    return data


def verify_retained(files):
    """Validate the existing certification, never call the Phase B executable."""
    cert = json.loads(files[CERTIFICATE])
    require(cert.get("status") == "CHECK_RECONCILIATION_PASS"
            and cert.get("eligible_for_t24_snapshot_rehearsal") is True
            and cert.get("production_certified") is False and cert.get("rollback_proven") is False
            and cert.get("cleanup_errors") == [] and cert.get("protected_unchanged") is True,
            "Phase B certification is not clean")
    before = cert.get("protected_sha256_before")
    require(isinstance(before, dict) and len(before) == 12
            and before == cert.get("protected_sha256_after")
            and set(BASE_FILES) <= before.keys()
            and before.keys() <= set((*BASE_FILES, *OLD_RESULTS, *OLD_LOGS)),
            "Phase B protected inventory differs")
    require(set(files) == {*before, CERTIFICATE, *(
        (CERTIFICATE_LOG,) if CERTIFICATE_LOG in files else ())}, "retained entries differ")
    require(all(digest(files[n]) == h for n, h in before.items()), "retained artifact hash differs")
    checks = cert.get("checks")
    require(isinstance(checks, list) and len(checks) == 10
            and {c["constraint"] for c in checks} == CHECK_NAMES
            and all(c.get("semantic_equal") is True and c.get("type") == "c"
                    and c.get("validated") is True and c.get("enforced") is True
                    and c.get("no_inherit") is False for c in checks), "Phase B CHECK inventory differs")
    execution = json.loads(files["execution_evidence.json"])
    inventory = json.loads(files["actor_inventory.json"])
    readback = json.loads(files["readback_evidence.json"])
    require(execution["isolated_cluster"]["system_identifier"] == SOURCE_SYSTEM
            == inventory["identity"]["system_identifier"] == readback["identity"]["system_identifier"],
            "retained isolated identity differs")
    require(execution.get("source_system_identifier") == PRODUCTION_SYSTEM
            and execution.get("isolated_cluster_stopped") is True
            and execution.get("archive_sha256") == digest(files["p2.dump"])
            and inventory.get("source_archive_sha256") == digest(files["p2.dump"]),
            "retained archive provenance differs")
    for previous, status in ((inventory, "INVENTORY_COMPLETE"), (readback, "READBACK_COMPLETE")):
        require(previous.get("status") == status and previous.get("cleanup_errors") == []
                and previous.get("protected_unchanged") is True
                and previous.get("protected_sha256_before") == previous.get("protected_sha256_after"),
                "retained evidence chain is not clean")
        hashes = previous["protected_sha256_before"]
        require(isinstance(hashes, dict) and hashes
                and hashes.keys() <= set(BASE_FILES)
                and all(digest(files[n]) == h for n, h in hashes.items()), "retained evidence chain differs")
    return {n: digest(data) for n, data in files.items()}


def export_source(hashes_only=False):
    """Privileged mode: fixed paths, read-only OS calls, no PostgreSQL or application import."""
    uid = pwd.getpwnam("postgres").pw_uid
    require(os.geteuid() == uid, "retained reader requires OS postgres")
    require(not SOURCE.is_symlink() and SOURCE.resolve() == SOURCE, "retained path differs")
    info = SOURCE.stat()
    require(info.st_uid == uid and stat.S_IMODE(info.st_mode) == 0o700, "retained directory metadata differs")
    entries = set(os.listdir(SOURCE))
    allowed = {*BASE_FILES, *OLD_RESULTS, *OLD_LOGS, CERTIFICATE, CERTIFICATE_LOG, "data", "socket"}
    require(entries <= allowed and {*BASE_FILES, CERTIFICATE, "data", "socket"} <= entries,
            "unexpected retained workspace entries")
    for name in ("data", "socket"):
        path = SOURCE / name
        require(not path.is_symlink() and path.is_dir() and path.stat().st_uid == uid
                and stat.S_IMODE(path.stat().st_mode) == 0o700, "retained subdirectory metadata differs")
    require(not os.path.lexists(SOURCE / "data" / "postmaster.pid")
            and not os.listdir(SOURCE / "socket"), "retained v2 is not stopped")
    names = entries - {"data", "socket"}
    files = {n: read_private(SOURCE / n, uid, strict=n != "postgres.log") for n in sorted(names)}
    require(sum(map(len, files.values())) <= MAX_BUNDLE, "retained bundle exceeds bound")
    hashes = verify_retained(files)
    require(hashes == {n: digest(read_private(SOURCE / n, uid, strict=n != "postgres.log"))
                       for n in names}, "retained files changed during read")
    return {"hashes": hashes, **({} if hashes_only else {
        "files": {n: base64.b64encode(data).decode("ascii") for n, data in files.items()}})}


def privileged_export(hashes_only=False):
    source = globals().get("__phase_c_source__") or Path(__file__).read_bytes()
    loader = ("import hashlib,json,sys; p=json.load(sys.stdin); "
              "assert hashlib.sha256(p['code'].encode()).hexdigest()==p['sha256']; "
              "n={'__name__':'t24_retained_reader','__file__':p['file']}; "
              "exec(compile(p['code'],p['file'],'exec'),n); "
              "print(json.dumps(n['export_source'](p['hashes_only'])))")
    payload = json.dumps({"code": source.decode(), "sha256": digest(source),
                          "file": "/tmp/opencode/t24_phase_c_readonly.py", "hashes_only": hashes_only})
    completed = subprocess.run(["/usr/bin/sudo", "-u", "postgres", "/usr/bin/env", "-i",
        "PATH=/usr/bin:/bin", "LC_ALL=C.UTF-8", "/usr/bin/python3", "-B", "-c", loader],
        input=payload.encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=180)
    require(completed.returncode == 0 and len(completed.stdout) <= MAX_BUNDLE * 2,
            "retained read-only export failed; no rehearsal authorized")
    return json.loads(completed.stdout)


def policy_input(path, expected_sha256, fields=None):
    require(re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is not None, "policy SHA-256 is required")
    data = read_private(path, os.geteuid())
    require(len(data) <= 65536 and digest(data) == expected_sha256, "approved policy hash differs")
    document = json.loads(data)
    require(set(document) == {"version", "entries"} and type(document["version"]) is int
            and document["version"] == 1
            and isinstance(document["entries"], list) and len(document["entries"]) == 19,
            "approved policy must contain nineteen entries")
    actors, counts = set(), {"OA": 0, "TC": 0, "HISTORICAL_ONLY": 0}
    for entry in document["entries"]:
        require(set(entry) == {"legacy_actor", "status", "intended_role", "account_login"},
                "policy entry fields differ")
        actor, role = entry["legacy_actor"], entry["intended_role"]
        require(isinstance(actor, str) and actor and actor not in actors
                and entry["account_login"] is None, "policy identifier or deferred login differs")
        actors.add(actor)
        if entry["status"] == "HISTORICAL_ONLY":
            require(role is None and actor != "demo-operador", "historical-only classification differs")
            counts["HISTORICAL_ONLY"] += 1
        else:
            require(entry["status"] == "LINK" and role in {"OA", "TC"}
                    and (role == "OA") == (actor == "demo-operador"), "intended actor role differs")
            counts[role] += 1
    require(counts == {"OA": 1, "TC": 9, "HISTORICAL_ONLY": 9}, "approved classification counts differ")
    if fields is not None:
        observed = inventory_from_fields(fields)
        require({raw.decode("utf-8") for rows in observed.values() for raw, _ in rows} == actors,
                "approved policy does not exactly match retained identifiers")
    return document


def inventory_from_fields(fields):
    require(isinstance(fields, list) and len(fields) == len(ACTOR_FIELDS), "actor field inventory differs")
    result = {}
    for field in fields:
        key = (field["table"], field["column"])
        require(key in ACTOR_FIELDS and key not in result and field["schema"] == "public", "actor field differs")
        rows = []
        for e in field["entries"]:
            raw = bytes.fromhex(e["identifier_utf8_hex"])
            require(e["is_null"] is False and e["is_empty"] is False and raw
                    and raw.decode("utf-8") == e["identifier"] and type(e["occurrences"]) is int
                    and e["occurrences"] > 0, "retained actor bytes/counts differ")
            rows.append((raw, e["occurrences"]))
        require(len(rows) == len({raw for raw, _ in rows})
                and sum(n for _, n in rows) == field["total_rows"], "retained actor totals differ")
        result[key] = sorted(rows)
    return result


def code_files():
    files = {}
    for directory in ("app", "alembic", "alembic_control"):
        for path in sorted((REPO / "backend" / directory).rglob("*")):
            if path.is_file() and path.suffix in {".py", ".mako"}:
                require(not path.is_symlink() and path.resolve() == path, "code symlink is not authorized")
                files[str(path.relative_to(REPO))] = path.read_bytes()
    for name in ("backend/alembic.ini", "backend/alembic_control.ini", "backend/scripts/baseline_p2.py",
                 "t24_check_verifier.py", "t24_v2_check_readback.py", "t24_manual_actor_discovery.py"):
        path = REPO / name
        require(not path.is_symlink() and path.resolve() == path, "code path differs")
        files[name] = path.read_bytes()
    return files


def code_digest(files):
    h = hashlib.sha256()
    for name, data in sorted(files.items()):
        h.update(name.encode() + b"\0" + data + b"\0")
    return h.hexdigest()


def write_new(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)


def write_json(path, value):
    write_new(path, (json.dumps(value, ensure_ascii=True, indent=2) + "\n").encode())


def locale_options(cert):
    databases = [c["collation"].get("database") for c in cert["checks"]
                 if c["collation"].get("database") is not None]
    require(databases and all(d == databases[0] for d in databases), "certified database locale is ambiguous")
    d = databases[0]
    require(d["encoding"] == 6 and d["version"] == d["actual_version"], "certified encoding/collation version differs")
    for name in ("collate", "ctype"):
        require(isinstance(d[name], str) and re.fullmatch(r"[A-Za-z0-9_.@-]{1,100}", d[name]), "locale is unsupported")
    options = ["--encoding=UTF8", "--lc-collate=" + d["collate"], "--lc-ctype=" + d["ctype"]]
    provider = {"c": "libc", "i": "icu", "b": "builtin"}.get(d["provider"])
    require(provider is not None, "collation provider is unsupported")
    options.append("--locale-provider=" + provider)
    if provider != "libc":
        require(isinstance(d["locale"], str) and re.fullmatch(r"[A-Za-z0-9_.@-]{1,100}", d["locale"]), "locale is unsupported")
        options.append(("--icu-locale=" if provider == "icu" else "--builtin-locale=") + d["locale"])
    return options, d


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class Rehearsal:
    def __init__(self, files, policy, code):
        self.files, self.policy, self.code = files, policy, code
        self.hashes = verify_retained(files)
        self.cert = json.loads(files[CERTIFICATE])
        self.inventory = inventory_from_fields(json.loads(files["actor_inventory.json"])["fields"])
        self.system = None
        self.targets = {}
        self.stage = "preflight"
        self.started = False
        self.report = {"status": "BLOCKED", "production_certified": False, "rollback_proven": False,
                       "account_activation_deferred": True, "cleanup_errors": [], "steps": [],
                       "source_system_identifier": SOURCE_SYSTEM, "workspace": str(ROOT),
                       "dependency_sha256": code_digest(code), "protected_sha256_before": self.hashes,
                       "protected_unchanged": False}

    def url(self, database, role=ADMIN):
        require(database in {"postgres", TENANT, CONTROL, ROLLBACK}
                and role in {ADMIN, TENANT_RT, CONTROL_RT}, "unauthorized rehearsal endpoint")
        return f"postgresql://{role}@:{PORT}/{database}?host={ROOT / 'socket'}"

    def tool(self, name, args, *, allowed=(0,), timeout=600):
        require(name in {"initdb", "pg_ctl", "pg_controldata", "pg_restore"}, "unauthorized tool")
        completed = subprocess.run([str(BIN / name), *args], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=dict(os.environ), timeout=timeout)
        require(completed.returncode in allowed, name + " failed; raw output withheld")
        return completed.returncode, completed.stdout

    def control_identity(self):
        require((ROOT / "data").resolve() == ROOT / "data", "rehearsal data path differs")
        _, output = self.tool("pg_controldata", ["-D", str(ROOT / "data")])
        match = re.search(rb"(?m)^Database system identifier:\s+(\d+)\s*$", output)
        require(match and match[1].decode() not in {SOURCE_SYSTEM, PRODUCTION_SYSTEM}, "cluster control identity differs")
        if self.system is not None:
            require(match[1].decode() == self.system, "new cluster identity changed")
        return match[1].decode(), output

    def stage_code(self):
        for name, data in self.code.items():
            destination = ROOT / "code" / name
            destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            write_new(destination, data)
        require(code_digest({n: (ROOT / "code" / n).read_bytes() for n in self.code}) == CODE_SHA256,
                "staged dependency checksum differs")
        sys.path.insert(0, str(ROOT / "code" / "backend"))
        os.environ.clear()
        os.environ.update(PATH=f"{BIN}:/usr/bin:/bin", LC_ALL="C.UTF-8", P2_ENV="development",
            HOME=str(ROOT / "home"),
            PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(ROOT / "code" / "backend"),
            P2_DATABASE_URL=self.url(TENANT), P2_CONTROL_DATABASE_URL=self.url(CONTROL),
            ALLOWED_ORIGINS="http://localhost:5173")
        # Configuration is imported from the private staged tree, which contains no .env.
        require("app.config" not in sys.modules, "application was imported before isolated staging")
        from app.provisioning import adopt, cli
        self.adopt, self.cli = adopt, cli
        self.baseline = load_module("t24_phase_c_baseline", ROOT / "code/backend/scripts/baseline_p2.py")
        self.legacy = load_module("t24_phase_c_legacy", ROOT / "code/t24_manual_actor_discovery.py")
        self.verifier = load_module("t24_phase_c_checks", ROOT / "code/t24_check_verifier.py")
        self.entries = adopt.parse_policy(self.policy)

    @contextmanager
    def connect(self, database):
        target = self.targets.get(database)
        require(target is not None and target.system_identifier == self.system, "database target is not pinned")
        url = self.url(database)
        self.adopt._checked_url(url, target)
        with self.adopt.psycopg.connect(url, autocommit=True, connect_timeout=5) as conn:
            self.adopt._pin_connection(conn, target)
            yield conn

    def create_databases(self, locale):
        import psycopg
        # This sole pre-OID session can address only the new cluster's maintenance DB.
        target = self.adopt.RehearsalTarget("postgres", 5, self.system,
            str(ROOT / "data"), str(ROOT / "socket"), PORT, ADMIN)
        with psycopg.connect(self.url("postgres"), autocommit=True, connect_timeout=5) as conn:
            self.adopt._pin_connection(conn, target)
            require(conn.execute("SELECT rolname FROM pg_roles WHERE rolname = %s", (OWNER,)).fetchone() is None,
                    "rehearsal owner already exists")
            conn.execute(f"CREATE ROLE {OWNER} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS")
            for database in (TENANT, CONTROL, ROLLBACK):
                require(conn.execute("SELECT oid FROM pg_database WHERE datname = %s", (database,)).fetchone() is None,
                        "rehearsal database already exists")
                owner = ADMIN if database == CONTROL else OWNER
                conn.execute(f"CREATE DATABASE {database} OWNER {owner} TEMPLATE template0")
                conn.execute(f"REVOKE ALL ON DATABASE {database} FROM PUBLIC")
                oid = conn.execute("SELECT oid::bigint FROM pg_database WHERE datname = %s", (database,)).fetchone()[0]
                self.targets[database] = self.adopt.RehearsalTarget(database, oid, self.system,
                    str(ROOT / "data"), str(ROOT / "socket"), PORT, ADMIN)
        for database in (TENANT, CONTROL, ROLLBACK):
            with self.connect(database) as conn:
                actual = conn.execute("SELECT datlocprovider, encoding, datcollate, datctype, datlocale, "
                    "datcollversion, pg_database_collation_actual_version(oid) FROM pg_database "
                    "WHERE datname=current_database()").fetchone()
                require(tuple(actual) == tuple(locale[k] for k in (
                    "provider", "encoding", "collate", "ctype", "locale", "version", "actual_version")),
                    "restoration locale does not match certification")
        self.report["database_identities"] = {name: vars(target) for name, target in self.targets.items()}

    def restore(self, database):
        require(database in {TENANT, ROLLBACK}, "unauthorized restore target")
        with self.connect(database) as conn:
            require(conn.execute("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname='public' AND c.relkind IN ('r','p')").fetchone()[0] == 0, "restore target is not empty")
        archive = ROOT / "retained" / "p2.dump"
        require(digest(read_private(archive, os.geteuid())) == self.hashes["p2.dump"], "restore archive hash differs")
        self.tool("pg_restore", ["-w", "-h", str(ROOT / "socket"), "-p", str(PORT), "-U", ADMIN,
            "-d", database, "--role=" + OWNER, "--no-owner", "--no-privileges",
            "--single-transaction", "--exit-on-error", str(archive)])
        with self.connect(database) as conn:
            revision = conn.execute("SELECT version_num FROM public.alembic_version").fetchone()[0]
            require(revision == "0030", "retained archive is not the approved pre-adoption revision")

    def capture(self, database):
        with self.connect(database) as conn:
            return self.baseline.capture(conn, expect_database=database)

    def verify_restored_snapshot(self):
        with self.connect(TENANT) as conn, conn.transaction(force_rollback=True):
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            conn.execute(self.legacy.SETTINGS)

            class Snapshot:
                def query(self, statement, *, stage):
                    return conn.execute(statement).fetchone()[0]

            retained = json.loads(self.files["restored_baseline.json"])
            require(self.legacy.baseline(Snapshot()) == retained, "new restoration differs from retained snapshot")
            found = conn.execute(self.verifier.CHECKS_SQL).fetchone()[0]
            require(len(found) == 10 and {c["name"] for c in found} == CHECK_NAMES, "new restored CHECK inventory differs")
            for row in found:
                self.verifier.validate_check(row, self.verifier.rb.constraint_hashes(retained))
        self.verify_actors()

    def verify_actors(self):
        with self.connect(TENANT) as conn, conn.transaction(force_rollback=True):
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            inventory = self.adopt.collect_inventory(conn)
        require({key: sorted(rows) for key, rows in inventory.items()} == self.inventory,
                "restored historical identifiers or occurrence counts changed")

    def adopt_tenant(self):
        with self.connect(CONTROL):
            self.cli.init_control(admin_url=self.url(CONTROL), control_url=self.url(CONTROL),
                                  control_runtime_role=CONTROL_RT)
        request = self.adopt.AdoptionRequest(slug="dms_telecom", display_name="DMS-Telecom",
            database=TENANT, owner_role=OWNER, runtime_role=TENANT_RT, requested_by="t24-phase-c")
        targets = self.adopt.RehearsalTargets(self.targets[TENANT], self.targets[CONTROL])
        result = self.adopt.adopt_tenant(request, admin_url=self.url(TENANT), control_url=self.url(CONTROL),
            policy=self.entries, control_runtime_role=CONTROL_RT, rehearsal_targets=targets)
        require(result.state == "PROVISIONING" and result.revision == "0031" and result.first_oa == "deferred",
                "account-deferred adoption state differs")
        totals = result.actors["totals"]
        require(totals["policy_entries"] == 19 and totals["deferred_no_login"] == 10
                and totals["historical_only"] == 9 and all(totals[k] == 0 for k in (
                    "linked", "deferred_account_not_found", "not_observed"))
                and result.actors["membership_rows_linked"] == 0, "actor reconciliation differs")
        self.report["actor_totals"] = totals
        self.report["organization_state"] = result.state
        self.verify_actors()
        with self.connect(TENANT) as conn:
            require(conn.execute("SELECT count(*) FROM public.equipos_integrantes WHERE account_id IS NOT NULL").fetchone()[0] == 0,
                    "membership account was assigned")
        with self.connect(CONTROL) as conn:
            for table in ("accounts", "sessions", "legacy_actor_map"):
                require(conn.execute(f"SELECT count(*) FROM public.{table}").fetchone()[0] == 0,
                        "application identity was created")
            row = conn.execute("SELECT state, db_name, db_host, db_port, runtime_role FROM organizations WHERE slug='dms_telecom'").fetchone()
            require(tuple(row) == ("PROVISIONING", TENANT, str(ROOT / "socket"), PORT, TENANT_RT), "tenant registry differs")
        self.verify_isolation()

    def verify_isolation(self):
        control_tables = {"organizations", "accounts", "account_permissions", "sessions", "security_audit",
                          "legacy_actor_map", "provisioning_requests", "migration_manifest"}
        with self.connect(TENANT) as conn:
            for role, database, allowed in ((TENANT_RT, TENANT, True), (TENANT_RT, CONTROL, False),
                                            (CONTROL_RT, TENANT, False), (CONTROL_RT, CONTROL, True)):
                require(conn.execute("SELECT has_database_privilege(%s,%s,'CONNECT')", (role, database)).fetchone()[0] is allowed,
                        "tenant/control database privileges differ")
            for table in self.baseline.LEDGER_TABLES:
                for privilege in ("UPDATE", "DELETE", "TRUNCATE"):
                    require(conn.execute("SELECT has_table_privilege(%s,%s,%s)", (TENANT_RT, table, privilege)).fetchone()[0] is False,
                            "runtime ledger mutation privilege exists")
            tenant_tables = {r[0] for r in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'").fetchall()}
            require(not (control_tables & tenant_tables), "control tables leaked into tenant")
        with self.connect(CONTROL) as conn:
            actual = {r[0] for r in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'").fetchall()}
            require(actual == control_tables | {"alembic_version"}, "control schema contains operational tables")
        # First prove both runtime roles can reach their own pinned database.
        for database, role in ((TENANT, TENANT_RT), (CONTROL, CONTROL_RT)):
            with self.adopt.psycopg.connect(self.url(database, role), connect_timeout=5) as conn:
                row = conn.execute("SELECT current_database(), session_user, current_user, "
                    "(SELECT oid::bigint FROM pg_database WHERE datname=current_database())").fetchone()
                require(tuple(row) == (database, role, role, self.targets[database].database_oid),
                        "runtime database identity differs")
        # Exercise the real runtime connection denials, never production targets.
        for database, role in ((CONTROL, TENANT_RT), (TENANT, CONTROL_RT)):
            try:
                conn = self.adopt.psycopg.connect(self.url(database, role), connect_timeout=5)
            except (self.adopt.psycopg.OperationalError, self.adopt.psycopg.errors.InsufficientPrivilege) as error:
                # libpq connection failures may expose no SQLSTATE. Require the
                # explicit C-locale CONNECT-denial diagnostic, not any failure.
                state = getattr(error, "sqlstate", None)
                require(state == "42501" or (state is None
                    and f'permission denied for database "{database}"' in str(error)
                    and "CONNECT privilege" in str(error)), "runtime connection denial is unconfirmed")
                continue
            else:
                conn.close()
                raise Blocked("cross-database runtime connection succeeded")

    def compare_preserved(self, before, after, *, strict):
        outcome = self.baseline.compare(before, after, strict=strict)
        require(outcome["passed"], "operational baseline comparison failed")
        # Both captures are inside this one pinned cluster. Neither 0031 nor
        # adoption authorizes a CHECK rewrite or a new semantic-equivalence waiver.
        require(outcome["semantic_check_equivalences"] == [], "unexpected CHECK representation changed")
        require(before["ledger"] == after["ledger"] and before["rows"] == after["rows"]
                and before["stock"] == after["stock"] and before["movements"] == after["movements"],
                "operational records changed")
        require(after["additive_data"]["equipos_integrantes.account_id_non_null"] == 0, "account links were created")
        if not strict:
            require(before["revision"] == "0030" and after["revision"] == "0031"
                    and len(outcome["documented_additive_changes"]) == 2, "additive migration result differs")
        return outcome

    def shutdown(self):
        _, _ = self.control_identity()
        code, _ = self.tool("pg_ctl", ["-D", str(ROOT / "data"), "status"], allowed=(0, 3, 4))
        if code == 0:
            self.tool("pg_ctl", ["-D", str(ROOT / "data"), "-m", "fast", "-w", "stop"], timeout=120)
        _, output = self.control_identity()
        require(re.search(rb"(?m)^Database cluster state:\s+shut down\s*$", output)
                and not os.path.lexists(ROOT / "data/postmaster.pid")
                and not os.listdir(ROOT / "socket"), "rehearsal shutdown unconfirmed")

    def run(self):
        require(not os.path.lexists(ROOT) and ROOT.parent.resolve() == ROOT.parent
                and ROOT.parent.is_dir(), "rehearsal workspace must be absent under the real parent")
        require(code_digest(self.code) == CODE_SHA256, "rehearsal dependency checksum differs")
        options, locale = locale_options(self.cert)
        old_umask = os.umask(0o077)
        old_env = dict(os.environ)
        handlers = {}
        created = False
        try:
            ROOT.mkdir(mode=0o700)
            created = True
            for name in ("retained", "socket", "home"):
                (ROOT / name).mkdir(mode=0o700)
            for name, data in self.files.items():
                write_new(ROOT / "retained" / name, data)
            write_json(ROOT / "actor_policy.json", self.policy)
            self.report["local_policy_sha256"] = digest((ROOT / "actor_policy.json").read_bytes())
            write_json(ROOT / "source_hashes.json", self.hashes)
            for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                handlers[sig] = signal.signal(sig, lambda number, frame: (_ for _ in ()).throw(Blocked("rehearsal interrupted")))
            self.stage_code()
            self.stage = "cluster_initialization"
            for tool in ("initdb", "pg_ctl", "pg_restore", "pg_controldata"):
                _, version = self.tool(tool, ["--version"])
                require(re.search(rb"\(PostgreSQL\) 18(?:\.|\b)", version), "PostgreSQL tool is not version 18")
            self.tool("initdb", ["-D", str(ROOT / "data"), "-U", ADMIN, "--auth-local=trust",
                "--auth-host=reject", *options])
            self.system, output = self.control_identity()
            require(b"shut down" in output, "new cluster is not initially stopped")
            self.report["isolated_system_identifier"] = self.system
            self.started = True  # Also clean up a partially acknowledged startup.
            self.tool("pg_ctl", ["-D", str(ROOT / "data"), "-l", str(ROOT / "postgres.log"), "-w", "start",
                "-o", f"-k {ROOT / 'socket'} -p {PORT} -c listen_addresses='' -c unix_socket_permissions=0700 "
                      "-c logging_collector=off -c log_statement=none -c log_min_error_statement=panic "
                      "-c log_error_verbosity=terse -c statement_timeout=300000 -c lock_timeout=5000"], timeout=120)
            self.create_databases(locale)
            self.stage = "tenant_restore"
            self.restore(TENANT)
            self.verify_restored_snapshot()
            before = self.capture(TENANT)
            write_json(ROOT / "baseline_before.json", before)
            self.report["steps"].append("retained_restore_verified")
            self.stage = "account_deferred_adoption"
            self.adopt_tenant()
            after = self.capture(TENANT)
            write_json(ROOT / "baseline_after.json", after)
            write_json(ROOT / "adoption_comparison.json", self.compare_preserved(before, after, strict=False))
            self.report["steps"].append("account_deferred_adoption_verified")
            self.stage = "restore_based_rollback"
            self.restore(ROLLBACK)
            rollback = self.capture(ROLLBACK)
            write_json(ROOT / "baseline_rollback.json", rollback)
            write_json(ROOT / "rollback_comparison.json", self.compare_preserved(before, rollback, strict=True))
            self.report["rollback_proven"] = True
            self.report["steps"].append("independent_archive_restore_verified")
            self.report["status"] = "PHASE_C_REHEARSAL_PASS"
        except Exception as error:
            self.report["failure"] = {"stage": self.stage, "error_type": type(error).__name__}
            if isinstance(error, Blocked):
                self.report["failure"]["reason"] = str(error)
        finally:
            for sig in handlers:
                signal.signal(sig, signal.SIG_IGN)
            if self.started:
                try:
                    self.shutdown()
                except Exception:
                    self.report["cleanup_errors"].append("isolated shutdown unconfirmed")
            try:
                after_hashes = privileged_export(hashes_only=True)["hashes"]
                self.report.update(protected_sha256_before=self.hashes, protected_sha256_after=after_hashes,
                                   protected_unchanged=after_hashes == self.hashes)
                require(after_hashes == self.hashes, "protected evidence changed")
            except Exception:
                self.report["cleanup_errors"].append("retained evidence byte identity unconfirmed")
            if self.report["cleanup_errors"]:
                self.report["status"] = "BLOCKED"
            if created:
                try:
                    write_json(ROOT / "phase_c_evidence.json", self.report)
                except Exception:
                    self.report["status"] = "BLOCKED"
                    self.report["cleanup_errors"].append("one-shot rehearsal report could not be written")
            for sig, handler in handlers.items():
                signal.signal(sig, handler)
            os.environ.clear()
            os.environ.update(old_env)
            os.umask(old_umask)
        return self.report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", required=True, type=Path)
    parser.add_argument("--policy-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        require(os.geteuid() != 0, "run as the unprivileged owner, not root")
        require(not any(k.startswith("PG") and v for k, v in os.environ.items()), "libpq environment overrides are forbidden")
        require(not os.path.lexists(ROOT), "rehearsal workspace already exists")
        policy = policy_input(args.policy, args.policy_sha256)
        code = code_files()
        require(code_digest(code) == CODE_SHA256, "rehearsal dependency checksum differs")
        exported = privileged_export()
        files = {n: base64.b64decode(data, validate=True) for n, data in exported["files"].items()}
        hashes = verify_retained(files)
        require(hashes == exported["hashes"], "retained export hash differs")
        policy_input(args.policy, args.policy_sha256, json.loads(files["actor_inventory.json"])["fields"])
        rehearsal = Rehearsal(files, policy, code)
        rehearsal.report["approved_policy_sha256"] = args.policy_sha256
        report = rehearsal.run()
    except Exception as error:
        report = {"status": "BLOCKED", "production_certified": False, "rollback_proven": False,
                  "failure": {"stage": "preflight", "error_type": type(error).__name__}}
        if isinstance(error, Blocked):
            report["failure"]["reason"] = str(error)
    print(json.dumps(report, ensure_ascii=True, indent=2))
    print("STOP: T24 pending owner approval; no production cutover; T25 unauthorized.")
    return 0 if report["status"] == "PHASE_C_REHEARSAL_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
