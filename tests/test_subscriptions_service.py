"""Изолированные проверки подписок с контролем вызовов хранилища и мутаций."""
from copy import deepcopy
from datetime import date
from unittest.mock import call

import pytest

from app.services import subscriptions_service as service

pytestmark = pytest.mark.unit
START = date(2026, 1, 1)


@pytest.fixture
def row():
    return {'id': 11, 'user_id': 7, 'title': 'Service', 'amount': 5.0,
            'period': 'month', 'start_date': START, 'status': 'active'}


@pytest.mark.parametrize('period', ['week', 'month', 'year'])
def test_create_persists_all_fields_once(mock_store, period):
    mock_store.next_subscription_id.return_value = 11
    mock_store.add_subscription.side_effect = lambda value: value

    created = service.create_subscription(mock_store, 7, 'Service', 5.0, period, START)

    expected = {'id': 11, 'user_id': 7, 'title': 'Service', 'amount': 5.0,
                'period': period, 'start_date': START, 'status': 'active'}
    assert created == expected
    assert mock_store.mock_calls == [call.next_subscription_id(),
                                     call.add_subscription(expected)]


@pytest.mark.parametrize('period', ['day', '', 'MONTH'])
def test_invalid_period_does_not_touch_store(mock_store, period):
    with pytest.raises(service.InvalidPeriodError, match='Invalid period'):
        service.create_subscription(mock_store, 7, 'Service', 5, period, START)
    assert mock_store.mock_calls == []


def test_list_queries_owner_and_excludes_only_deleted_without_mutation(mock_store, row):
    rows = [row, {**row, 'id': 12, 'status': 'paused'},
            {**row, 'id': 13, 'status': 'deleted'}]
    before = deepcopy(rows)
    mock_store.subscriptions_for_user.return_value = rows

    assert service.list_subscriptions(mock_store, 7) == before[:2]
    assert mock_store.mock_calls == [call.subscriptions_for_user(7)]
    assert rows == before


@pytest.mark.parametrize(('old', 'new'), [
    ('active', 'paused'), ('paused', 'active'),
    ('active', 'active'), ('paused', 'paused'),
])
def test_update_changes_only_status(mock_store, row, old, new):
    row['status'] = old
    mock_store.get_subscription.return_value = row
    expected = {**deepcopy(row), 'status': new}

    assert service.update_status(mock_store, 7, 11, new) == expected
    assert row == expected
    assert mock_store.mock_calls == [call.get_subscription(11)]


@pytest.mark.parametrize('status', ['deleted', '', 'PAUSED'])
def test_invalid_status_neither_reads_nor_changes_record(mock_store, row, status):
    before = deepcopy(row)
    mock_store.get_subscription.return_value = row
    with pytest.raises(service.InvalidStatusError, match='Invalid status'):
        service.update_status(mock_store, 7, 11, status)
    assert row == before
    assert mock_store.mock_calls == []


@pytest.mark.parametrize('operation', ['update', 'delete'])
@pytest.mark.parametrize('found', [False, True], ids=['missing', 'foreign'])
def test_missing_or_foreign_record_is_unchanged(mock_store, row, operation, found):
    row['user_id'] = 8
    before = deepcopy(row)
    mock_store.get_subscription.return_value = row if found else None

    with pytest.raises(service.SubscriptionNotFoundError, match='Subscription not found'):
        if operation == 'update':
            service.update_status(mock_store, 7, 11, 'paused')
        else:
            service.soft_delete(mock_store, 7, 11)

    assert row == before
    assert mock_store.mock_calls == [call.get_subscription(11)]


@pytest.mark.parametrize('old', ['active', 'paused', 'deleted'])
def test_soft_delete_keeps_record_and_all_other_fields(mock_store, row, old):
    row['status'] = old
    mock_store.get_subscription.return_value = row
    expected = {**deepcopy(row), 'status': 'deleted'}

    assert service.soft_delete(mock_store, 7, 11) == expected
    assert row == expected
    assert mock_store.mock_calls == [call.get_subscription(11)]
