"""HTTP + настоящие bcrypt/JWT + фактическое состояние InMemoryStore."""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
import pytest

from app.core.config import settings
from app.routers import auth as router
from app.services import auth_service
from tests.helpers import EMAIL, PASSWORD, signed_headers

pytestmark = pytest.mark.integration


@pytest.mark.parametrize('password', ['12345678', PASSWORD])
def test_registration_persists_verifiable_hash_and_hides_password(
    client, store, snapshot, spy, password,
):
    register = spy(auth_service, 'register_user')
    insert = spy(store, 'add_user')
    before = snapshot()

    response = client.post('/api/v1/auth/register', json={'email': EMAIL, 'password': password})

    assert response.status_code == 201
    assert response.json() == {'message': 'User registered successfully'}
    row = store.get_user_by_email(EMAIL)
    assert row['id'] == 1 and row['email'] == EMAIL
    assert row['password'] != password
    assert bcrypt.checkpw(password.encode(), row['password'].encode())
    assert not bcrypt.checkpw(b'wrong-password', row['password'].encode())
    register.assert_called_once_with(store, EMAIL, password)
    insert.assert_called_once_with(row)
    assert snapshot() == {**before, '_users': [row], '_user_seq': 1}


@pytest.mark.parametrize('payload', [
    {}, {'email': EMAIL}, {'password': PASSWORD},
    {'email': 'not-an-email', 'password': PASSWORD},
    {'email': EMAIL, 'password': '1234567'},
    {'email': EMAIL, 'password': None},
    {'email': EMAIL, 'password': 12345678},
])
def test_invalid_registration_does_not_call_service_or_change_db(client, snapshot, spy, payload):
    register = spy(auth_service, 'register_user')
    before = snapshot()
    response = client.post('/api/v1/auth/register', json=payload)
    assert snapshot() == before
    register.assert_not_called()
    assert response.status_code == 400
    assert isinstance(response.json()['detail'], list)
    assert all({'loc', 'msg', 'type'} <= set(error) for error in response.json()['detail'])


def test_duplicate_registration_preserves_hash_record_and_sequences(
    client, register_user, store, snapshot, spy,
):
    row = register_user()
    before = snapshot()
    insert = spy(store, 'add_user')
    hash_password = spy(auth_service, 'hash_password')
    response = client.post('/api/v1/auth/register', json={
        'email': EMAIL, 'password': 'other-password',
    })
    assert snapshot() == before
    insert.assert_not_called()
    hash_password.assert_not_called()
    assert response.status_code == 400
    assert response.json() == {'detail': 'Email already exists'}
    assert bcrypt.checkpw(PASSWORD.encode(), row['password'].encode())


def test_login_issues_signed_expiring_token_for_saved_user_without_db_writes(
    client, register_user, snapshot, store, spy,
):
    row = register_user()
    authenticate = spy(auth_service, 'authenticate_user')
    issue_token = spy(router, 'create_access_token')
    before = snapshot()
    started = datetime.now(timezone.utc).timestamp()
    response = client.post('/api/v1/auth/login', json={'email': EMAIL, 'password': PASSWORD})
    finished = datetime.now(timezone.utc).timestamp()
    assert snapshot() == before
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {'access_token', 'token_type'}
    assert body['token_type'] == 'bearer'
    claims = jwt.decode(body['access_token'], settings.SECRET_KEY, algorithms=[settings.ALGORITHM],
                        options={'require': ['sub', 'jti', 'exp']})
    assert claims['sub'] == str(row['id'])
    assert isinstance(claims['jti'], str) and claims['jti']
    lifetime = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    assert started + lifetime - 1 <= claims['exp'] <= finished + lifetime
    authenticate.assert_called_once_with(store, EMAIL, PASSWORD)
    issue_token.assert_called_once_with(row['id'])


@pytest.mark.parametrize(('email', 'password'), [
    (EMAIL, 'wrong-password'), ('unknown@example.com', PASSWORD),
])
def test_bad_credentials_do_not_issue_token_or_write_db(
    client, register_user, snapshot, spy, email, password,
):
    register_user()
    token = spy(router, 'create_access_token')
    before = snapshot()
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': password})
    assert snapshot() == before
    token.assert_not_called()
    assert response.status_code == 401
    assert response.json() == {'detail': 'Invalid email or password'}


def test_me_returns_saved_user_without_password_and_without_writes(client, auth_headers, store, snapshot):
    row = store.get_user_by_email(EMAIL)
    before = snapshot()
    response = client.get('/api/v1/auth/me', headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == {'id': row['id'], 'email': EMAIL}
    assert snapshot() == before


def test_logout_revokes_only_current_session_and_repeated_logout_is_read_only(
    client, auth_headers, login_user, store, snapshot, spy,
):
    second_headers = login_user()
    first_token = auth_headers['Authorization'].split()[1]
    second_token = second_headers['Authorization'].split()[1]
    first = jwt.decode(first_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    second = jwt.decode(second_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    assert first['jti'] != second['jti']
    revoke = spy(auth_service, 'revoke_token')
    before = snapshot()

    response = client.post('/api/v1/auth/logout', headers=auth_headers)

    assert response.status_code == 200
    assert response.json() == {'message': 'Logged out'}
    revoke.assert_called_once_with(store, first['jti'])
    assert snapshot() == {**before, '_revoked_jti': {first['jti']}}
    after = snapshot()
    for path in ['/api/v1/auth/me', '/api/v1/subscriptions']:
        refused = client.get(path, headers=auth_headers)
        assert refused.status_code == 401
        assert refused.json() == {'detail': 'Token revoked'}
    repeated = client.post('/api/v1/auth/logout', headers=auth_headers)
    assert repeated.status_code == 401
    assert repeated.json() == {'detail': 'Token revoked'}
    assert client.get('/api/v1/auth/me', headers=second_headers).status_code == 200
    assert snapshot() == after
    assert revoke.call_count == 1


@pytest.mark.parametrize(('kind', 'detail'), [
    ('expired', 'Token expired'), ('bad-signature', 'Invalid token'),
])
def test_invalid_jwt_is_rejected_without_writes(client, register_user, snapshot, kind, detail):
    row = register_user()
    if kind == 'expired':
        headers = signed_headers(row['id'], exp=datetime.now(timezone.utc) - timedelta(minutes=5))
    else:
        headers = signed_headers(row['id'], secret='different-test-key-at-least-thirty-two-bytes')
    before = snapshot()
    response = client.get('/api/v1/auth/me', headers=headers)
    assert snapshot() == before
    assert response.status_code == 401
    assert response.json() == {'detail': detail}
