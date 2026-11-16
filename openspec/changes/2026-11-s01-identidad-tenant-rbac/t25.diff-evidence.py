"""Strict T25 contract comparison; no normalization or implicit exceptions.

This receipt proves only the diff criterion. Regression results, reviewer
signoffs and a separate freeze manifest are required before declaring FROZEN.
"""
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
METHODS = frozenset({'get', 'post', 'put', 'patch', 'delete', 'options', 'head', 'trace'})
ALLOWED_OPERATIONS = frozenset({
    ('/api/v1/auth/login', 'post'), ('/api/v1/auth/logout', 'post'),
    ('/api/v1/auth/me', 'get'), ('/api/v1/auth/totp/verify', 'post'),
    ('/api/v1/health', 'get'), ('/api/v1/usuarios', 'get'),
    ('/api/v1/usuarios', 'post'), ('/api/v1/usuarios/{account_id}', 'patch'),
    ('/api/v1/permisos', 'get'), ('/api/v1/permisos/{account_id}', 'put'),
    ('/api/v1/organizacion/auditoria', 'get'),
    ('/api/v1/plataforma/organizaciones', 'get'),
    ('/api/v1/plataforma/organizaciones', 'post'),
    ('/api/v1/plataforma/organizaciones/{organizacion_id}', 'get'),
    ('/api/v1/plataforma/organizaciones/{organizacion_id}/estado', 'patch'),
    ('/api/v1/plataforma/auditoria', 'get'),
})
EXCEPTION_PATHS = frozenset({
    '/api/v1/catalogo/categorias', '/api/v1/catalogo/um',
    '/api/v1/equipos', '/api/v1/fibra',
    '/api/v1/inventario/resumen-general', '/api/v1/inventario/secciones',
    '/api/v1/inventario/secciones/transferibles',
})
VALIDATION_RESPONSE = {
    'description': 'Validation Error',
    'content': {'application/json': {'schema': {'$ref': '#/components/schemas/HTTPValidationError'}}},
}


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n').encode()


def escape(value):
    return str(value).replace('~', '~0').replace('/', '~1')


def walk(before, after, path=''):
    if type(before) is not type(after):
        yield dict(pointer=path, kind='replace', before=before, after=after)
    elif isinstance(before, dict):
        for key in sorted(before.keys() | after.keys()):
            pointer = path + '/' + escape(key)
            if key not in before:
                yield dict(pointer=pointer, kind='add', after=after[key])
            elif key not in after:
                yield dict(pointer=pointer, kind='remove', before=before[key])
            else:
                yield from walk(before[key], after[key], pointer)
    elif before != after:
        # Arrays retain original order and complete old/new values.
        yield dict(pointer=path, kind='replace', before=before, after=after)


def operations(contract):
    return {(path, method) for path, item in contract['paths'].items()
            for method in item if method in METHODS}


def compare(before, after, exception):
    if not (
        exception['decision_id'] == 'D-115'
        and exception['method'] == 'get' and exception['status_code'] == '422'
        and exception['kind'] == 'remove'
        and len(exception['paths']) == 7 and set(exception['paths']) == EXCEPTION_PATHS
        and exception['historical_response'] == VALIDATION_RESPONSE
    ):
        raise ValueError('exception manifest exceeds the explicit seven-operation owner decision')
    new_operations = operations(after) - operations(before)
    new_schemas = set(after['components']['schemas']) - set(before['components']['schemas'])
    reachable = set()

    def references(value):
        if isinstance(value, dict):
            ref = value.get('$ref', '')
            prefix = '#/components/schemas/'
            if ref.startswith(prefix):
                name = ref[len(prefix):]
                if name not in reachable:
                    reachable.add(name)
                    references(after['components']['schemas'][name])
            for child in value.values():
                references(child)
        elif isinstance(value, list):
            for child in value:
                references(child)

    for path, method in sorted(new_operations & ALLOWED_OPERATIONS):
        references(after['paths'][path][method])
    changes = list(walk(before, after))
    exception_pointers = {'/paths/' + escape(path) + '/get/responses/422' for path in EXCEPTION_PATHS}
    for change in changes:
        pointer = change['pointer']
        change['classification'] = 'UNAPPROVED_DIFFERENCE'
        for path, method in sorted(new_operations & ALLOWED_OPERATIONS):
            base = '/paths/' + escape(path)
            method_base = base + '/' + method
            if change['kind'] == 'add' and (
                pointer == method_base or (
                    pointer == base
                    and all(m in METHODS and (path, m) in ALLOWED_OPERATIONS for m in after['paths'][path])
                )
            ):
                change['classification'] = 'AUTHORIZED_PLAN_4_ADDITION'
                change['authority'] = 'plan.md §4; §4.1/D-101 lifecycle; accepted T18/T19 placeholders'
                break
        if (change['kind'] == 'add' and pointer in {
            '/components/schemas/' + escape(name) for name in new_schemas & reachable
        }):
            change['classification'] = 'AUTHORIZED_PLAN_4_SUPPORTING_SCHEMA'
            change['authority'] = 'transitively referenced by authorized plan §4 operations'
        if pointer.startswith('/paths/') and pointer.endswith('/parameters'):
            old = change.get('before', [])
            expected = [p for p in old if not (p.get('in') == 'header' and p.get('name', '').lower() == 'x-actor')]
            if (change['kind'] in {'remove', 'replace'} and expected == change.get('after', [])
                    and len(expected) != len(old)):
                change['classification'] = 'AUTHORIZED_X_ACTOR_PARAMETER_REMOVAL'
                change['authority'] = 'plan.md §§3.9, 4; REQ-AUTHN-008'
        if (pointer in exception_pointers and change['kind'] == 'remove'
                and change['before'] == exception['historical_response']):
            change['classification'] = 'AUTHORIZED_D115_AUTOMATIC_422_REMOVAL'
            change['authority'] = 'D-115 explicit owner decision; plan.md §4; t25.approved-exceptions.json'
        if change['classification'] == 'UNAPPROVED_DIFFERENCE':
            change['reason'] = 'Outside plan §4 additions, X-Actor parameter retirement, or exact D-115 response-removal scope'

    counts = dict(sorted(Counter(c['classification'] for c in changes).items()))
    passed = not counts.get('UNAPPROVED_DIFFERENCE', 0)
    return {
        'status': 'CONTRACT_DIFF_PASS' if passed else 'BLOCKED',
        'acceptance': 'AC-RBAC-011.1_DIFF_PASS' if passed else 'AC-RBAC-011.1_NOT_SATISFIED',
        'freeze_requires': 'passing regressions, required reviewer signoffs and separate recorded freeze decision',
        'baseline_commit': 'c9b74ae200dfcd2964ab8f10fa11d878eef0a9b4',
        'baseline_kind': 'reconstructed from untouched historical application code, not a contemporaneous snapshot',
        'baseline_app_git_tree': 'c46748afc6dc95778ae46eb77f43c614c4333206',
        'baseline_sha256': hashlib.sha256(canonical(before)).hexdigest(),
        'candidate_sha256': hashlib.sha256(canonical(after)).hexdigest(),
        'exception_decision': 'D-115',
        'baseline_operations': len(operations(before)), 'candidate_operations': len(operations(after)),
        'added_operations': [{'path': p, 'method': m} for p, m in sorted(new_operations)],
        'added_schemas': sorted(new_schemas),
        'classification_counts': counts, 'structural_diff_units': len(changes),
        'diff_convention': 'Added/removed objects and changed arrays retained whole; remaining objects recursively diffed at exact JSON pointers. No ignored keys, sorting arrays, renaming components or response normalization.',
        'changes': changes,
    }


def replay(before, changes):
    """Independently check receipt completeness; do not filter any delta."""
    result = deepcopy(before)
    for change in changes:
        parts = [p.replace('~1', '/').replace('~0', '~') for p in change['pointer'].split('/')[1:]]
        parent = result
        for part in parts[:-1]:
            parent = parent[part]
        key = parts[-1]
        if change['kind'] in {'replace', 'remove'} and parent[key] != change['before']:
            raise ValueError('receipt before-value differs: ' + change['pointer'])
        if change['kind'] == 'remove':
            del parent[key]
        else:
            if change['kind'] == 'add' and key in parent:
                raise ValueError('receipt overwrites existing key: ' + change['pointer'])
            parent[key] = deepcopy(change['after'])
    return result


def main():
    before = json.loads((ROOT/'openapi.pre-s01.json').read_bytes())
    after = json.loads((ROOT/'openapi.candidate.json').read_bytes())
    exception_path = ROOT/'t25.approved-exceptions.json'
    report = compare(before, after, json.loads(exception_path.read_bytes()))
    if replay(before, report['changes']) != after:
        raise ValueError('receipt does not reproduce the complete candidate')
    report['exception_manifest_sha256'] = hashlib.sha256(exception_path.read_bytes()).hexdigest()
    output = ROOT/'t25.contract-diff.json'
    if output.exists() and json.loads(output.read_bytes())['status'] == 'BLOCKED':
        archive = ROOT/'t25.contract-diff.blocked.json'
        if not archive.exists():
            with archive.open('xb') as file:
                file.write(output.read_bytes())
    output.write_bytes(canonical(report))
    print(json.dumps({k: v for k, v in report.items() if k not in {'changes', 'added_operations', 'added_schemas'}}, indent=2))
    return 0 if report['status'] == 'CONTRACT_DIFF_PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
