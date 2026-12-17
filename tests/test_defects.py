"""Открытые дефекты: ожидаем ПРАВИЛЬНОЕ поведение, поэтому сейчас получаем FAIL.

Идентификаторы DEF-* соответствуют docs/testing/defect-report.md.
Маркер defect не пропускает тесты и не превращает их в xfail.
"""
from copy import deepcopy
from datetime import date

import pytest

from app.services import analytics_service, subscriptions_service
from tests.helpers import EMAIL, SUBSCRIPTION, signed_headers

pytestmark = pytest.mark.defect


@pytest.mark.unit
@pytest.mark.parametrize(('start', 'period', 'day', 'expected'), [
    ('2026-01-31', 'month', '2026-03-28', 0),
    ('2026-01-31', 'month', '2026-03-31', 100),
    ('2024-02-29', 'year', '2028-02-28', 0),
    ('2024-02-29', 'year', '2028-02-29', 100),
], ids=['month-early', 'month-anchor', 'leap-early', 'leap-anchor'])
def test_DEF_01_billing_keeps_original_calendar_day(start, period, day, expected):
    rows = [{'amount': 100, 'period': period, 'start_date': date.fromisoformat(start),
             'status': 'active'}]
    before = deepcopy(rows)
    actual = analytics_service.calculate_expenses(rows, date.fromisoformat(day), date.fromisoformat(day))
    assert rows == before
    assert actual == expected


@pytest.mark.integration
def test_DEF_01_calendar_anchor_is_preserved_in_api(client, auth_headers, make_subscription, snapshot):
    make_subscription(amount=100, start_date='2026-01-31')
    before = snapshot()
    response = client.get('/api/v1/analytics/expenses', headers=auth_headers,
                          params={'date_from': '2026-03-31', 'date_to': '2026-03-31'})
    assert snapshot() == before
    assert response.status_code == 200
    assert response.json()['total_expenses'] == 100.0


@pytest.mark.unit
def test_DEF_02_deleted_subscription_cannot_be_restored_by_status_patch(mock_store):
    row = {'id': 1, 'user_id': 7, 'status': 'deleted'}
    before = deepcopy(row)
    mock_store.get_subscription.return_value = row
    with pytest.raises(subscriptions_service.SubscriptionNotFoundError):
        subscriptions_service.update_status(mock_store, 7, 1, 'active')
    assert row == before


@pytest.mark.integration
def test_DEF_02_deleted_subscription_stays_deleted_via_api(
    client, auth_headers, make_subscription, snapshot,
):
    created = make_subscription()
    path = f"/api/v1/subscriptions/{created['id']}"
    assert client.delete(path, headers=auth_headers).status_code == 200
    before = snapshot()
    response = client.patch(path, headers=auth_headers, json={'status': 'active'})
    assert (response.status_code, snapshot() == before) == (404, True)


@pytest.mark.integration
@pytest.mark.parametrize(('remove', 'claims'), [
    (('exp',), {}), (('jti',), {}), (('sub',), {}), ((), {'sub': 'not-an-integer'}),
], ids=['missing-exp', 'missing-jti', 'missing-sub', 'invalid-sub'])
def test_DEF_03_malformed_signed_jwt_is_401_not_200_or_500(
    http_client, register_user, snapshot, remove, claims,
):
    row = register_user()
    headers = signed_headers(row['id'], remove=remove, **claims)
    before = snapshot()
    response = http_client.get('/api/v1/auth/me', headers=headers)
    assert snapshot() == before
    assert response.status_code == 401
    assert isinstance(response.json().get('detail'), str)


@pytest.mark.integration
@pytest.mark.parametrize(('method', 'path', 'kwargs'), [
    ('get', '/api/v1/subscriptions', {}),
    ('post', '/api/v1/subscriptions', {'json': SUBSCRIPTION}),
    ('get', '/api/v1/analytics/expenses', {'params': {
        'date_from': '2026-01-01', 'date_to': '2026-01-31'}}),
], ids=['list', 'create', 'analytics'])
def test_DEF_04_token_subject_must_reference_existing_user(
    client, snapshot, method, path, kwargs,
):
    headers = signed_headers(999)
    before = snapshot()
    response = client.request(method, path, headers=headers, **kwargs)
    assert (response.status_code, snapshot() == before) == (401, True)


@pytest.mark.integration
@pytest.mark.parametrize('prefix', ['a' * 72, 'я' * 36], ids=['ascii', 'utf8'])
def test_DEF_05_passwords_different_after_72_bytes_cannot_authenticate_same_account(
    client, store, snapshot, prefix,
):
    before = snapshot()
    registered = client.post('/api/v1/auth/register', json={
        'email': EMAIL, 'password': prefix + 'X',
    })
    # Допустимы два исправления: явно отклонять >72 байт или хешировать
    # весь пароль безопасной схемой. Молчаливое усечение недопустимо.
    if registered.status_code == 400:
        assert snapshot() == before
        assert 'detail' in registered.json()
        return
    assert registered.status_code == 201
    assert store.get_user_by_email(EMAIL) is not None
    before_login = snapshot()
    wrong = client.post('/api/v1/auth/login', json={'email': EMAIL, 'password': prefix + 'Y'})
    assert snapshot() == before_login
    assert wrong.status_code == 401


@pytest.mark.integration
@pytest.mark.parametrize('period', ['week', 'month', 'year'])
def test_DEF_06_max_date_range_does_not_overflow(
    http_client, auth_headers, make_subscription, snapshot, period,
):
    make_subscription(amount=100, period=period, start_date='9999-12-31')
    before = snapshot()
    response = http_client.get('/api/v1/analytics/expenses', headers=auth_headers,
                               params={'date_from': '9999-12-31', 'date_to': '9999-12-31'})
    assert snapshot() == before
    assert response.status_code == 200
    assert response.json()['total_expenses'] == 100.0


@pytest.mark.integration
@pytest.mark.parametrize('amount', ['Infinity', '1e309'])
def test_DEF_07_nonfinite_amount_is_rejected_without_persisting(
    http_client, auth_headers, snapshot, amount,
):
    before = snapshot()
    response = http_client.post('/api/v1/subscriptions', headers=auth_headers,
                                json={**SUBSCRIPTION, 'amount': amount})
    assert (response.status_code, snapshot() == before) == (400, True)
