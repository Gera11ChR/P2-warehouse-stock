"""S06 owner-approved OpenAPI freeze against the S03 snapshot."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tests.test_openapi_contract_s03 import HISTORICAL_SHA256 as S01_S02_SHA256
from tests.test_openapi_contract_s03 import METHODS

pytestmark = pytest.mark.critical
REPO = Path(__file__).resolve().parents[2]
ARTIFACTS = REPO / 'hashrelation'
ROOT = ARTIFACTS / 's06/t01'
BASELINE = ARTIFACTS / 's03/t05/openapi.snapshot.json'
S03_SHA = '4ce1c88e70a49d508259618927def33fcac785e9f1addfd8014368d22db2700e'
APPROVED_SHA = 'a8ddca5104bff12eb56cd2d1762c20747107ba0306374fd408c35a271122b567'
APPROVED_DIFF_SHA = '1467fcc063562500364e413c877cc40750b782b280da76b0ac4f40301765fb89'
HISTORICAL_SHA256 = {
    **S01_S02_SHA256,
    's03/t05/openapi.export.json': S03_SHA,
    's03/t05/openapi.snapshot.json': S03_SHA,
    's03/t05/t05.approval.json': 'dd82c8dbccbbdacb96c37d4a03838fd4a29f3663693fd836888ec0001a0e54a9',
    's03/t05/t05.artifacts.sha256': 'abd285e29bf50e51ff8bda6297d81cfe9a9689fc173170a95e88472d307cebcb',
    's03/t05/t05.contract-diff.json': '9ce16ffd246c5b53f3592abe96f9bd96940842c22f7a5c8e7c9ae452e77ffc2e',
}
ADDED_PATHS = [
    '/api/v1/metricas/cobertura',
    '/api/v1/metricas/estado-stock',
    '/api/v1/metricas/valor-categoria',
]
ADDED_SCHEMAS = [
    'CoberturaItemOut', 'CoberturaOut', 'EstadoStockItemOut', 'EstadoStockOut',
    'ValorCategoriaItemOut', 'ValorCategoriaOut',
]


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _operation_count(spec):
    return sum(method in METHODS for item in spec['paths'].values() for method in item)


def test_historical_artifacts_are_unchanged():
    actual = {
        path.relative_to(ARTIFACTS).as_posix(): _sha256(path)
        for season in ('s01', 's02', 's03')
        for path in (ARTIFACTS / season).rglob('*')
        if path.is_file() and path.suffix != '.pyc' and '__pycache__' not in path.parts
    }
    assert actual == HISTORICAL_SHA256


def test_snapshot_integrity():
    snapshot = ROOT / 'openapi.snapshot.json'
    assert snapshot.read_bytes() == (ROOT / 'openapi.export.json').read_bytes()
    approval = json.loads((ROOT / 't01.approval.json').read_bytes())
    assert _sha256(snapshot) == approval['approved_live_export_sha256'] == APPROVED_SHA
    assert _sha256(BASELINE) == approval['s03_snapshot_sha256'] == S03_SHA
    assert _sha256(ROOT / 't01.contract-diff.json') == APPROVED_DIFF_SHA
    assert approval['owner_gate'] == 1
    assert approval['date'] == '2026-12-15'
    assert approval['approver'] == 'owner'
    assert approval['approved_before_freeze'] is True
    filenames = ('openapi.export.json', 'openapi.snapshot.json', 't01.contract-diff.json', 't01.approval.json')
    manifest = ROOT / 't01.artifacts.sha256'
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
    live = json.loads(live_export)

    report = json.loads((ROOT / 't01.contract-diff.json').read_bytes())
    approval = json.loads((ROOT / 't01.approval.json').read_bytes())
    assert report['s03_snapshot_sha256'] == S03_SHA
    assert report['s06_candidate_export_sha256'] == APPROVED_SHA
    changes = report['changes']
    assert changes == approval['approved_changes']
    assert [(change['kind'], change.get('method'), change.get('path', change.get('schema'))) for change in changes] == [
        *(('operation_added', 'GET', path) for path in ADDED_PATHS),
        *(('schema_added', None, name) for name in ADDED_SCHEMAS),
    ]

    expected = json.loads(BASELINE.read_bytes())
    assert (_operation_count(expected), len(expected['paths']), len(expected['components']['schemas'])) == (78, 59, 99)
    for change in changes:
        if change['kind'] == 'operation_added':
            path = change['path']
            assert path not in expected['paths']
            expected['paths'][path] = {change['method'].lower(): change['operation']}
        else:
            name = change['schema']
            schemas = expected['components']['schemas']
            assert name not in schemas
            schemas[name] = change['definition']

    assert live == expected
    assert (_operation_count(live), len(live['paths']), len(live['components']['schemas'])) == (81, 62, 105)
    assert report['counts'] == {
        'operations': {'before': 78, 'after': 81, 'added': 3, 'removed': 0, 'existing_changed': 0},
        'schemas': {'before': 99, 'after': 105, 'added': 6, 'removed': 0, 'existing_changed': 0},
        'paths': {'before': 59, 'after': 62, 'added': 3, 'removed': 0},
    }
