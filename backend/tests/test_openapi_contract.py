"""AC-RBAC-011.1: exact historical diff and bounded D-115 exception.

Runs with --noconftest as well: no database/app bootstrap required.
"""
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

pytestmark = pytest.mark.critical
REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / 'openspec/changes/2026-11-s01-identidad-tenant-rbac'
SPEC = importlib.util.spec_from_file_location('s01_contract_diff', ROOT / 't25.diff-evidence.py')
assert SPEC is not None and SPEC.loader is not None
DIFF = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DIFF)
BEFORE = json.loads((ROOT / 'openapi.pre-s01.json').read_bytes())
AFTER = json.loads((ROOT / 'openapi.candidate.json').read_bytes())
EXCEPTION = json.loads((ROOT / 't25.approved-exceptions.json').read_bytes())
EXPECTED_COUNTS = {
    'AUTHORIZED_PLAN_4_ADDITION': 14,
    'AUTHORIZED_PLAN_4_SUPPORTING_SCHEMA': 22,
    'AUTHORIZED_X_ACTOR_PARAMETER_REMOVAL': 58,
    'AUTHORIZED_D115_AUTOMATIC_422_REMOVAL': 7,
}


def test_AC_RBAC_011_1_complete_contract_diff():
    report = DIFF.compare(BEFORE, AFTER, EXCEPTION)
    assert report['status'] == 'CONTRACT_DIFF_PASS'
    assert report['classification_counts'] == EXPECTED_COUNTS
    assert report['structural_diff_units'] == 101
    assert (report['baseline_operations'], report['candidate_operations']) == (58, 74)
    assert (len(report['added_operations']), len(report['added_schemas'])) == (16, 22)
    assert report['baseline_sha256'] == '77166fafab03b8f23000124136727f61e42bcba76929258f39674e1736e98111'
    assert report['candidate_sha256'] == '5759afb416ca6ed52be5bfb0561521db0d2cb4a83a4406420ad66313a858e141'
    assert DIFF.replay(BEFORE, report['changes']) == AFTER
    retained = json.loads((ROOT / 't25.contract-diff.json').read_bytes())
    assert retained['exception_manifest_sha256'] == hashlib.sha256((ROOT / 't25.approved-exceptions.json').read_bytes()).hexdigest()
    assert {k: v for k, v in retained.items() if k != 'exception_manifest_sha256'} == report
    assert all(AFTER['components']['schemas'][k] == v for k, v in BEFORE['components']['schemas'].items())
    frozen = ROOT / 'openapi.snapshot.json'
    if frozen.exists():
        assert frozen.read_bytes() == (ROOT / 'openapi.candidate.json').read_bytes()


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
    assert output.read_bytes() == (ROOT / 'openapi.candidate.json').read_bytes()


@pytest.mark.parametrize('path', sorted(DIFF.EXCEPTION_PATHS))
def test_only_exact_approved_response_is_removed(path):
    old, new = BEFORE['paths'][path]['get'], AFTER['paths'][path]['get']
    assert old['responses']['422'] == DIFF.VALIDATION_RESPONSE
    assert '422' not in new['responses']
    assert old['operationId'] == new['operationId']
    assert old['responses']['200'] == new['responses']['200']
    assert 'requestBody' not in new and not new.get('parameters')
    changed = deepcopy(AFTER)
    changed['paths'][path]['get']['responses']['200']['description'] = 'unapproved change'
    assert DIFF.compare(BEFORE, changed, EXCEPTION)['status'] == 'BLOCKED'


def test_eighth_response_removal_is_rejected():
    changed = deepcopy(AFTER)
    del changed['paths']['/api/v1/catalogo']['get']['responses']['422']
    assert DIFF.compare(BEFORE, changed, EXCEPTION)['classification_counts']['UNAPPROVED_DIFFERENCE'] == 1


@pytest.mark.parametrize('case', ['other_method', 'different_historical_response'])
def test_exception_does_not_cover_other_method_or_response(case):
    old, new = deepcopy(BEFORE), deepcopy(AFTER)
    if case == 'other_method':
        del new['paths']['/api/v1/catalogo/categorias']['post']['responses']['422']
    else:
        old['paths']['/api/v1/fibra']['get']['responses']['422']['description'] = 'not approved'
    assert DIFF.compare(old, new, EXCEPTION)['status'] == 'BLOCKED'


@pytest.mark.parametrize('case', ['schema', 'success_response'])
def test_existing_contract_drift_is_rejected(case):
    new = deepcopy(AFTER)
    if case == 'schema':
        new['components']['schemas']['HTTPValidationError']['description'] = 'unapproved change'
    else:
        new['paths']['/api/v1/catalogo']['get']['responses']['200']['description'] = 'unapproved change'
    assert DIFF.compare(BEFORE, new, EXCEPTION)['status'] == 'BLOCKED'


def test_other_parameter_changes_are_not_hidden_by_header_removal():
    new = deepcopy(AFTER)
    new['paths']['/api/v1/catalogo']['get']['parameters'][0]['description'] = 'unapproved change'
    assert DIFF.compare(BEFORE, new, EXCEPTION)['status'] == 'BLOCKED'


def test_exception_manifest_cannot_expand():
    exception = deepcopy(EXCEPTION)
    exception['paths'].append('/api/v1/catalogo')
    with pytest.raises(ValueError, match='seven-operation'):
        DIFF.compare(BEFORE, AFTER, exception)


@pytest.mark.parametrize('case', ['endpoint', 'unreferenced_schema'])
def test_unplanned_additions_are_rejected(case):
    new = deepcopy(AFTER)
    if case == 'endpoint':
        new['paths']['/api/v1/unapproved'] = deepcopy(new['paths']['/api/v1/health'])
    else:
        new['components']['schemas']['UnapprovedSchema'] = {'type': 'string'}
    assert DIFF.compare(BEFORE, new, EXCEPTION)['status'] == 'BLOCKED'
