"""Проверки итогов аналитики, изоляции владельца и неизменности БД."""
from datetime import date

import pytest

from app.services import analytics_service as service

pytestmark = pytest.mark.integration
RANGE = {'date_from': '2026-01-01', 'date_to': '2026-01-31'}


def test_analytics_empty_store_is_zero(client, auth_headers, snapshot):
    before = snapshot()
    response = client.get('/api/v1/analytics/expenses', headers=auth_headers, params=RANGE)
    assert snapshot() == before
    assert response.status_code == 200
    assert response.json() == {**RANGE, 'total_expenses': 0.0}


def test_analytics_uses_only_own_active_subscriptions_and_does_not_mutate_db(
    client, auth_headers, other_headers, make_subscription, store, snapshot, spy,
):
    weekly = make_subscription(title='Weekly', amount=100, period='week')
    make_subscription(title='Monthly', amount=300)
    paused = make_subscription(title='Paused', amount=900)
    deleted = make_subscription(title='Deleted', amount=800)
    make_subscription(headers=other_headers, title='Foreign', amount=700)
    make_subscription(title='Future', amount=600, start_date='2026-02-01')
    pause = client.patch(f"/api/v1/subscriptions/{paused['id']}",
                         headers=auth_headers, json={'status': 'paused'})
    remove = client.delete(f"/api/v1/subscriptions/{deleted['id']}", headers=auth_headers)
    assert pause.status_code == remove.status_code == 200
    calculate = spy(service, 'calculate_expenses')
    select = spy(store, 'subscriptions_for_user')
    before = snapshot()

    response = client.get('/api/v1/analytics/expenses', headers=auth_headers, params=RANGE)

    assert response.status_code == 200
    assert response.json() == {**RANGE, 'total_expenses': 800.0}
    expected_rows = [s for s in before['_subscriptions'] if s['user_id'] == weekly['user_id']]
    calculate.assert_called_once_with(expected_rows, date(2026, 1, 1), date(2026, 1, 31))
    select.assert_called_once_with(weekly['user_id'])
    assert snapshot() == before


@pytest.mark.parametrize('params', [
    {'date_from': 'bad-date', 'date_to': '2026-01-31'},
    {'date_from': '2026-02-30', 'date_to': '2026-03-31'},
    {'date_from': '2026-01-01'}, {'date_to': '2026-01-31'}, {},
])
def test_invalid_query_does_not_calculate_or_change_db(
    client, auth_headers, make_subscription, snapshot, spy, params,
):
    make_subscription()
    calculate = spy(service, 'calculate_expenses')
    before = snapshot()
    response = client.get('/api/v1/analytics/expenses', headers=auth_headers, params=params)
    assert snapshot() == before
    calculate.assert_not_called()
    assert response.status_code == 400
    assert isinstance(response.json()['detail'], list)


def test_reversed_range_returns_business_error_without_changes(
    client, auth_headers, make_subscription, snapshot, spy,
):
    make_subscription()
    count = spy(service, 'count_charges_in_range')
    before = snapshot()
    response = client.get('/api/v1/analytics/expenses', headers=auth_headers,
                          params={'date_from': '2026-02-01', 'date_to': '2026-01-01'})
    assert snapshot() == before
    count.assert_not_called()
    assert response.status_code == 400
    assert response.json() == {'detail': 'date_from must not be greater than date_to'}


@pytest.mark.parametrize(('day', 'total'), [('2026-01-08', 100.0), ('2026-01-09', 0.0)])
def test_single_day_range_has_inclusive_boundaries(
    client, auth_headers, make_subscription, snapshot, day, total,
):
    make_subscription(amount=100, period='week')
    before = snapshot()
    params = {'date_from': day, 'date_to': day}
    response = client.get('/api/v1/analytics/expenses', headers=auth_headers, params=params)
    assert snapshot() == before
    assert response.status_code == 200
    assert response.json() == {**params, 'total_expenses': total}
