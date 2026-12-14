"""S03 owner-approved OpenAPI freeze against its immediate S02 predecessor."""

import hashlib
import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.critical
REPO = Path(__file__).resolve().parents[2]
ARTIFACTS = REPO / 'hashrelation'
ROOT = ARTIFACTS / 's03/t05'
BASELINE = ARTIFACTS / 's02/t09/openapi.snapshot.json'
S02_SHA = '926d7d563395b31f7a8b42a3a6c5e56dbb6ba47bb9fb7b0d66edd0f5731b7eee'
APPROVED_SHA = '4ce1c88e70a49d508259618927def33fcac785e9f1addfd8014368d22db2700e'
HISTORICAL_SHA256 = {
    's01/t25/openapi.candidate.json': '5759afb416ca6ed52be5bfb0561521db0d2cb4a83a4406420ad66313a858e141',
    's01/t25/openapi.pre-s01.json': '77166fafab03b8f23000124136727f61e42bcba76929258f39674e1736e98111',
    's01/t25/openapi.snapshot.json': '5759afb416ca6ed52be5bfb0561521db0d2cb4a83a4406420ad66313a858e141',
    's01/t25/t25.approved-exceptions.json': 'cad3f23ad9babfd5847cb73ace9bfcc5ed57d15f37fee9265ea5dc746a12f189',
    's01/t25/t25.artifacts.pre-completion.sha256': '5383d355f852eb1ad1fdf2d2c294b519a875aee0657c723c4aae4d6f7aa1c83e',
    's01/t25/t25.artifacts.sha256': '3f9ad5df3865711b1fe128e6333acf73e55166356002a868df0c3c78d6b27929',
    's01/t25/t25.contract-diff.blocked.json': 'ee3af9b5192237969b29d4191968fc723a492699c66a8e2c2b5df94516bd4fb1',
    's01/t25/t25.contract-diff.json': '50e398b46c2e502d7ff74e88a6b34c9462eacc350af5493012ecdc8cacfd88ba',
    's01/t25/t25.contract-review.md': 'cb00db21edd20d8a741220ecdf22f5b5b048cc7240baf3e9bf5eca6c972237c3',
    's01/t25/t25.coverage.json': 'fc97734cc9a95b5bdacf9598991a778787426b1261c280d0399039023fc5f39f',
    's01/t25/t25.diff-evidence.py': 'cb82426a479ab6f8836f35ff3e1880d0d6861e6a8184855f69e7feed616fd917',
    's01/t25/t25.freeze.json': '3572fb43fb7bf07c1f2319c951ff2df9f8e4fccef99f42b30577a76964068804',
    's01/t25/t25.regression-evidence.sha256.json': '9da1071a11a7dd6e20f538672e2f90254d487f95c69f4ba33968c770607c0ad9',
    's01/t25/t25.regression-results.json': '329336903a44231cc777a177e084b52dd763a28da2810cacc90cdbca28206de4',
    's01/t25/t25.reviewer-signoffs.json': 'c3aec960cc1142e1adca7711a35596303cd747a6aecbe456bc536a9fe71a5a98',
    's01/t25/t25.validation-results.interrupted.json': '4b91fb18153b4404e2cc794611ceccdb6d0afe5aab62c18897860da744964ce9',
    's01/t25/t25.validation-results.json': '0786a610944177dfc1b2e59535fee1bc07414265e4185238ed065d9fd656e28f',
    's02/t09/openapi.export.json': S02_SHA,
    's02/t09/openapi.snapshot.json': S02_SHA,
    's02/t09/t09.approval.json': 'fcc4190ad16408619c8161ceecbf14f6a7888422f122bd9abb62d62121fa0f39',
    's02/t09/t09.artifacts.sha256': '360cafa7ed24b6eb3eb7606879db53e6b9610f36812fefc1cf1543acd0d79c0b',
    's02/t09/t09.contract-diff.json': 'bab9a38ae671932b9b1bc68025ca3df1b28137648f2abbe78f0f67b60081f383',
}
METHODS = {'get', 'post', 'put', 'patch', 'delete', 'options', 'head', 'trace'}
UNIT_PATH = '/api/v1/equipos/{equipo_id}'
CONSUMOS = UNIT_PATH + '/consumos'
FOLIOS = UNIT_PATH + '/folios'
SEGUIMIENTOS = UNIT_PATH + '/seguimientos'
SEGUIMIENTO = SEGUIMIENTOS + '/{seguimiento_id}'
ADDED_OPERATIONS = [('POST', CONSUMOS), ('GET', FOLIOS), ('GET', FOLIOS + '/{folio_num}')]
REMOVED_OPERATIONS = [('POST', SEGUIMIENTOS), ('POST', SEGUIMIENTO + '/agregar-todo')]
ADDED_SCHEMAS = [
    'ConsumoDirectoCreate', 'ConsumoDirectoItem', 'ConsumoDirectoOut',
    'FolioActividadOut', 'FolioDetalleOut', 'FolioMaterialOut', 'FolioResumenOut',
]
REMOVED_SCHEMAS = ['AgregarTodoOut', 'AgregarTodoRequest', 'SeguimientoCreate', 'SeguimientoItemIn']


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _operations(spec):
    return {(method.upper(), path) for path, item in spec['paths'].items() for method in item if method in METHODS}


def test_historical_artifacts_are_unchanged():
    actual = {
        path.relative_to(ARTIFACTS).as_posix(): _sha256(path)
        for season in ('s01', 's02')
        for path in (ARTIFACTS / season).rglob('*')
        if path.is_file() and path.suffix != '.pyc' and '__pycache__' not in path.parts
    }
    assert actual == HISTORICAL_SHA256


def test_snapshot_integrity():
    snapshot = ROOT / 'openapi.snapshot.json'
    assert snapshot.read_bytes() == (ROOT / 'openapi.export.json').read_bytes()
    approval = json.loads((ROOT / 't05.approval.json').read_bytes())
    assert _sha256(snapshot) == approval['approved_live_export_sha256'] == APPROVED_SHA
    assert _sha256(BASELINE) == approval['s02_snapshot_sha256'] == S02_SHA
    assert approval['owner_gate'] == 2
    assert approval['date'] == '2026-12-08'
    assert approval['approver'] == 'owner'
    assert approval['approved_before_freeze'] is True
    filenames = ('openapi.export.json', 'openapi.snapshot.json', 't05.contract-diff.json', 't05.approval.json')
    manifest = ROOT / 't05.artifacts.sha256'
    assert {path.name for path in ROOT.iterdir()} == {*filenames, manifest.name}
    assert manifest.read_text().splitlines() == [
        f'{_sha256(ROOT / name)}  {(ROOT / name).relative_to(REPO)}' for name in filenames
    ]


def test_no_retired_or_reversal_routes():
    spec = json.loads((ROOT / 'openapi.snapshot.json').read_bytes())
    consumption_resources = {'consumo', 'consumos', 'seguimientos', 'folios'}
    consumption_operations = {
        (method, path) for method, path in _operations(spec)
        if consumption_resources.intersection(path.split('/'))
    }
    assert consumption_operations == {
        *ADDED_OPERATIONS,
        ('GET', SEGUIMIENTOS),
        ('GET', SEGUIMIENTO),
        ('POST', SEGUIMIENTO + '/cerrar'),
        ('GET', '/api/v1/reportes/consumo'),
    }
