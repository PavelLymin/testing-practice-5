"""Приемочные цепочки: только публичный API для действий, БД для сверки результата."""
import pytest

from tests.helpers import SUBSCRIPTION

pytestmark = pytest.mark.acceptance
RANGE = {'date_from': '2026-01-01', 'date_to': '2026-01-31'}


def expenses(client, headers, expected):
    response = client.get('/api/v1/analytics/expenses', headers=headers, params=RANGE)
    assert response.status_code == 200
    assert response.json() == {**RANGE, 'total_expenses': expected}


def test_subscription_lifecycle_pause_resume_delete_and_logout(
    client, auth_headers, make_subscription, store, snapshot,
):
    weekly = make_subscription(title='Weekly', amount=100, period='week')
    monthly = make_subscription(title='Monthly', amount=300)
    weekly_path = f"/api/v1/subscriptions/{weekly['id']}"
    monthly_path = f"/api/v1/subscriptions/{monthly['id']}"
    before_read = snapshot()
    expenses(client, auth_headers, 800.0)  # 5 * 100 + 300
    assert snapshot() == before_read

    pause = client.patch(weekly_path, headers=auth_headers, json={'status': 'paused'})
    assert pause.status_code == 200 and pause.json() == {**weekly, 'status': 'paused'}
    assert store.get_subscription(weekly['id'])['status'] == 'paused'
    expenses(client, auth_headers, 300.0)

    resume = client.patch(weekly_path, headers=auth_headers, json={'status': 'active'})
    assert resume.status_code == 200 and resume.json() == weekly
    assert store.get_subscription(weekly['id'])['status'] == 'active'
    expenses(client, auth_headers, 800.0)

    deleted = client.delete(monthly_path, headers=auth_headers)
    assert deleted.status_code == 200 and deleted.json() == {**monthly, 'status': 'deleted'}
    assert store.get_subscription(monthly['id'])['status'] == 'deleted'
    assert len(snapshot()['_subscriptions']) == 2
    listed = client.get('/api/v1/subscriptions', headers=auth_headers)
    assert listed.status_code == 200 and listed.json() == [weekly]
    expenses(client, auth_headers, 500.0)

    logout = client.post('/api/v1/auth/logout', headers=auth_headers)
    assert logout.status_code == 200 and logout.json() == {'message': 'Logged out'}
    after_logout = snapshot()
    attempts = [
        ('post', '/api/v1/subscriptions', {'json': SUBSCRIPTION}),
        ('patch', weekly_path, {'json': {'status': 'paused'}}),
        ('delete', weekly_path, {}),
        ('get', '/api/v1/analytics/expenses', {'params': RANGE}),
    ]
    for method, path, kwargs in attempts:
        response = client.request(method, path, headers=auth_headers, **kwargs)
        assert response.status_code == 401
        assert response.json() == {'detail': 'Token revoked'}
        assert snapshot() == after_logout


def test_two_users_cannot_read_change_delete_or_count_each_others_subscriptions(
    client, auth_headers, other_headers, make_subscription, snapshot,
):
    first = make_subscription(title='A', amount=100, period='week')
    second = make_subscription(headers=other_headers, title='B', amount=300)
    before = snapshot()
    for headers, own, foreign, total in [
        (auth_headers, first, second, 500.0),
        (other_headers, second, first, 300.0),
    ]:
        response = client.get('/api/v1/subscriptions', headers=headers)
        assert response.status_code == 200 and response.json() == [own]
        expenses(client, headers, total)
        for method, kwargs in [('patch', {'json': {'status': 'paused'}}), ('delete', {})]:
            refused = client.request(method, f"/api/v1/subscriptions/{foreign['id']}",
                                     headers=headers, **kwargs)
            assert refused.status_code == 404
            assert refused.json() == {'detail': 'Subscription not found'}
            assert snapshot() == before


def test_failed_create_does_not_affect_next_successful_operation(
    client, auth_headers, make_subscription, snapshot, store,
):
    before = snapshot()
    rejected = client.post('/api/v1/subscriptions', headers=auth_headers,
                           json={**SUBSCRIPTION, 'period': 'day'})
    assert rejected.status_code == 400
    assert snapshot() == before
    created = make_subscription(amount=100, period='week')
    assert created['id'] == 1
    assert len(snapshot()['_subscriptions']) == 1
    assert store.get_subscription(1)['amount'] == 100
    expenses(client, auth_headers, 500.0)
