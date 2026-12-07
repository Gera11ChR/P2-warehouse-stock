"""S02 frozen contract and the exact D-158 approved delta; no app bootstrap."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

pytestmark = pytest.mark.critical
REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / 'hashrelation/s02/t09'
BASELINE = REPO / 'hashrelation/s01/t25/openapi.snapshot.json'
APPROVED_SHA = '926d7d563395b31f7a8b42a3a6c5e56dbb6ba47bb9fb7b0d66edd0f5731b7eee'
S01_SHA = '5759afb416ca6ed52be5bfb0561521db0d2cb4a83a4406420ad66313a858e141'
METHODS = {'get', 'post', 'put', 'patch', 'delete', 'options', 'head', 'trace'}
STOCK_SCHEMAS = ['SeccionStockOut', 'InventarioEquipoOut', 'FibraStockOut', 'FibraMaterialOut']
ROUTES = [
    ('get', '/api/v1/notificaciones', 'listar_notificaciones', 'Listar Notificaciones', 'NotificacionesOut'),
    ('post', '/api/v1/notificaciones/{notificacion_id}/leida', 'marcar_leida', 'Marcar Leida', 'NotificacionOut'),
    ('delete', '/api/v1/notificaciones/{notificacion_id}', 'eliminar_notificacion', 'Eliminar Notificacion', None),
]


def _response(name, description='Successful Response'):
    return {'description': description, 'content': {
        'application/json': {'schema': {'$ref': '#/components/schemas/' + name}}}}


def _operations(spec):
    return {(method, path): value for path, item in spec['paths'].items()
            for method, value in item.items() if method in METHODS}


def _classify(before, after):
    """Reconstruct every permitted addition, then require whole-document equality."""
    expected = deepcopy(before)
    changes = []
    for method, path, function, summary, response in ROUTES:
        operation = {
            'operationId': function
                           + path.replace('/', '_').replace('{', '_').replace('}', '_')
                           + '_' + method,
            'summary': summary, 'tags': ['notificaciones'],
            'responses': {'204': {'description': 'Successful Response'}} if response is None
                         else {'200': _response(response)},
        }
        if method != 'get':
            operation['parameters'] = [{
                'in': 'path', 'name': 'notificacion_id', 'required': True,
                'schema': {'title': 'Notificacion Id', 'type': 'string'},
            }]
            operation['responses']['422'] = _response('HTTPValidationError', 'Validation Error')
        expected['paths'][path] = {method: operation}
        changes.append({'kind': 'operation_added', 'method': method.upper(),
                        'path': path, 'operation': operation})

    schemas = {
        'NotificacionOut': {
            'type': 'object', 'title': 'NotificacionOut', 'additionalProperties': False,
            'required': ['id', 'tipo', 'origen', 'descripcion', 'cancelada', 'emitida_en', 'leida'],
            'properties': {
                'id': {'title': 'Id', 'type': 'string'},
                'tipo': {'title': 'Tipo', 'type': 'string', 'enum': ['STOCK_CRITICO', 'TRANSFERENCIA']},
                'origen': {'title': 'Origen', 'type': 'string'},
                'descripcion': {'title': 'Descripcion', 'anyOf': [{'type': 'string'}, {'type': 'null'}]},
                'cancelada': {'title': 'Cancelada', 'type': 'boolean'},
                'emitida_en': {'title': 'Emitida En', 'type': 'string', 'format': 'date-time'},
                'leida': {'title': 'Leida', 'type': 'boolean'},
            },
        },
        'NotificacionesOut': {
            'type': 'object', 'title': 'NotificacionesOut', 'additionalProperties': False,
            'required': ['total', 'items'],
            'properties': {
                'total': {'title': 'Total', 'type': 'integer'},
                'items': {'title': 'Items', 'type': 'array',
                          'items': {'$ref': '#/components/schemas/NotificacionOut'}},
            },
        },
    }
    for name, schema in schemas.items():
        expected['components']['schemas'][name] = schema
        changes.append({'kind': 'schema_added', 'schema': name, 'definition': schema})
    field = {'title': 'Estado Stock', 'type': 'string',
             'enum': ['CRITICO', 'BAJO', 'OPTIMO', 'SIN_MINIMO']}
    for name in STOCK_SCHEMAS:
        schema = expected['components']['schemas'][name]
        assert 'estado_stock' not in schema['properties']
        schema['properties']['estado_stock'] = deepcopy(field)
        schema['required'].insert(schema['required'].index('alerta_stock') + 1, 'estado_stock')
        changes.append({'kind': 'required_property_added', 'schema': name,
                        'property': 'estado_stock', 'definition': deepcopy(field)})
    assert after == expected
    old_ops, new_ops = _operations(before), _operations(after)
    assert len(old_ops) == 74 and len(new_ops) == 77
    assert all(new_ops[key] == value for key, value in old_ops.items())
    assert (len(before['paths']), len(after['paths'])) == (54, 57)
    assert (len(before['components']['schemas']), len(after['components']['schemas'])) == (94, 96)
    assert not before['paths'].keys() - after['paths'].keys()
    assert not before['components']['schemas'].keys() - after['components']['schemas'].keys()
    return changes


def test_AC_RBAC_011_1_real_offline_export_matches_candidate(tmp_path):
    output = tmp_path / 'openapi.json'
    env = dict(os.environ, P2_ENV='production', P2_DATABASE_URL='invalid-export-sentinel',
               P2_CONTROL_DATABASE_URL='invalid-export-sentinel')
    result = subprocess.run(
        [sys.executable, '-I', '-B', str(REPO / 'backend/scripts/export_openapi.py'),
         str(REPO / 'backend'), str(output)],
        env=env, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert output.read_bytes() == (ROOT / 'openapi.snapshot.json').read_bytes()


def test_snapshot_integrity():
    snapshot = (ROOT / 'openapi.snapshot.json').read_bytes()
    assert snapshot == (ROOT / 'openapi.export.json').read_bytes()
    approval = json.loads((ROOT / 't09.approval.json').read_bytes())
    assert hashlib.sha256(snapshot).hexdigest() == approval['approved_live_export_sha256'] == APPROVED_SHA
    assert hashlib.sha256(BASELINE.read_bytes()).hexdigest() == approval['s01_snapshot_sha256'] == S01_SHA
    assert approval['decision_id'] == 'D-158'
    assert approval['date'] == '2026-12-04'
    assert approval['approver'] == 'owner (relayed by Pi)'
    assert approval['approved_before_freeze'] is True
    lines = (ROOT / 't09.artifacts.sha256').read_text().splitlines()
    manifest = dict(line.split('  ', 1)[::-1] for line in lines)
    assert len(lines) == len(manifest) == 4
    assert set(manifest) == {str((ROOT / name).relative_to(REPO)) for name in (
        'openapi.export.json', 'openapi.snapshot.json', 't09.contract-diff.json', 't09.approval.json')}
    for path, digest in manifest.items():
        assert hashlib.sha256((REPO / path).read_bytes()).hexdigest() == digest


def test_approved_classification():
    before = json.loads(BASELINE.read_bytes())
    after = json.loads((ROOT / 'openapi.snapshot.json').read_bytes())
    changes = _classify(before, after)
    report = json.loads((ROOT / 't09.contract-diff.json').read_bytes())
    approval = json.loads((ROOT / 't09.approval.json').read_bytes())
    assert len(changes) == 9
    assert changes == report['changes'] == approval['approved_changes']
    assert report['s01_snapshot_sha256'] == S01_SHA
    assert report['s02_snapshot_sha256'] == APPROVED_SHA
    assert report['counts'] == {
        'operations': {'before': 74, 'after': 77, 'added': 3, 'removed': 0, 'existing_changed': 0},
        'schemas': {'before': 94, 'after': 96, 'added': 2, 'removed': 0, 'existing_changed': 4},
        'paths': {'before': 54, 'after': 57, 'added': 3, 'removed': 0},
        'structural_changes': 9,
    }


@pytest.mark.parametrize('case', ['extra_operation', 'extra_property', 'existing_operation'])
def test_unapproved_changes_are_rejected(case):
    before = json.loads(BASELINE.read_bytes())
    after = json.loads((ROOT / 'openapi.snapshot.json').read_bytes())
    if case == 'extra_operation':
        after['paths']['/api/v1/notificaciones']['put'] = deepcopy(
            after['paths']['/api/v1/notificaciones']['get'])
    elif case == 'extra_property':
        after['components']['schemas']['NotificacionOut']['properties']['extra'] = {'type': 'string'}
    else:
        method, path = next(iter(_operations(before)))
        after['paths'][path][method]['summary'] = 'unapproved'
    with pytest.raises(AssertionError):
        _classify(before, after)
