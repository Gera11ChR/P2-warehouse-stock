"""Owner-run T24 continuation; importing this module is offline and inert.

Cold-copies the complete, stopped Phase C cluster. Only the independent copy
is started or connected to. No sudo, restore, downgrade, original restart,
production fallback, automatic retry, deletion or account activation on source.
Run only after separate owner execution approval of the fixed test logins.
"""

import argparse
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import signal
import stat
import subprocess
import sys
from unittest.mock import patch

import t24_phase_c_rehearsal as c


SOURCE = Path("/tmp/opencode/s01-t24-rehearsal")
ROOT = Path("/tmp/opencode/s01-t24-followup")
POLICY = Path("/tmp/t24_owner_actor_policy.json")
PORT = 65426
SYSTEM = "7708832640568591703"  # A physical copy MUST retain this identifier.
PHASE_C_SHA256 = "347d5bffbf274265dae5a0d42f4093e85842491ebc1d9052f602bf38f337af02"
EVIDENCE_SHA256 = "24aa7d2b5876b7e4c2109da01903a26c24548e20cb7a5218ad8c9984c65e8132"
POLICY_SHA256 = "d38e3ef920c8ab2abd9138326b948f8871df8a0032f70b8bcd7366c0d96dbd04"
LOCAL_POLICY_SHA256 = "bd22a1ae7304305e4af3e14c0455d81593f47b3489bef3ba5923d09c916a75b7"
MAX_TREE = 2 << 30
MAX_ENTRIES = 20000
APPROVED = (
    ("demo-operador", "OA"),
    ("CARLOS MANUEL PEREZ DIAZ", "TC"),
    ("ELMER VICENTE TIQUET", "TC"),
    ("ENRIQUE CEBALLOS", "TC"),
    ("GUSTAVO ALEJANDRO MONTEJO", "TC"),
    ("JOEL MUÑOZ MALDONADO", "TC"),
    ("Jesús Guillermo Bautista S.", "TC"),
    ("NEHILOT OLIVA AGUILAR", "TC"),
    ("PEDRO DE LA CRUZ JIMENEZ", "TC"),
    ("YAVEB NISCIT ALMEIDA VELAZQUEZ", "TC"),
    ("p2admin", None), ("migracion-0028", None), ("otro", None), ("1", None),
    ("Conejillo de India", None), ("Conejillo de India 2", None),
    ("Teletubi 1", None), ("Test 1", None), ("Test 2", None),
)
# Synthetic fixture logins, never inferred human logins or production mappings.
TEST_LOGINS = {
    "demo-operador": "t24.followup.oa",
    "CARLOS MANUEL PEREZ DIAZ": "t24.followup.tc01",
    "ELMER VICENTE TIQUET": "t24.followup.tc02",
    "ENRIQUE CEBALLOS": "t24.followup.tc03",
    "GUSTAVO ALEJANDRO MONTEJO": "t24.followup.tc04",
    "JOEL MUÑOZ MALDONADO": "t24.followup.tc05",
    "Jesús Guillermo Bautista S.": "t24.followup.tc06",
    "NEHILOT OLIVA AGUILAR": "t24.followup.tc07",
    "PEDRO DE LA CRUZ JIMENEZ": "t24.followup.tc08",
    "YAVEB NISCIT ALMEIDA VELAZQUEZ": "t24.followup.tc09",
}
require = c.require
Blocked = c.Blocked


def classify_policy(document):
    require(document == {"version": 1, "entries": [
        {"legacy_actor": actor, "status": "LINK" if role else "HISTORICAL_ONLY",
         "intended_role": role, "account_login": None} for actor, role in APPROVED]},
        "approved classifications differ")
    linked = copy.deepcopy(document)
    for entry in linked["entries"]:
        entry["account_login"] = TEST_LOGINS.get(entry["legacy_actor"])
    negative = copy.deepcopy(document)
    negative["entries"] = [e for e in negative["entries"] if e["legacy_actor"] != "p2admin"]
    return linked, negative


def file_hash(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        start = os.fstat(stream.fileno())
        require(stat.S_ISREG(start.st_mode) and start.st_uid == os.geteuid()
                and start.st_nlink == 1 and start.st_size <= MAX_TREE,
                "protected file metadata differs")
        h = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
        end = os.fstat(stream.fileno())
        require((start.st_dev, start.st_ino, start.st_size, start.st_mtime_ns)
                == (end.st_dev, end.st_ino, end.st_size, end.st_mtime_ns),
                "file changed during read")
    return {"sha256": h.hexdigest(), "size": start.st_size,
            "mode": stat.S_IMODE(start.st_mode)}


def tree_manifest(root):
    """Complete bounded tree; symlinks, hard links and special files fail closed."""
    require(root.resolve() == root and root.is_dir(), "tree path is not independent")
    result, total = {}, 0

    def visit(directory):
        nonlocal total
        info = directory.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
                and not stat.S_IMODE(info.st_mode) & 0o077, "tree directory metadata differs")
        result[str(directory.relative_to(root))] = {"directory": True,
                                                   "mode": stat.S_IMODE(info.st_mode)}
        for path in sorted(directory.iterdir()):
            require(len(result) < MAX_ENTRIES, "tree inventory exceeds bound")
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                visit(path)
            else:
                require(stat.S_ISREG(info.st_mode), "symlink or special file is forbidden")
                total += info.st_size
                require(total <= MAX_TREE, "tree bytes exceed bound")
                result[str(path.relative_to(root))] = file_hash(path)
    visit(root)
    return result


def cold_copy(source, destination, manifest):
    """Copy ALL cluster files, including WAL/xact; never copy single DB folders."""
    require(destination.parent.resolve() == destination.parent
            and destination != source and source not in destination.parents
            and destination not in source.parents, "cold copy paths overlap or alias")
    require(tree_manifest(source) == manifest, "cold source changed before copy")
    destination.mkdir(mode=0o700)  # exclusive: an existing destination is never reused
    for name, entry in sorted(manifest.items(), key=lambda item: (len(Path(item[0]).parts), item[0])):
        if name == ".":
            continue
        src, dst = source / name, destination / name
        if entry.get("directory"):
            dst.mkdir(mode=entry["mode"])
            continue
        fd = os.open(src, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as original:
            info = os.fstat(original.fileno())
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "copy source is not regular")
            out = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, entry["mode"])
            with os.fdopen(out, "wb") as stream:
                os.fchmod(stream.fileno(), entry["mode"])
                for chunk in iter(lambda: original.read(1 << 20), b""):
                    stream.write(chunk)
                stream.flush()
                os.fsync(stream.fileno())
                copied = os.fstat(stream.fileno())
                require(copied.st_nlink == 1 and (copied.st_dev, copied.st_ino)
                        != (info.st_dev, info.st_ino), "copy aliases protected file")
    require(tree_manifest(source) == manifest == tree_manifest(destination), "cold copy differs")


def no_source_processes():
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            if (proc / "comm").read_text().strip() != "postgres":
                continue
            command = (proc / "cmdline").read_bytes()
            require(os.fsencode(str(SOURCE)) not in command, "source postgres is running")
        except (FileNotFoundError, ProcessLookupError):
            continue
    sockets = Path("/proc/net/unix").read_text().splitlines()[1:]
    require(not any(len(parts := line.split(maxsplit=7)) == 8
                    and parts[7].startswith(str(SOURCE / "socket") + "/") for line in sockets),
            "source socket is bound")


def verify_control(output, *, stopped):
    identity = re.search(rb"(?m)^Database system identifier:\s+(\d+)\s*$", output)
    require(identity and identity[1].decode() == SYSTEM
            and SYSTEM not in {c.PRODUCTION_SYSTEM, c.SOURCE_SYSTEM}, "physical cluster identity differs")
    if stopped:
        require(re.search(rb"(?m)^Database cluster state:\s+shut down\s*$", output),
                "cluster shutdown is unconfirmed")


def verify_cold_layout():
    data = SOURCE / "data"
    require(not os.path.lexists(data / "postmaster.pid") and not os.listdir(SOURCE / "socket"),
            "source cluster is not stopped")
    require((data / "PG_VERSION").read_text().strip() == "18", "source major version differs")
    require(not os.listdir(data / "pg_tblspc"), "external tablespaces are unsupported")
    require(all((data / name).is_dir() and not (data / name).is_symlink()
                for name in ("global", "base", "pg_wal", "pg_xact")), "complete cluster is required")
    require(not any(os.path.lexists(data / n) for n in ("standby.signal", "recovery.signal", "backup_label")),
            "recovery or online backup state is unsupported")
    forbidden = re.compile(r"^(?:include\w*|data_directory|hba_file|ident_file|external_pid_file|"
                           r"archive_command|archive_library|restore_command|ssl_\w*file|"
                           r"\w*_preload_libraries|dynamic_library_path)\b", re.I)
    for name in ("postgresql.conf", "postgresql.auto.conf"):
        for line in (data / name).read_text().splitlines():
            active = line.split("#", 1)[0].strip()
            require(not forbidden.match(active)
                    and (name != "postgresql.auto.conf" or not active), "external configuration is forbidden")
    for name in ("pg_hba.conf", "pg_ident.conf"):
        require(not any(re.match(r"^include\w*\b", line.strip(), re.I)
                        for line in (data / name).read_text().splitlines()), "external authentication file is forbidden")


def load_source(policy_path, policy_sha256, evidence_sha256):
    """Execution-only, unprivileged read. Never called by import/offline tests on originals."""
    require(policy_path == POLICY and policy_sha256 == POLICY_SHA256
            and evidence_sha256 == EVIDENCE_SHA256, "owner input pins differ")
    for path in (SOURCE, SOURCE / "data", SOURCE / "socket", SOURCE / "code", SOURCE / "retained"):
        require(path.resolve() == path and path.is_dir() and path.stat().st_uid == os.geteuid()
                and stat.S_IMODE(path.stat().st_mode) == 0o700, "protected directory metadata differs")
    require(c.digest((c.REPO / "t24_phase_c_rehearsal.py").read_bytes()) == PHASE_C_SHA256,
            "Phase C component pin differs")
    evidence_bytes = c.read_private(SOURCE / "phase_c_evidence.json", os.geteuid())
    require(c.digest(evidence_bytes) == evidence_sha256, "accepted Phase C report differs")
    report = json.loads(evidence_bytes)
    require(report["status"] == "PHASE_C_REHEARSAL_PASS" and report["rollback_proven"] is True
            and report["protected_unchanged"] is True and report["cleanup_errors"] == []
            and report["production_certified"] is False and report["account_activation_deferred"] is True
            and report["organization_state"] == "PROVISIONING"
            and report["isolated_system_identifier"] == SYSTEM, "Phase C acceptance differs")
    files = {p.name: c.read_private(p, os.geteuid(), strict=p.name != "postgres.log")
             for p in (SOURCE / "retained").iterdir()}
    hashes = c.verify_retained(files)
    require(hashes == report["protected_sha256_before"] == report["protected_sha256_after"]
            == json.loads(c.read_private(SOURCE / "source_hashes.json", os.geteuid())),
            "retained evidence chain differs")
    inventory = json.loads(files["actor_inventory.json"])["fields"]
    policy = c.policy_input(policy_path, policy_sha256, inventory)
    classify_policy(policy)
    require(report["approved_policy_sha256"] == POLICY_SHA256
            and report["local_policy_sha256"] == LOCAL_POLICY_SHA256
            and c.policy_input(SOURCE / "actor_policy.json", LOCAL_POLICY_SHA256, inventory) == policy,
            "applied Phase C policy differs")
    before = json.loads(c.read_private(SOURCE / "baseline_after.json", os.geteuid()))
    code = {str(p.relative_to(SOURCE / "code")): c.read_private(p, os.geteuid())
            for p in (SOURCE / "code").rglob("*") if p.is_file()}
    require(len(code) == 146 and c.code_digest(code) == c.CODE_SHA256 == report["dependency_sha256"],
            "staged application dependency pin differs")
    baseline_module = c.load_module("t24_followup_source_baseline", SOURCE / "code/backend/scripts/baseline_p2.py")
    initial = json.loads(c.read_private(SOURCE / "baseline_before.json", os.geteuid()))
    rollback = json.loads(c.read_private(SOURCE / "baseline_rollback.json", os.geteuid()))
    for name, other, strict in (("adoption_comparison.json", before, False),
                                 ("rollback_comparison.json", rollback, True)):
        comparison = baseline_module.compare(initial, other, strict=strict)
        require(comparison == json.loads(c.read_private(SOURCE / name, os.geteuid()))
                and comparison["passed"] and not comparison["semantic_check_equivalences"],
                "accepted Phase C baseline comparison differs")
        require(len(comparison["documented_additive_changes"]) == (0 if strict else 2),
                "accepted additive change inventory differs")
    require(before["revision"] == "0031" and initial["revision"] == rollback["revision"] == "0030"
            and before["database"] == initial["database"] == c.TENANT and rollback["database"] == c.ROLLBACK
            and before["additive_data"] == {"equipos_integrantes.account_id_non_null": 0},
            "accepted continuation baseline differs")
    observed = c.inventory_from_fields(inventory)
    require(sum(n for rows in observed.values() for raw, n in rows) == 1780
            and sum(n for raw, n in observed[("equipos_integrantes", "usuario")]
                    if dict(APPROVED)[raw.decode("utf-8")] == "TC") == 11,
            "retained occurrence or membership count differs")
    require(report["actor_totals"] == {"policy_entries": 19, "occurrences": 1780, "linked": 0,
            "deferred_no_login": 10, "deferred_account_not_found": 0, "historical_only": 9,
            "not_observed": 0}, "accepted actor totals differ")
    identities = report["database_identities"]
    require(set(identities) == {c.TENANT, c.CONTROL, c.ROLLBACK}
            and len({t["database_oid"] for t in identities.values()}) == 3,
            "source database inventory differs")
    for name, target in identities.items():
        require(target == {"database": name, "database_oid": target["database_oid"],
            "system_identifier": SYSTEM, "data_directory": str(SOURCE / "data"),
            "socket": str(SOURCE / "socket"), "port": c.PORT, "user": c.ADMIN}
            and type(target["database_oid"]) is int and target["database_oid"] > 0,
            "source database identity differs")
    return {"report": report, "policy": policy, "fields": inventory, "baseline": before, "code": code}


class ActivationIO:
    """Only replace human I/O; the real CLI cryptography and transactions run."""
    def __init__(self):
        self.password = "T24-" + secrets.token_urlsafe(30)
        self.secret = None
        self.password_reads = 0
        self.secret_displays = 0

    def write(self, line):
        prefix = "Secreto TOTP (se muestra una sola vez): "
        if line.startswith(prefix):
            require(self.secret is None, "TOTP secret displayed more than once")
            self.secret = line[len(prefix):]
            self.secret_displays += 1

    def prompt(self, _prompt):
        raise Blocked("unexpected interactive prompt")

    def prompt_secret(self, _prompt):
        if self.password_reads < 2:
            self.password_reads += 1
            return self.password
        require(self.secret is not None, "TOTP seed was not displayed")
        import pyotp
        return pyotp.TOTP(self.secret).now()


class Followup:
    def __init__(self, source):
        self.source = source
        self.started = False
        self.stage = "preflight"
        self.original_connect = None
        self.manifest = None
        self.activation = None
        self.targets = {}
        self.report = {"status": "BLOCKED", "production_certified": False,
            "test_only_activation": True, "phase_c_repeated": False,
            "source_phase_c_sha256": EVIDENCE_SHA256, "source_system_identifier": SYSTEM,
            "copied_system_identifier": SYSTEM, "workspace": str(ROOT),
            "protected_unchanged": False, "cleanup_errors": [], "steps": []}

    def url(self, database):
        require(database in {c.TENANT, c.CONTROL}, "unauthorized follow-up database")
        return f"postgresql://{c.ADMIN}@:{PORT}/{database}?host={ROOT / 'socket'}"

    def tool(self, name, args, *, allowed=(0,)):
        require(name in {"pg_controldata", "pg_ctl"}, "unauthorized follow-up executable")
        if name == "pg_controldata":
            require(args in (["-D", str(SOURCE / "data")], ["-D", str(ROOT / "data")]),
                    "unauthorized control-file path")
        else:
            require(args[:2] == ["-D", str(ROOT / "data")], "original cluster operation is forbidden")
            require(args == self.start_args() or args in (
                ["-D", str(ROOT / "data"), "status"],
                ["-D", str(ROOT / "data"), "-m", "fast", "-w", "stop"]),
                "unauthorized cluster operation")
        done = subprocess.run([str(c.BIN / name), *args], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={"PATH": str(c.BIN) + ":/usr/bin:/bin", "LC_ALL": "C.UTF-8"}, timeout=120)
        require(done.returncode in allowed, "PostgreSQL tool failed; raw output withheld")
        return done.returncode, done.stdout

    def source_stopped(self):
        verify_cold_layout()
        no_source_processes()
        _, output = self.tool("pg_controldata", ["-D", str(SOURCE / "data")])
        verify_control(output, stopped=True)

    def start_args(self):
        options = (f"-k {ROOT / 'socket'} -p {PORT} -c listen_addresses='' "
            f"-c data_directory={ROOT / 'data'} -c hba_file={ROOT / 'data/pg_hba.conf'} "
            f"-c ident_file={ROOT / 'data/pg_ident.conf'} -c unix_socket_permissions=0700 "
            "-c logging_collector=off -c log_statement=none -c log_min_error_statement=panic "
            "-c log_destination=stderr -c log_error_verbosity=terse -c archive_mode=off "
            "-c statement_timeout=300000 -c lock_timeout=5000")
        return ["-D", str(ROOT / "data"), "-l", str(ROOT / "postgres.log"), "-w", "start", "-o", options]

    def stage_code(self):
        for name, data in self.source["code"].items():
            destination = ROOT / "code" / name
            destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            c.write_new(destination, data)
        require(c.code_digest({n: c.read_private(ROOT / "code" / n, os.geteuid())
                              for n in self.source["code"]}) == c.CODE_SHA256,
                "follow-up application code differs")
        require(not any(name.startswith("app") for name in sys.modules), "application imported before isolation")
        from cryptography.fernet import Fernet
        self.key = Fernet.generate_key().decode()
        os.environ.clear()
        os.environ.update(PATH=str(c.BIN) + ":/usr/bin:/bin", LC_ALL="C.UTF-8", P2_ENV="development",
            HOME=str(ROOT / "home"), PYTHONDONTWRITEBYTECODE="1",
            PYTHONPATH=str(ROOT / "code/backend"), P2_DATABASE_URL=self.url(c.TENANT),
            P2_CONTROL_DATABASE_URL=self.url(c.CONTROL), P2_MFA_ENCRYPTION_KEY=self.key,
            ALLOWED_ORIGINS="http://localhost:5173")
        sys.path.insert(0, str(ROOT / "code/backend"))
        from app.provisioning import adopt, cli
        self.adopt, self.cli = adopt, cli
        self.original_connect = adopt.psycopg.connect
        self.baseline = c.load_module("t24_followup_baseline", ROOT / "code/backend/scripts/baseline_p2.py")
        for database in (c.TENANT, c.CONTROL):
            self.targets[database] = adopt.RehearsalTarget(database,
                self.source["report"]["database_identities"][database]["database_oid"], SYSTEM,
                str(ROOT / "data"), str(ROOT / "socket"), PORT, c.ADMIN)

    def checked_connect(self, url=None, *args, **kwargs):
        require(not args and set(kwargs) <= {"autocommit", "connect_timeout", "options"}
                and kwargs.get("options", "") in ("", "-c default_transaction_read_only=on"),
                "connection overrides are forbidden")
        target = self.checked_target(url)
        conn = self.original_connect(url, **{**kwargs, "connect_timeout": 5})
        try:
            self.adopt._pin_connection(conn, target)
        except BaseException:
            conn.close()
            raise
        return conn

    def checked_target(self, url):
        # Existing URL validation accepts both SQLAlchemy canonical escaping and
        # the raw socket spelling, but never extra libpq options or other hosts.
        for target in self.targets.values():
            try:
                self.adopt._checked_url(url, target)
                return target
            except self.adopt.AdoptionError:
                continue
        raise Blocked("production or original endpoint is forbidden")

    def checked_migration(self, args, **kwargs):
        require(isinstance(args, list) and len(args) == 7 and args[:4]
                == [sys.executable, "-m", "alembic", "-x"] and args[5:] == ["upgrade", "head"]
                and args[4].startswith("tenant_url="), "unauthorized application subprocess")
        require(self.checked_target(args[4].split("=", 1)[1]).database == c.TENANT
                and kwargs.get("cwd") == ROOT / "code/backend", "migration endpoint differs")
        env = kwargs.get("env", {})
        require(env.get("P2_CONTROL_DATABASE_URL") == self.url(c.CONTROL)
                and env.get("PGOPTIONS") == "-c role=" + c.OWNER
                and not any(k.startswith("PG") and k != "PGOPTIONS" and v for k, v in env.items())
                and env.get("PYTHONPATH") == str(ROOT / "code/backend"), "migration environment differs")
        require(self.checked_target(env.get("P2_DATABASE_URL")).database == c.TENANT,
                "migration fallback endpoint differs")
        return self.application_subprocess(args, **{**kwargs, "stdin": subprocess.DEVNULL})

    @contextmanager
    def connection_guard(self):
        self.application_subprocess = subprocess.run
        with patch.object(self.adopt.psycopg, "connect", self.checked_connect), \
                patch.object(subprocess, "run", self.checked_migration):
            yield

    def capture(self):
        with self.adopt.psycopg.connect(self.url(c.TENANT), autocommit=True) as conn:
            return self.baseline.capture(conn, expect_database=c.TENANT)

    def compare(self, before, after, *, links):
        outcome = self.baseline.compare(before, after, strict=links == before["additive_data"][
            "equipos_integrantes.account_id_non_null"])
        require(outcome["passed"] and not outcome["documented_additive_changes"]
                and not outcome["semantic_check_equivalences"], "full operational baseline differs")
        require(before["revision"] == after["revision"] == "0031"
                and before["database"] == after["database"] == c.TENANT
                and after["additive_data"] == {"equipos_integrantes.account_id_non_null": links},
                "unexpected revision, database or membership links")
        return outcome

    def verify_actors(self):
        with self.adopt.psycopg.connect(self.url(c.TENANT), autocommit=True) as conn:
            with conn.transaction(force_rollback=True):
                conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                actual = self.adopt.collect_inventory(conn)
        require({k: sorted(rows) for k, rows in actual.items()}
                == c.inventory_from_fields(self.source["fields"]), "historical actors or occurrences differ")

    def control_state(self):
        with self.adopt.psycopg.connect(self.url(c.CONTROL), autocommit=True) as conn:
            row = conn.execute("SELECT id::text, state, db_name, db_host, db_port, runtime_role "
                "FROM organizations WHERE slug='dms_telecom'").fetchone()
        require(row and tuple(row[2:]) == (c.TENANT, str(ROOT / "socket"), PORT, c.TENANT_RT),
                "copied organization routing differs")
        return row[0], row[1]

    def relocate_registry(self):
        with self.adopt.psycopg.connect(self.url(c.CONTROL), autocommit=True) as conn:
            with conn.transaction():
                for table in ("accounts", "sessions", "legacy_actor_map"):
                    require(conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0,
                            "copy already contains application identities")
                rows = conn.execute("UPDATE organizations SET db_host=%s, db_port=%s "
                    "WHERE slug='dms_telecom' AND state='PROVISIONING' AND db_name=%s "
                    "AND db_host=%s AND db_port=%s AND runtime_role=%s RETURNING id",
                    (str(ROOT / "socket"), PORT, c.TENANT, str(SOURCE / "socket"), c.PORT, c.TENANT_RT)).fetchall()
                require(len(rows) == 1, "copied registry relocation failed")
        require(self.control_state()[1] == "PROVISIONING", "copied state is not provisioning")

    def cli_adopt(self, policy_name, *, first_oa=False, reject=False):
        linked, negative = classify_policy(self.source["policy"])
        documents = {"deferred_policy.json": self.source["policy"],
                     "test_link_policy.json": linked, "negative_policy.json": negative}
        require(policy_name in documents, "unauthorized policy input")
        targets = {"tenant": vars(self.targets[c.TENANT]), "control": vars(self.targets[c.CONTROL])}
        for name, expected in ((policy_name, documents[policy_name]), ("targets.json", targets)):
            require(c.read_private(ROOT / name, os.geteuid())
                    == (json.dumps(expected, ensure_ascii=True, indent=2) + "\n").encode(),
                    "private CLI input changed before execution")
        args = ["adopt-tenant", "--admin-url", self.url(c.TENANT), "--control-url", self.url(c.CONTROL),
            "--rehearsal-targets", str(ROOT / "targets.json"), "--slug", "dms_telecom",
            "--display-name", "DMS-Telecom", "--database", c.TENANT, "--owner-role", c.OWNER,
            "--runtime-role", c.TENANT_RT, "--control-runtime-role", c.CONTROL_RT,
            "--policy", str(ROOT / policy_name)]
        if first_oa:
            args += ["--first-oa-login", TEST_LOGINS["demo-operador"], "--first-oa-name", "T24 test-only OA"]
        observed = {}

        def invoke(*positional, **kwargs):
            try:
                result = self.adopt.adopt_tenant(*positional, **kwargs)
                observed["result"] = result
                return result
            except self.adopt.ActorReconciliationHalt as error:
                observed["halt"] = error.reasons
                raise

        with patch.object(self.cli, "adopt_tenant", invoke), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            exitcode = self.cli.main(args)
        if reject:
            require(exitcode != 0 and "result" not in observed and observed.get("halt")
                    and any("p2admin" in reason for reason in observed["halt"]), "unmappable actor was not rejected")
            return {"cli_exitcode": exitcode, "unmapped_actor": "p2admin", "reasons": observed["halt"]}
        require(exitcode == 0 and "result" in observed, "adoption CLI failed; raw output withheld")
        return observed["result"]

    def verify_links(self, result, *, new_memberships):
        require(result.state == "PENDING_ADMIN_ACTIVATION" and result.revision == "0031"
                and result.actors["membership_rows_linked"] == new_memberships
                and result.actors["totals"] == {"policy_entries": 19, "occurrences": 1780,
                    "linked": 10, "deferred_no_login": 0, "deferred_account_not_found": 0,
                    "historical_only": 9, "not_observed": 0}, "test-only reconciliation differs")
        with self.adopt.psycopg.connect(self.url(c.CONTROL), autocommit=True) as conn:
            rows = conn.execute("SELECT m.legacy_actor, a.id::text, a.login, a.role, "
                "a.organization_id::text FROM legacy_actor_map m JOIN accounts a ON a.id=m.account_id").fetchall()
            require(conn.execute("SELECT count(*) FROM legacy_actor_map").fetchone()[0] == 10,
                    "unexpected legacy mappings")
        org_id, state = self.control_state()
        actual = {actor: (account, login, role, org) for actor, account, login, role, org in rows}
        require(set(actual) == set(TEST_LOGINS) and state == "PENDING_ADMIN_ACTIVATION",
                "historical-only actor was mapped")
        for actor, role in APPROVED:
            if role:
                require(actual[actor][1:] == (TEST_LOGINS[actor], role, org_id), "account correspondence differs")
        with self.adopt.psycopg.connect(self.url(c.TENANT), autocommit=True) as conn:
            members = conn.execute("SELECT usuario, account_id::text FROM equipos_integrantes ORDER BY id").fetchall()
        require(len(members) == 20 and sum(account is not None for actor, account in members) == 11,
                "membership link count differs")
        roles = dict(APPROVED)
        for actor, account in members:
            require(account == (actual[actor][0] if roles[actor] == "TC" else None),
                    "Unit membership correspondence differs")
        return {**result.actors, "persisted_mappings": [
            {"legacy_actor": actor, "account_id": actual[actor][0], "test_login": actual[actor][1],
             "role": actual[actor][2], "organization_id": actual[actor][3]}
            for actor in sorted(actual)]}

    def negative_case(self, before):
        result = self.cli_adopt("negative_policy.json", reject=True)
        after = self.capture()
        result["baseline_comparison"] = self.compare(before, after, links=0)
        require(self.control_state()[1] == "FAILED", "failure state was not recorded")
        with self.adopt.psycopg.connect(self.url(c.CONTROL), autocommit=True) as conn:
            for table in ("legacy_actor_map", "accounts", "sessions"):
                require(conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0,
                        "unmappable failure created identities")
        self.verify_actors()
        c.write_json(ROOT / "negative_result.json", result)
        c.write_json(ROOT / "baseline_after_rejection.json", after)
        self.report["steps"].append("unmappable_actor_halt_verified")

    def mapping_case(self, before):
        pending = self.cli_adopt("deferred_policy.json", first_oa=True)
        require(pending.state == "PENDING_ADMIN_ACTIVATION"
                and pending.first_oa == TEST_LOGINS["demo-operador"]
                and pending.actors["totals"] == self.source["report"]["actor_totals"]
                and pending.actors["membership_rows_linked"] == 0, "first OA registration differs")
        org_id, _ = self.control_state()
        with self.adopt.psycopg.connect(self.url(c.CONTROL), autocommit=True) as conn:
            with conn.transaction():
                require(conn.execute("SELECT count(*) FROM accounts").fetchone()[0] == 1,
                        "unexpected initial test accounts")
                for actor, role in APPROVED:
                    if role == "TC":
                        conn.execute("INSERT INTO accounts (login, display_name, role, organization_id, active) "
                            "VALUES (%s,%s,'TC',%s::uuid,false)", (TEST_LOGINS[actor], "T24 test-only TC", org_id))
        first = self.cli_adopt("test_link_policy.json")
        actor_report = self.verify_links(first, new_memberships=11)
        after = self.capture()
        comparison = self.compare(before, after, links=11)
        repeat = self.cli_adopt("test_link_policy.json")
        repeated_report = self.verify_links(repeat, new_memberships=0)
        require(actor_report["persisted_mappings"] == repeated_report["persisted_mappings"],
                "idempotent adoption changed account mappings")
        repeated = self.capture()
        self.compare(after, repeated, links=11)
        self.verify_actors()
        c.write_json(ROOT / "actor_mapping_report.json", actor_report)
        c.write_json(ROOT / "baseline_after_mapping.json", after)
        c.write_json(ROOT / "mapping_comparison.json", comparison)
        self.report["actor_totals"] = first.actors["totals"]
        self.report["membership_links"] = 11
        self.report["idempotent_new_memberships"] = repeat.actors["membership_rows_linked"]
        self.report["steps"].append("test_only_mapping_and_idempotence_verified")
        return after

    def secret_free(self, value):
        text = json.dumps(value, ensure_ascii=False)
        forbidden = [getattr(self, "key", None)]
        if self.activation is not None:
            forbidden += [self.activation.password, self.activation.secret]
        require(not any(secret and secret in text for secret in forbidden), "secret found in evidence")

    def activation_case(self, before):
        self.activation = ActivationIO()
        with self.adopt.psycopg.connect(self.url(c.CONTROL), autocommit=True) as conn:
            require(conn.execute("SELECT count(*) FROM accounts WHERE active OR password_hash IS NOT NULL "
                "OR totp_secret_enc IS NOT NULL OR totp_last_step IS NOT NULL").fetchone()[0] == 0,
                "test accounts were activated before CLI")
        with patch.object(self.cli, "CliIO", return_value=self.activation), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code = self.cli.main(["activate-org-admin", "--tenant", "dms_telecom", "--control-url", self.url(c.CONTROL)])
        require(code == 0 and self.activation.secret_displays == 1 and self.activation.password_reads == 2,
                "first OA CLI activation failed")
        from app.auth.passwords import verify_password
        from cryptography.fernet import Fernet
        org_id, state = self.control_state()
        with self.adopt.psycopg.connect(self.url(c.CONTROL), autocommit=True) as conn:
            accounts = conn.execute("SELECT login, role, organization_id::text, active, password_hash, "
                "totp_secret_enc, totp_last_step FROM accounts").fetchall()
            require(len(accounts) == 10 and conn.execute("SELECT count(*) FROM sessions").fetchone()[0] == 0,
                    "unexpected accounts or sessions")
            audit = conn.execute("SELECT details::text FROM security_audit ORDER BY id").fetchall()
        require(state == "ACTIVE", "copied organization was not activated")
        require(sum(row[1] == "OA" for row in accounts) == 1
                and sum(row[1] == "TC" for row in accounts) == 9
                and {row[0] for row in accounts} == set(TEST_LOGINS.values()),
                "activated account inventory differs")
        for login, role, org, active, password, encrypted, step in accounts:
            require(org == org_id, "account belongs to another organization")
            if role == "OA":
                require(login == TEST_LOGINS["demo-operador"] and active is True
                        and verify_password(self.activation.password, password)
                        and Fernet(self.key.encode()).decrypt(encrypted.encode()).decode() == self.activation.secret
                        and type(step) is int, "activated OA credentials differ")
            else:
                require(role == "TC" and active is False and password is None and encrypted is None
                        and step is None, "Technician was activated")
        self.secret_free(audit)
        require(any(json.loads(row[0]).get("action") == "activate-org-admin"
                    and json.loads(row[0]).get("tenant_state") == "ACTIVE" for row in audit),
                "activation audit is missing")
        after = self.capture()
        c.write_json(ROOT / "activation_comparison.json", self.compare(before, after, links=11))
        c.write_json(ROOT / "baseline_after_activation.json", after)
        self.verify_actors()
        self.report["organization_state"] = state
        self.report["activation"] = {"cli_verified": True, "active_oa": 1, "inactive_tc": 9,
            "sessions": 0, "password_verified": True, "encrypted_totp_verified": True}
        self.report["steps"].append("copied_first_oa_cli_activation_verified")

    def acceptance(self):
        with self.connection_guard():
            before = self.capture()
            self.compare(self.source["baseline"], before, links=0)
            self.verify_actors()
            c.write_json(ROOT / "baseline_before.json", before)
            self.relocate_registry()
            self.negative_case(before)
            after = self.mapping_case(before)
            self.activation_case(after)

    def shutdown(self):
        _, output = self.tool("pg_controldata", ["-D", str(ROOT / "data")])
        verify_control(output, stopped=False)
        status, _ = self.tool("pg_ctl", ["-D", str(ROOT / "data"), "status"], allowed=(0, 3, 4))
        if status == 0:
            self.tool("pg_ctl", ["-D", str(ROOT / "data"), "-m", "fast", "-w", "stop"])
        _, output = self.tool("pg_controldata", ["-D", str(ROOT / "data")])
        verify_control(output, stopped=True)
        require(not os.path.lexists(ROOT / "data/postmaster.pid") and not os.listdir(ROOT / "socket"),
                "follow-up shutdown unconfirmed")

    def run(self):
        require(not os.path.lexists(ROOT) and ROOT.parent.resolve() == ROOT.parent
                and ROOT.parent.is_dir() and ROOT != SOURCE and ROOT.parent == SOURCE.parent,
                "follow-up workspace must be absent and independent")
        self.source_stopped()
        self.manifest = tree_manifest(SOURCE)
        approved_hash = file_hash(POLICY)
        old_env, old_path = dict(os.environ), list(sys.path)
        old_umask = os.umask(0o077)
        handlers, created = {}, False
        try:
            ROOT.mkdir(mode=0o700)
            created = True
            for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                handlers[sig] = signal.signal(sig, lambda number, frame: (_ for _ in ()).throw(Blocked("follow-up interrupted")))
            for name in ("socket", "home"):
                (ROOT / name).mkdir(mode=0o700)
            c.write_json(ROOT / "protected_manifest_before.json", self.manifest)
            self.stage = "cold_copy"
            cold_copy(SOURCE / "data", ROOT / "data", tree_manifest(SOURCE / "data"))
            self.source_stopped()
            require(tree_manifest(SOURCE) == self.manifest, "protected source changed during copy")
            self.stage_code()
            linked, negative = classify_policy(self.source["policy"])
            for name, policy in (("deferred_policy.json", self.source["policy"]),
                                 ("test_link_policy.json", linked), ("negative_policy.json", negative)):
                self.adopt.parse_policy(policy)
                c.write_json(ROOT / name, policy)
            c.write_json(ROOT / "targets.json", {"tenant": vars(self.targets[c.TENANT]),
                                                "control": vars(self.targets[c.CONTROL])})
            self.report["test_link_policy_sha256"] = c.digest(c.read_private(ROOT / "test_link_policy.json", os.geteuid()))
            self.stage = "copied_cluster_start"
            _, output = self.tool("pg_controldata", ["-D", str(ROOT / "data")])
            verify_control(output, stopped=True)
            self.started = True
            self.tool("pg_ctl", self.start_args())
            self.stage = "isolated_acceptance"
            self.acceptance()
            self.report["status"] = "T24_ACCEPTANCE_FOLLOWUP_PASS"
        except Exception as error:
            self.report["failure"] = {"stage": self.stage, "error_type": type(error).__name__}
        finally:
            for sig in handlers:
                signal.signal(sig, signal.SIG_IGN)
            if self.started:
                try:
                    self.shutdown()
                except Exception:
                    self.report["cleanup_errors"].append("copied cluster shutdown unconfirmed")
            try:
                self.source_stopped()
                after = tree_manifest(SOURCE)
                require(after == self.manifest and file_hash(POLICY) == approved_hash,
                        "protected source or approved policy changed")
                self.report["protected_unchanged"] = True
                if created:
                    c.write_json(ROOT / "protected_manifest_after.json", after)
            except Exception:
                self.report["cleanup_errors"].append("protected byte identity unconfirmed")
            try:
                if created:
                    if (ROOT / "postgres.log").is_file():
                        self.secret_free(c.read_private(ROOT / "postgres.log", os.geteuid(), strict=False).decode())
                    if self.report["cleanup_errors"]:
                        self.report["status"] = "BLOCKED"
                    self.secret_free(self.report)
                    c.write_json(ROOT / "followup_evidence.json", self.report)
            except Exception:
                self.report = {"status": "BLOCKED", "cleanup_errors": ["safe evidence write failed"]}
            for sig, handler in handlers.items():
                signal.signal(sig, handler)
            sys.path[:] = old_path
            os.environ.clear()
            os.environ.update(old_env)
            os.umask(old_umask)
        return self.report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute-isolated-followup", action="store_true", required=True,
                        help="owner-approved test-only account creation/mapping and OA activation")
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--policy-sha256", required=True)
    parser.add_argument("--source-evidence-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        require(os.geteuid() == pwd.getpwnam("gerar").pw_uid and os.geteuid() != 0,
                "run as unprivileged gerar")
        require(not any(k.startswith("PG") and v for k, v in os.environ.items()), "libpq overrides are forbidden")
        require(not os.path.lexists(ROOT), "follow-up workspace already exists")
        source = load_source(args.policy, args.policy_sha256, args.source_evidence_sha256)
        report = Followup(source).run()
    except Exception as error:
        report = {"status": "BLOCKED", "failure": {"stage": "preflight", "error_type": type(error).__name__}}
    print(json.dumps(report, ensure_ascii=True, indent=2))
    print("STOP: T24 pending owner approval; no production activation or cutover; T25 unauthorized.")
    return 0 if report["status"] == "T24_ACCEPTANCE_FOLLOWUP_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
