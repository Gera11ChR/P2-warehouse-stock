"""MUD owner-approved OpenAPI freeze against the S06 snapshot."""

import json
import os
import subprocess
import sys

import pytest

from tests.test_openapi_contract_s06 import APPROVED_DIFF_SHA as S06_DIFF_SHA
from tests.test_openapi_contract_s06 import APPROVED_SHA as S06_SHA
from tests.test_openapi_contract_s06 import ARTIFACTS, REPO, _operation_count, _sha256
from tests.test_openapi_contract_s06 import HISTORICAL_SHA256 as S01_S03_SHA256

pytestmark = pytest.mark.critical
ROOT = ARTIFACTS / 'mud/t03'
BASELINE = ARTIFACTS / 's06/t01/openapi.snapshot.json'
APPROVED_SHA = '44e03d3cfd3f89d3016269a3e0e49722ed872f81a8ca4b28ac5b8bb6c6d8735a'
APPROVED_DIFF_SHA = '30192493d58ae9b4af11c742887bb61cb20983b2e337e65e2133684454c41096'
HISTORICAL_SHA256 = {
    **S01_S03_SHA256,
    's06/t01/openapi.export.json': S06_SHA,
    's06/t01/openapi.snapshot.json': S06_SHA,
    's06/t01/t01.approval.json': '1e9e80dde56afdb7dcdd2fec0518062aa5a55258005a0a306589bf6521724588',
    's06/t01/t01.artifacts.sha256': '19fe6e4ab2742669c107f353dceef1cfcd91fbf007fd9f3ecf97bcd411bc9b56',
    's06/t01/t01.contract-diff.json': S06_DIFF_SHA,
}
STOCK_PATH = '/api/v1/metricas/estado-stock'


def test_historical_artifacts_are_unchanged():
    actual = {
        path.relative_to(ARTIFACTS).as_posix(): _sha256(path)
        for season in ('s01', 's02', 's03', 's06')
        for path in (ARTIFACTS / season).rglob('*')
        if path.is_file() and path.suffix != '.pyc' and '__pycache__' not in path.parts
    }
    assert actual == HISTORICAL_SHA256


def test_snapshot_integrity():
    snapshot = ROOT / 'openapi.snapshot.json'
    assert snapshot.read_bytes() == (ROOT / 'openapi.export.json').read_bytes()
    approval = json.loads((ROOT / 't03.approval.json').read_bytes())
    assert _sha256(snapshot) == approval['approved_live_export_sha256'] == APPROVED_SHA
    assert _sha256(BASELINE) == approval['s06_snapshot_sha256'] == S06_SHA
    assert _sha256(ROOT / 't03.contract-diff.json') == APPROVED_DIFF_SHA
    assert approval['owner_gate'] == 1
    assert approval['date'] == '2026-12-18'
    assert approval['approver'] == 'owner'
    assert approval['approved_before_freeze'] is True
    filenames = ('openapi.export.json', 'openapi.snapshot.json', 't03.contract-diff.json', 't03.approval.json')
    manifest = ROOT / 't03.artifacts.sha256'
    assert {path.name for path in ROOT.iterdir()} == {*filenames, manifest.name}
    assert manifest.read_text().splitlines() == [
        f'{_sha256(ROOT / name)}  {(ROOT / name).relative_to(REPO)}' for name in filenames
    ]


def test_approved_diff_reconstructs_live_export(tmp_path):
    output = tmp_path / 'openapi.json'
    env = dict(os.environ, P2_ENV='production', P2_DATABASE_URL='invalid-export-sentinel',
               P2_CONTROL_DATABASE_URL='invalid-export-sentinel')
    result = subprocess.run(
        [sys.executable, '-I', '-B', str(REPO / 'backend/scripts/export_openapi.py'),
         str(REPO / 'backend'), str(output)],
        env=env, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    live_export = output.read_bytes()
    assert live_export == (ROOT / 'openapi.snapshot.json').read_bytes()

    report = json.loads((ROOT / 't03.contract-diff.json').read_bytes())
    approval = json.loads((ROOT / 't03.approval.json').read_bytes())
    assert report['s06_snapshot_sha256'] == S06_SHA
    assert report['mud_candidate_export_sha256'] == APPROVED_SHA
    changes = report['changes']
    assert changes == approval['approved_changes']
    assert [(change['kind'], change.get('method'), change.get('path', change.get('schema'))) for change in changes] == [
        ('operation_changed', 'GET', STOCK_PATH),
        ('schema_changed', None, 'EstadoStockOut'),
        ('schema_added', None, 'EstadoStockAlertaOut'),
    ]
    assert report['existing_path_objects_changed'] == [STOCK_PATH]
    assert report['reconstructs_entire_export'] is True

    expected = json.loads(BASELINE.read_bytes())
    paths = expected['paths']
    schemas = expected['components']['schemas']
    assert (_operation_count(expected), len(paths), len(schemas)) == (81, 62, 105)

    operation, schema_change, schema_addition = changes
    assert paths[STOCK_PATH]['get'] == operation['previous_operation']
    paths[STOCK_PATH]['get'] = operation['operation']
    assert schemas['EstadoStockOut'] == schema_change['previous_definition']
    schemas['EstadoStockOut'] = schema_change['definition']
    assert 'EstadoStockAlertaOut' not in schemas
    schemas['EstadoStockAlertaOut'] = schema_addition['definition']

    reconstructed = json.dumps(expected, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n'
    assert reconstructed.encode('utf-8') == live_export
    assert (_operation_count(expected), len(paths), len(schemas)) == (81, 62, 106)
    assert report['counts'] == {
        'operations': {'before': 81, 'after': 81, 'added': 0, 'removed': 0, 'existing_changed': 1},
        'paths': {'before': 62, 'after': 62, 'added': 0, 'removed': 0},
        'schemas': {'before': 105, 'after': 106, 'added': 1, 'removed': 0, 'existing_changed': 1},
    }
