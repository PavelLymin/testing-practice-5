"""Изолированные проверки auth: аргументы, порядок вызовов, отсутствие записей."""
from copy import deepcopy
from unittest.mock import Mock, call, patch

import pytest

from app.services import auth_service as service
from tests.helpers import EMAIL, PASSWORD

pytestmark = pytest.mark.unit


@patch.object(service, 'hash_password', return_value='bcrypt-hash')
def test_register_hashes_password_and_persists_exact_record(hash_password, mock_store):
    mock_store.get_user_by_email.return_value = None
    mock_store.next_user_id.return_value = 7
    mock_store.add_user.side_effect = lambda row: row
    calls = Mock()
    calls.attach_mock(mock_store, 'store')
    calls.attach_mock(hash_password, 'hash')

    user = service.register_user(mock_store, EMAIL, PASSWORD)

    expected = {'id': 7, 'email': EMAIL, 'password': 'bcrypt-hash'}
    assert user == expected
    assert calls.mock_calls == [
        call.store.get_user_by_email(EMAIL), call.store.next_user_id(),
        call.hash(PASSWORD), call.store.add_user(expected),
    ]


@patch.object(service, 'hash_password')
def test_duplicate_does_not_hash_allocate_id_or_insert(hash_password, mock_store):
    existing = {'id': 7, 'email': EMAIL, 'password': 'original-hash'}
    mock_store.get_user_by_email.return_value = existing
    before = deepcopy(existing)

    with pytest.raises(service.EmailAlreadyExistsError, match='Email already exists'):
        service.register_user(mock_store, EMAIL, 'different-password')

    assert existing == before
    hash_password.assert_not_called()
    assert mock_store.mock_calls == [call.get_user_by_email(EMAIL)]


@pytest.mark.parametrize('valid', [True, False], ids=['valid', 'wrong-password'])
@patch.object(service, 'verify_password')
def test_authenticate_verifies_saved_hash_without_writes(verify, mock_store, valid):
    row = {'id': 7, 'email': EMAIL, 'password': 'saved-hash'}
    before = deepcopy(row)
    mock_store.get_user_by_email.return_value = row
    verify.return_value = valid

    if valid:
        assert service.authenticate_user(mock_store, EMAIL, PASSWORD) == before
    else:
        with pytest.raises(service.InvalidCredentialsError, match='Invalid email or password'):
            service.authenticate_user(mock_store, EMAIL, PASSWORD)

    verify.assert_called_once_with(PASSWORD, 'saved-hash')
    assert mock_store.mock_calls == [call.get_user_by_email(EMAIL)]
    assert row == before


@patch.object(service, 'verify_password')
def test_unknown_email_does_not_verify_password_or_write(verify, mock_store):
    mock_store.get_user_by_email.return_value = None
    with pytest.raises(service.InvalidCredentialsError, match='Invalid email or password'):
        service.authenticate_user(mock_store, EMAIL, PASSWORD)
    verify.assert_not_called()
    assert mock_store.mock_calls == [call.get_user_by_email(EMAIL)]


def test_revoke_passes_exact_jti_to_store(mock_store):
    assert service.revoke_token(mock_store, 'jti-1') is None
    assert mock_store.mock_calls == [call.revoke_token('jti-1')]


@pytest.mark.parametrize('revoked', [True, False])
def test_revocation_check_delegates_to_store(mock_store, revoked):
    mock_store.is_token_revoked.return_value = revoked
    assert service.is_token_revoked(mock_store, 'jti-1') is revoked
    assert mock_store.mock_calls == [call.is_token_revoked('jti-1')]
