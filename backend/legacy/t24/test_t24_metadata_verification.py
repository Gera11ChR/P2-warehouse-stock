"""Offline regression for the embedded schema-extraction invocation; no tools run."""

import ast
from pathlib import Path
import re
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


class MetadataVerificationTests(unittest.TestCase):
    def literal_validator(self):
        launcher = Path(__file__).with_name("t24_metadata_verification.sh")
        body = launcher.read_text().split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
        tree = ast.parse(body)
        definitions = [node for node in tree.body if (
            isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "TARGETS"
                    for target in node.targets)
        ) or (isinstance(node, ast.FunctionDef) and node.name == "require")]
        namespace = {"re": re}
        exec(compile(ast.Module(body=definitions, type_ignores=[]), str(launcher), "exec"), namespace)
        main = next(node for node in tree.body
                    if isinstance(node, ast.FunctionDef) and node.name == "main")
        checks = next(node for node in main.body if isinstance(node, ast.For)
                      and isinstance(node.target, ast.Name) and node.target.id == "check")
        validation = [node for node in checks.body if (
            isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "allowed"
                    for target in node.targets)
        ) or (isinstance(node, ast.For) and isinstance(node.target, ast.Name)
              and node.target.id == "definition")]
        self.assertEqual(len(validation), 2)
        code = compile(ast.Module(body=validation, type_ignores=[]), str(launcher), "exec")

        def validate(pretty, plain=None, archived=None):
            name = "ck_secciones_tipo"
            namespace.update({"name": name, "labels": namespace["TARGETS"][name][1],
                              "check": {"pretty": pretty, "plain": plain if plain is not None else pretty},
                              "archived": {name: archived if archived is not None else pretty}})
            exec(code, namespace)
        return namespace["TARGETS"], validate

    def test_secciones_literals_match_revision_0030_and_accept_casted_definitions(self):
        targets, validate = self.literal_validator()
        migration = Path(__file__).parent / "backend/alembic/versions/0028_purga_legacy_fo.py"
        tree = ast.parse(migration.read_text())
        redefine = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                        and node.name == "_redefinir_check_y_funciones")
        ddl = next(node.value for node in ast.walk(redefine)
                   if isinstance(node, ast.Constant) and isinstance(node.value, str)
                   and "ADD CONSTRAINT ck_secciones_tipo" in node.value)
        predicate = ddl[ddl.index("CHECK"):]
        # Reproduce the reported rejection before asserting the exact current domain.
        validate(predicate)
        self.assertEqual(set(targets["ck_secciones_tipo"][1].split(",")),
                         set(re.findall(r"'([^']+)'", predicate)))
        forms = [
            predicate,
            "CHECK (tipo::text = ANY (ARRAY['GENERAL'::character varying, 'FO'::character varying]::text[]))",
            "CHECK (((tipo)::text = ANY ((ARRAY['GENERAL'::text, 'FO'::text])::text[])))",
        ]
        for form in forms:
            with self.subTest(form=form):
                validate(form)

    def test_secciones_rejects_retired_or_unexpected_values_in_each_definition(self):
        _, validate = self.literal_validator()
        valid = "CHECK (tipo::text = ANY (ARRAY['GENERAL'::text, 'FO'::text]))"
        validate(valid)
        for value in ("FO_PAQUETE", "FO_EN_USO", "UNEXPECTED", "text", "character varying"):
            invalid = "CHECK (tipo::text = ANY (ARRAY['GENERAL'::text, '" + value + "'::text]))"
            for position in range(3):
                with self.subTest(value=value, position=position):
                    definitions = [valid, valid, valid]
                    definitions[position] = invalid
                    with self.assertRaisesRegex(SystemExit, "unexpected CHECK literal") as raised:
                        validate(*definitions)
                    self.assertNotIn(value, str(raised.exception))

    def test_schema_extraction_uses_stdout_binary_stdin_and_exact_existing_selection(self):
        launcher = Path(__file__).with_name("t24_metadata_verification.sh")
        body = launcher.read_text().split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
        tree = ast.parse(body)
        # Load only constants and the helper definitions, never main(), imports,
        # artifact readers, PostgreSQL connections, or the sudo launcher.
        definitions = [node for node in tree.body if (
            isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id in {"BIN", "TARGETS"}
                    for target in node.targets)
        ) or (isinstance(node, ast.FunctionDef) and node.name in {"require", "run"})]
        main = next(node for node in tree.body
                    if isinstance(node, ast.FunctionDef) and node.name == "main")
        extraction = [node for node in main.body if isinstance(node, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id in {"tables", "ddl"}
                              for target in node.targets)]
        archive = b"PGDMP\x00\xff\xfe\x80\nsynthetic-binary-archive"
        subprocess = SimpleNamespace(
            run=Mock(return_value=SimpleNamespace(returncode=0, stdout=b"-- synthetic schema\n")),
            PIPE=object(), DEVNULL=object(),
        )
        namespace = {"subprocess": subprocess, "archive": archive}
        module = ast.Module(body=[*definitions, *extraction], type_ignores=[])
        exec(compile(module, str(launcher), "exec"), namespace)

        subprocess.run.assert_called_once()
        invocation = subprocess.run.call_args
        self.assertEqual(invocation.args[0], [
            "/usr/lib/postgresql/18/bin/pg_restore",
            "--file=-", "--schema-only", "--section=pre-data",
            "--no-owner", "--no-privileges", "--schema=public",
            "--table=actas_reportes", "--table=historial_importaciones",
            "--table=movimientos_cabecera", "--table=secciones",
            "--table=seguimientos", "--table=skus",
            "--table=stock_movements", "--table=stock_transfers",
        ])
        self.assertFalse(any(argument in {"-d", "--dbname"} or argument.startswith("--dbname=")
                             for argument in invocation.args[0]))
        self.assertIs(invocation.kwargs["input"], archive)
        self.assertIsInstance(invocation.kwargs["input"], bytes)
        self.assertNotIn("text", invocation.kwargs)
        self.assertNotIn("encoding", invocation.kwargs)
        self.assertIs(invocation.kwargs["stdout"], subprocess.PIPE)
        self.assertIs(invocation.kwargs["stderr"], subprocess.DEVNULL)
        self.assertEqual(namespace["ddl"], "-- synthetic schema\n")


if __name__ == "__main__":
    unittest.main()
