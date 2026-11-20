"""T26: real restricted runtime account administration and direct-SQL bypass denial.

All databases are disposable T18 fixtures. No production connection, actor mapping
or inferred Unit assignment. Existing negative bootstrap-grant tests stay intact.
"""
import json
import secrets
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
from typing import Any, AsyncIterator
from uuid import uuid4

import psycopg
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.auth.account_capability import COOKIE_NAME, issue_capability
from app.auth.permissions import Permission
from app.auth.tokens import hash_opaque_token
from app.control.engine import get_control_session
from app.main import app
from app.provisioning.cli import init_control
from tests.test_users_permissions_t18 import (
    entorno_t18, cliente, _elevated_headers, _new_oa, _new_account,
)


@pytest.fixture
async def restricted(entorno_t18: dict[str, Any], cliente: Any) -> AsyncIterator[Any]:
    assert entorno_t18['sock'].startswith('/tmp/opencode/')
    init_control(admin_url=entorno_t18['admin_url'], control_url=entorno_t18['control_url'])
    runtime_url = entorno_t18['control_url'].replace('p2admin@', 'dms_control_rt@')
    engine = create_async_engine(runtime_url, hide_parameters=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def runtime_control():
        async with factory() as session:
            yield session

    previous = app.dependency_overrides[get_control_session]
    app.dependency_overrides[get_control_session] = runtime_control
    try:
        yield cliente
    finally:
        app.dependency_overrides[get_control_session] = previous
        await engine.dispose()


def runtime_conn(env: dict[str, Any]) -> psycopg.Connection:
    return psycopg.connect(env['control_native_url'].replace('p2admin@', 'dms_control_rt@'), autocommit=True)


def capability(client: Any) -> str:
    raw = client.cookies.get(COOKIE_NAME)
    assert raw
    cookie: SimpleCookie = SimpleCookie()
    cookie.load('cap=' + raw)
    return cookie['cap'].value


def create_payload() -> dict[str, Any]:
    return {'login': 'runtime.tc.' + uuid4().hex[:10], 'display_name': 'Runtime TC',
            'role': 'TC', 'password': secrets.token_urlsafe(32), 'unit_ids': []}


def sql_payload() -> dict[str, Any]:
    from app.auth.passwords import hash_password
    payload = create_payload()
    payload['password_hash'] = hash_password(payload.pop('password'))
    return payload


async def test_real_runtime_create_edit_permissions_and_deactivate(restricted: Any, entorno_t18: dict[str, Any]) -> None:
    login = _new_oa(entorno_t18, 'runtime')
    headers = await _elevated_headers(restricted, login)
    response = await restricted.post('/api/v1/usuarios', headers=headers, json=create_payload())
    assert response.status_code == 201
    account = response.json()
    account_id = account['id']
    assert account['role'] == 'TC' and account['units'] == []
    edited = await restricted.patch('/api/v1/usuarios/' + account_id, headers=headers,
                                    json={'display_name': 'Edited runtime TC', 'role': 'SZ'})
    assert edited.status_code == 200
    assert edited.json()['id'] == account_id and edited.json()['display_name'] == 'Edited runtime TC'
    permissions = await restricted.put('/api/v1/permisos/' + account_id, headers=headers,
                                       json={'permissions': [Permission.INV_GENERAL_VER]})
    assert permissions.status_code == 200
    assert permissions.json()['grants'] == [Permission.INV_GENERAL_VER]
    deactivated = await restricted.patch('/api/v1/usuarios/' + account_id, headers=headers, json={'active': False})
    assert deactivated.status_code == 200 and deactivated.json()['active'] is False
    with runtime_conn(entorno_t18) as conn:
        assert conn.execute('SELECT current_user').fetchone() == ('dms_control_rt',)
        events = conn.execute("SELECT event, actor, details FROM public.security_audit WHERE target=%s ORDER BY id",
                              (account_id,)).fetchall()
        assert [r[0] for r in events] == ['identity', 'identity', 'permission', 'identity']
        assert all(r[1] == login for r in events)
        assert all('password' not in json.dumps(r[2]).lower() for r in events)
        for statement in ('INSERT INTO public.accounts(login,display_name,role) VALUES(\'x\',\'x\',\'PA\')',
                          'UPDATE public.accounts SET active=false', 'DELETE FROM public.accounts',
                          'DELETE FROM public.account_permissions', 'SELECT * FROM public.account_admin_key',
                          'UPDATE public.security_audit SET actor=\'forged\''):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(statement)


async def test_http_rejects_pa_self_cross_org_and_unapproved_permissions(restricted: Any, entorno_t18: dict[str, Any]) -> None:
    login = _new_oa(entorno_t18, 'runtime-denials')
    headers = await _elevated_headers(restricted, login)
    pa = create_payload(); pa['role'] = 'PA'
    assert (await restricted.post('/api/v1/usuarios', headers=headers, json=pa)).status_code == 403
    me = await restricted.get('/api/v1/auth/me')
    headers['X-CSRF-Token'] = me.json()['csrf_token']
    assert (await restricted.patch('/api/v1/usuarios/' + me.json()['account']['id'],
                                   headers=headers, json={'active': False})).status_code == 403
    with psycopg.connect(entorno_t18['control_native_url']) as conn:
        row = conn.execute("SELECT id::text FROM accounts WHERE organization_id=%s LIMIT 1",
                           (entorno_t18['org_b'],)).fetchone()
        assert row is not None
        foreign = row[0]
    assert (await restricted.patch('/api/v1/usuarios/' + foreign, headers=headers,
                                   json={'display_name': 'forged'})).status_code == 403
    _, target = _new_account(entorno_t18, role='TC', suffix='runtime-perms')
    assert (await restricted.put('/api/v1/permisos/' + target, headers=headers,
                                 json={'permissions': [Permission.PLATAFORMA_ADMIN]})).status_code == 403


@pytest.mark.parametrize('proof', [None, '', 'forged', '{}.' + '0'*64])
async def test_direct_sql_requires_unforgeable_mfa_capability(restricted: Any, entorno_t18: dict[str, Any], proof: str | None) -> None:
    with runtime_conn(entorno_t18) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT public.manage_organization_account(%s,'create',%s::jsonb)",
                         (proof, json.dumps({'login': 'forged', 'role': 'TC'})))


async def test_forged_session_and_elevation_do_not_authorize_direct_sql(restricted: Any, entorno_t18: dict[str, Any]) -> None:
    with psycopg.connect(entorno_t18['control_native_url']) as owner:
        row = owner.execute("SELECT id FROM accounts WHERE login='oa.t18'").fetchone()
        assert row is not None
        actor = row[0]
    raw = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    with runtime_conn(entorno_t18) as conn:
        conn.execute("INSERT INTO public.sessions(token_hash,account_id,csrf_hash,persistent,created_at,last_seen_at,expires_at) "
                     "VALUES(%s,%s,%s,false,%s,%s,%s)",
                     (hash_opaque_token(raw), actor, hash_opaque_token(raw), now, now, now+timedelta(minutes=10)))
        conn.execute('UPDATE public.sessions SET elevated_until=%s WHERE token_hash=%s',
                     (now+timedelta(minutes=5), hash_opaque_token(raw)))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT public.manage_organization_account(NULL,'create',%s::jsonb)",
                         (json.dumps({'login': 'forged', 'role': 'OA'}),))
        forged_body = json.dumps({'v': 1, 'a': str(actor), 'o': entorno_t18['org_a'],
            's': hash_opaque_token(raw), 'e': int((now+timedelta(minutes=4)).timestamp())},
            sort_keys=True, separators=(',', ':'))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT public.manage_organization_account(%s,'create',%s::jsonb)",
                         (forged_body+'.'+'0'*64, json.dumps(sql_payload())))


async def test_valid_capability_cannot_target_other_org_or_change_protected_fields(restricted: Any, entorno_t18: dict[str, Any]) -> None:
    login = _new_oa(entorno_t18, 'runtime-direct')
    await _elevated_headers(restricted, login)
    cap = capability(restricted)
    with psycopg.connect(entorno_t18['control_native_url']) as owner:
        row = owner.execute('SELECT id FROM accounts WHERE organization_id=%s LIMIT 1',
                            (entorno_t18['org_b'],)).fetchone()
        assert row is not None
        foreign = str(row[0])
        row = owner.execute('SELECT id FROM accounts WHERE login=%s', (login,)).fetchone()
        assert row is not None
        actor = str(row[0])
    payloads = [('update', {'account_id': foreign, 'display_name': 'forged'}),
                ('update', {'account_id': actor, 'active': False}),
                ('create', {'role': 'PA', 'login': 'forged', 'display_name': 'x', 'password_hash': '$argon2id$forged'}),
                ('create', {'organization_id': entorno_t18['org_b'], 'role': 'TC'}),
                ('update', {'account_id': foreign, 'organization_id': entorno_t18['org_a']}),
                ('permissions', {'account_id': foreign, 'permissions': []})]
    with runtime_conn(entorno_t18) as conn:
        for operation, payload in payloads:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute('SELECT public.manage_organization_account(%s,%s,%s::jsonb)',
                             (cap, operation, json.dumps(payload)))
        modified_body = cap[:-1] + ('0' if cap[-1] != '0' else '1')
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT public.manage_organization_account(%s,'create',%s::jsonb)",
                         (modified_body, json.dumps(sql_payload())))


async def test_capability_revocation_expiry_and_database_function_hardening(restricted: Any, entorno_t18: dict[str, Any]) -> None:
    login = _new_oa(entorno_t18, 'runtime-expiry')
    headers = await _elevated_headers(restricted, login)
    cap = capability(restricted)
    proof = json.loads(cap[:-65])
    expired = issue_capability(account_id=proof['a'], organization_id=proof['o'],
        session_token=restricted.cookies.get('p2_session'),
        expires_at=datetime.now(timezone.utc)-timedelta(seconds=60))
    with runtime_conn(entorno_t18) as conn:
        payload = sql_payload()
        with conn.transaction(force_rollback=True):
            assert conn.execute("SELECT public.manage_organization_account(%s,'create',%s::jsonb)",
                                (cap, json.dumps(payload))).fetchone() is not None
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT public.manage_organization_account(%s,'create',%s::jsonb)",
                         (expired, json.dumps(payload)))
    assert (await restricted.post('/api/v1/auth/logout', headers=headers)).status_code == 204
    with runtime_conn(entorno_t18) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT public.manage_organization_account(%s,'create',%s::jsonb)",
                         (cap, json.dumps(payload)))
        fn = conn.execute("SELECT prosecdef,proconfig,pg_get_userbyid(proowner) FROM pg_proc "
                          "WHERE oid='public.manage_organization_account(text,text,jsonb)'::regprocedure").fetchone()
        assert fn == (True, ['search_path=pg_catalog'], 'p2admin')
        assert conn.execute("SELECT count(*) FROM pg_proc p, LATERAL aclexplode(p.proacl) a "
                            "WHERE p.oid='public.manage_organization_account(text,text,jsonb)'::regprocedure "
                            "AND a.grantee=0 AND a.privilege_type='EXECUTE'").fetchone() == (0,)


async def test_function_audit_failure_rolls_back_creation(restricted: Any, entorno_t18: dict[str, Any]) -> None:
    from app.auth.passwords import hash_password
    login = _new_oa(entorno_t18, 'runtime-atomic-audit')
    await _elevated_headers(restricted, login)
    cap = capability(restricted)
    target = 'atomic.runtime.' + uuid4().hex
    with psycopg.connect(entorno_t18['control_native_url'], autocommit=True) as owner:
        owner.execute("CREATE FUNCTION public.test_reject_account_audit() RETURNS trigger LANGUAGE plpgsql "
                      "AS $$ BEGIN RAISE EXCEPTION 'injected audit failure'; END $$")
        owner.execute("CREATE TRIGGER test_reject_account_audit BEFORE INSERT ON public.security_audit "
                      "FOR EACH ROW EXECUTE FUNCTION public.test_reject_account_audit()")
        try:
            payload = {'login': target, 'display_name': 'Atomic runtime', 'role': 'TC',
                       'password_hash': hash_password(secrets.token_urlsafe(32)), 'unit_ids': []}
            with runtime_conn(entorno_t18) as conn:
                with pytest.raises(psycopg.errors.RaiseException):
                    conn.execute("SELECT public.manage_organization_account(%s,'create',%s::jsonb)",
                                 (cap, json.dumps(payload)))
                assert conn.execute('SELECT count(*) FROM public.accounts WHERE login=%s', (target,)).fetchone() == (0,)
        finally:
            owner.execute('DROP TRIGGER test_reject_account_audit ON public.security_audit')
            owner.execute('DROP FUNCTION public.test_reject_account_audit()')


async def test_runtime_unit_validation_rolls_back_account_and_audit(restricted: Any, entorno_t18: dict[str, Any]) -> None:
    login = _new_oa(entorno_t18, 'runtime-units')
    headers = await _elevated_headers(restricted, login)
    payload = create_payload()
    # IDs may overlap between tenant databases; use a certainly absent local ID.
    payload['unit_ids'] = [2147483647]
    response = await restricted.post('/api/v1/usuarios', headers=headers, json=payload)
    assert response.status_code == 404
    with runtime_conn(entorno_t18) as conn:
        assert conn.execute('SELECT count(*) FROM public.accounts WHERE login=%s',
                            (payload['login'],)).fetchone() == (0,)
    valid = create_payload(); valid['unit_ids'] = [entorno_t18['unit_a1']]
    response = await restricted.post('/api/v1/usuarios', headers=headers, json=valid)
    assert response.status_code == 201
    assert [u['equipo_id'] for u in response.json()['units']] == [entorno_t18['unit_a1']]


async def test_signed_proof_still_requires_current_actor_org_and_role(restricted: Any, entorno_t18: dict[str, Any]) -> None:
    login = _new_oa(entorno_t18, 'runtime-proof-scope')
    await _elevated_headers(restricted, login)
    proof = json.loads(capability(restricted)[:-65])
    wrong_org = issue_capability(account_id=proof['a'], organization_id=entorno_t18['org_b'],
        session_token=restricted.cookies.get('p2_session'),
        expires_at=datetime.now(timezone.utc)+timedelta(minutes=4))
    with runtime_conn(entorno_t18) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT public.manage_organization_account(%s,'create',%s::jsonb)",
                         (wrong_org, json.dumps(sql_payload())))
    with psycopg.connect(entorno_t18['control_native_url'], autocommit=True) as owner:
        owner.execute("UPDATE accounts SET active=false WHERE id=%s", (proof['a'],))
    with runtime_conn(entorno_t18) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT public.manage_organization_account(%s,'create',%s::jsonb)",
                         (capability(restricted), json.dumps(sql_payload())))


async def test_concurrent_direct_calls_cannot_remove_both_active_oas(restricted: Any, entorno_t18: dict[str, Any]) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from app.auth.totp import encrypt_totp_secret
    import pyotp
    org, first, second = uuid4(), uuid4(), uuid4()
    now = datetime.now(timezone.utc)
    tokens = [secrets.token_urlsafe(32), secrets.token_urlsafe(32)]
    with psycopg.connect(entorno_t18['control_native_url'], autocommit=True) as owner:
        owner.execute("INSERT INTO organizations(id,slug,display_name,db_name,db_host,db_port,runtime_role,state) "
                      "VALUES(%s,%s,'Concurrent gate','unused','unused',5432,'unused','ACTIVE')", (org, 'gate_'+org.hex))
        for actor, token in zip((first, second), tokens):
            owner.execute("INSERT INTO accounts(id,login,display_name,role,organization_id,active,totp_secret_enc) "
                          "VALUES(%s,%s,'Concurrent OA','OA',%s,true,%s)",
                          (actor, 'gate_'+actor.hex, org, encrypt_totp_secret(pyotp.random_base32())))
            owner.execute("INSERT INTO sessions(token_hash,account_id,csrf_hash,persistent,created_at,last_seen_at,expires_at,elevated_until) "
                          "VALUES(%s,%s,%s,false,%s,%s,%s,%s)",
                          (hash_opaque_token(token), actor, hash_opaque_token(token), now, now,
                           now+timedelta(hours=1), now+timedelta(minutes=4)))
    proofs = [issue_capability(account_id=str(actor), organization_id=str(org), session_token=token,
              expires_at=now+timedelta(minutes=4)) for actor,token in zip((first,second),tokens)]
    def deactivate(index: int) -> bool:
        with runtime_conn(entorno_t18) as conn:
            try:
                conn.execute("SELECT public.manage_organization_account(%s,'update',%s::jsonb)",
                             (proofs[index], json.dumps({'account_id':str((second,first)[index]),'active':False})))
                return True
            except psycopg.errors.InsufficientPrivilege:
                return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(deactivate, (0,1))) == [False,True]
    with runtime_conn(entorno_t18) as conn:
        assert conn.execute("SELECT count(*) FROM accounts WHERE organization_id=%s AND role='OA' AND active",
                            (org,)).fetchone() == (1,)


async def test_cannot_mix_other_oa_capability_with_current_session(restricted: Any, entorno_t18: dict[str, Any]) -> None:
    first = _new_oa(entorno_t18, 'runtime-proof-first')
    second = _new_oa(entorno_t18, 'runtime-proof-second')
    await _elevated_headers(restricted, first)
    old_capability = restricted.cookies.get(COOKIE_NAME)
    headers = await _elevated_headers(restricted, second)
    for cookie in restricted.cookies.jar:
        if cookie.name == COOKIE_NAME:
            cookie.value = old_capability
    payload = create_payload()
    response = await restricted.post('/api/v1/usuarios', headers=headers, json=payload)
    assert response.status_code == 403
    with runtime_conn(entorno_t18) as conn:
        assert conn.execute('SELECT count(*) FROM accounts WHERE login=%s', (payload['login'],)).fetchone() == (0,)
