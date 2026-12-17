"""Интеграционные проверки подписок и отказов на всех защищенных маршрутах."""
from datetime import date

import pytest

from app.routers import subscriptions as router
from app.services import analytics_service, auth_service
from app.services import subscriptions_service as service
from tests.helpers import EMAIL, SUBSCRIPTION

pytestmark = pytest.mark.integration


@pytest.mark.parametrize('period', ['week', 'month', 'year'])
def test_create_persists_exact_subscription_and_delegates_once(
    client, auth_headers, store, snapshot, spy, period,
):
    create = spy(service, 'create_subscription')
    insert = spy(store, 'add_subscription')
    before = snapshot()
    user_id = store.get_user_by_email(EMAIL)['id']
    payload = {**SUBSCRIPTION, 'period': period}
    response = client.post('/api/v1/subscriptions', headers=auth_headers, json=payload)
    assert response.status_code == 201
    expected_json = {**payload, 'id': 1, 'user_id': user_id, 'status': 'active'}
    assert response.json() == expected_json
    row = {**expected_json, 'start_date': date(2026, 1, 1)}
    assert store.get_subscription(1) == row
    assert snapshot() == {**before, '_subscriptions': [row], '_sub_seq': 1}
    create.assert_called_once_with(store, user_id=user_id, title='Netflix', amount=10.0,
                                   period=period, start_date=date(2026, 1, 1))
    insert.assert_called_once_with(row)


@pytest.mark.parametrize('explicit_null', [False, True])
def test_default_start_date_is_today(client, auth_headers, store, monkeypatch, explicit_null):
    class FrozenDate(date):
        @classmethod
        def today(cls):
            return cls(2026, 7, 17)
    monkeypatch.setattr(router, 'date', FrozenDate)
    payload = {k: v for k, v in SUBSCRIPTION.items() if k != 'start_date'}
    if explicit_null:
        payload['start_date'] = None
    response = client.post('/api/v1/subscriptions', headers=auth_headers, json=payload)
    assert response.status_code == 201
    assert response.json()['start_date'] == '2026-07-17'
    assert store.get_subscription(response.json()['id'])['start_date'] == date(2026, 7, 17)


@pytest.mark.parametrize('changes', [
    {'title': ''}, {'amount': 0}, {'amount': -1}, {'amount': 'abc'},
    {'amount': None}, {'start_date': '2026-02-30'}, {'title': None},
])
def test_invalid_create_schema_does_not_call_service_or_write(
    client, auth_headers, snapshot, spy, changes,
):
    create = spy(service, 'create_subscription')
    before = snapshot()
    response = client.post('/api/v1/subscriptions', headers=auth_headers,
                           json={**SUBSCRIPTION, **changes})
    assert snapshot() == before
    create.assert_not_called()
    assert response.status_code == 400
    assert isinstance(response.json()['detail'], list)


@pytest.mark.parametrize('period', ['day', '', 'MONTH'])
def test_invalid_period_does_not_allocate_id_or_insert(
    client, auth_headers, snapshot, spy, store, period,
):
    allocate = spy(store, 'next_subscription_id')
    insert = spy(store, 'add_subscription')
    before = snapshot()
    response = client.post('/api/v1/subscriptions', headers=auth_headers,
                           json={**SUBSCRIPTION, 'period': period})
    assert snapshot() == before
    allocate.assert_not_called()
    insert.assert_not_called()
    assert response.status_code == 400
    assert response.json() == {'detail': 'Invalid period. Allowed: week, month, year'}


def test_list_contains_only_own_active_and_paused_without_writes(
    client, auth_headers, other_headers, make_subscription, snapshot, store, spy,
):
    active = make_subscription(title='Active')
    paused = make_subscription(title='Paused')
    deleted = make_subscription(title='Deleted')
    make_subscription(headers=other_headers, title='Foreign')
    pause = client.patch(f"/api/v1/subscriptions/{paused['id']}",
                         headers=auth_headers, json={'status': 'paused'})
    remove = client.delete(f"/api/v1/subscriptions/{deleted['id']}", headers=auth_headers)
    assert pause.status_code == remove.status_code == 200
    list_own = spy(service, 'list_subscriptions')
    before = snapshot()
    response = client.get('/api/v1/subscriptions', headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == [active, {**paused, 'status': 'paused'}]
    assert snapshot() == before
    list_own.assert_called_once_with(store, active['user_id'])


@pytest.mark.parametrize('statuses', [('paused', 'active'), ('active', 'active')])
def test_patch_changes_only_status_and_calls_service(
    client, auth_headers, make_subscription, store, snapshot, spy, statuses,
):
    created = make_subscription()
    change = spy(service, 'update_status')
    for status in statuses:
        before = snapshot()
        response = client.patch(f"/api/v1/subscriptions/{created['id']}",
                                headers=auth_headers, json={'status': status})
        expected = {**created, 'status': status}
        assert response.status_code == 200
        assert response.json() == expected
        expected_row = {**expected, 'start_date': date(2026, 1, 1)}
        assert snapshot() == {**before, '_subscriptions': [expected_row]}
        change.assert_called_with(store, created['user_id'], created['id'], status)
    assert change.call_count == 2


@pytest.mark.parametrize('status', ['deleted', '', 'PAUSED', None])
def test_invalid_status_does_not_call_service_or_mutate(
    client, auth_headers, make_subscription, snapshot, spy, status,
):
    created = make_subscription()
    update = spy(service, 'update_status')
    before = snapshot()
    response = client.patch(f"/api/v1/subscriptions/{created['id']}",
                            headers=auth_headers, json={'status': status})
    assert snapshot() == before
    update.assert_not_called()
    assert response.status_code == 400
    assert isinstance(response.json()['detail'], list)


@pytest.mark.parametrize('method', ['patch', 'delete'])
@pytest.mark.parametrize('target', ['missing', 'foreign'])
def test_missing_or_foreign_subscription_returns_404_and_preserves_entire_db(
    client, auth_headers, other_headers, make_subscription, snapshot, method, target,
):
    owned = make_subscription()
    identifier = owned['id'] if target == 'foreign' else 999
    headers = other_headers if target == 'foreign' else auth_headers
    before = snapshot()
    kwargs = {'json': {'status': 'paused'}} if method == 'patch' else {}
    response = client.request(method, f'/api/v1/subscriptions/{identifier}',
                              headers=headers, **kwargs)
    assert snapshot() == before
    assert response.status_code == 404
    assert response.json() == {'detail': 'Subscription not found'}


def test_delete_keeps_full_record_and_hides_it_from_list(
    client, auth_headers, make_subscription, store, snapshot, spy,
):
    created = make_subscription()
    delete = spy(service, 'soft_delete')
    before = snapshot()
    response = client.delete(f"/api/v1/subscriptions/{created['id']}", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == {**created, 'status': 'deleted'}
    row = {**before['_subscriptions'][0], 'status': 'deleted'}
    assert snapshot() == {**before, '_subscriptions': [row]}
    assert store.get_subscription(created['id']) == row
    delete.assert_called_once_with(store, created['user_id'], created['id'])
    after = snapshot()
    listed = client.get('/api/v1/subscriptions', headers=auth_headers)
    assert listed.status_code == 200 and listed.json() == []
    assert snapshot() == after


PROTECTED = [
    ('get', '/api/v1/auth/me', {}), ('post', '/api/v1/auth/logout', {}),
    ('get', '/api/v1/subscriptions', {}),
    ('post', '/api/v1/subscriptions', {'json': SUBSCRIPTION}),
    ('patch', '/api/v1/subscriptions/1', {'json': {'status': 'paused'}}),
    ('delete', '/api/v1/subscriptions/1', {}),
    ('get', '/api/v1/analytics/expenses', {'params': {
        'date_from': '2026-01-01', 'date_to': '2026-01-31'}}),
]


@pytest.mark.parametrize('method,path,kwargs', PROTECTED, ids=[p[1] + ':' + p[0] for p in PROTECTED])
@pytest.mark.parametrize('headers', [{}, {'Authorization': 'Basic abc'},
                                     {'Authorization': 'Bearer garbage'}],
                         ids=['missing-token', 'wrong-scheme', 'garbage-token'])
def test_protected_routes_reject_invalid_auth_without_business_calls_or_db_changes(
    client, store, snapshot, spy, method, path, kwargs, headers,
):
    # Записи-приманки: ошибочная реализация действительно могла бы их изменить.
    store.add_user({'id': store.next_user_id(), 'email': EMAIL, 'password': 'sentinel'})
    store.add_subscription({'id': store.next_subscription_id(), 'user_id': 1,
                            **SUBSCRIPTION, 'start_date': date(2026, 1, 1), 'status': 'active'})
    create = spy(service, 'create_subscription')
    update = spy(service, 'update_status')
    delete = spy(service, 'soft_delete')
    list_own = spy(service, 'list_subscriptions')
    calculate = spy(analytics_service, 'calculate_expenses')
    revoke = spy(auth_service, 'revoke_token')
    before = snapshot()
    response = client.request(method, path, headers=headers, **kwargs)
    assert snapshot() == before
    for operation in (create, update, delete, list_own, calculate, revoke):
        operation.assert_not_called()
    assert response.status_code == 401
    assert response.json()['detail'] in ('Not authenticated', 'Invalid token')


@pytest.mark.parametrize('field', ['title', 'amount', 'period'])
def test_missing_required_create_field_does_not_write(
    client, auth_headers, snapshot, spy, field,
):
    create = spy(service, 'create_subscription')
    before = snapshot()
    payload = {key: value for key, value in SUBSCRIPTION.items() if key != field}
    response = client.post('/api/v1/subscriptions', headers=auth_headers, json=payload)
    assert snapshot() == before
    create.assert_not_called()
    assert response.status_code == 400
    assert any(error['loc'] == ['body', field] for error in response.json()['detail'])


@pytest.mark.parametrize('method', ['patch', 'delete'])
def test_invalid_path_id_does_not_call_service_or_change_db(
    client, auth_headers, make_subscription, snapshot, spy, method,
):
    make_subscription()
    update = spy(service, 'update_status')
    delete = spy(service, 'soft_delete')
    before = snapshot()
    kwargs = {'json': {'status': 'paused'}} if method == 'patch' else {}
    response = client.request(method, '/api/v1/subscriptions/not-an-id',
                              headers=auth_headers, **kwargs)
    assert snapshot() == before
    update.assert_not_called()
    delete.assert_not_called()
    assert response.status_code == 400
    assert response.json()['detail'][0]['loc'] == ['path', 'subscription_id']


@pytest.mark.parametrize(('method', 'path'), [
    ('post', '/api/v1/auth/register'), ('post', '/api/v1/auth/login'),
    ('post', '/api/v1/subscriptions'), ('patch', '/api/v1/subscriptions/1'),
])
@pytest.mark.parametrize('content', ['{broken', ''], ids=['malformed-json', 'missing-body'])
def test_invalid_json_does_not_reach_business_logic_or_write(
    client, auth_headers, make_subscription, snapshot, spy, method, path, content,
):
    make_subscription()
    register = spy(auth_service, 'register_user')
    login = spy(auth_service, 'authenticate_user')
    create = spy(service, 'create_subscription')
    update = spy(service, 'update_status')
    before = snapshot()
    response = client.request(method, path,
                              headers={**auth_headers, 'Content-Type': 'application/json'},
                              content=content)
    assert snapshot() == before
    for operation in (register, login, create, update):
        operation.assert_not_called()
    assert response.status_code == 400
    assert isinstance(response.json()['detail'], list)
