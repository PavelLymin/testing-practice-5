"""Табличные эталоны рассчитаны вручную, а не тем же алгоритмом, что приложение."""
from copy import deepcopy
from datetime import date
from unittest.mock import call, patch

import pytest

from app.services import analytics_service as service

pytestmark = pytest.mark.unit


def sub(amount=100.0, period='month', start=date(2026, 1, 1), status='active'):
    return {'amount': amount, 'period': period, 'start_date': start, 'status': status}


@pytest.mark.parametrize(('start', 'period', 'first', 'last', 'expected'), [
    ('2026-01-01', 'week', '2026-01-01', '2026-01-31', 5),
    ('2026-01-01', 'week', '2026-01-08', '2026-01-15', 2),
    ('2026-01-01', 'week', '2026-01-08', '2026-01-08', 1),
    ('2026-01-01', 'week', '2026-01-02', '2026-01-07', 0),
    ('2026-01-01', 'month', '2026-01-01', '2026-12-31', 12),
    ('2026-01-01', 'month', '2026-06-02', '2026-06-30', 0),
    ('2026-02-01', 'month', '2026-01-01', '2026-01-31', 0),
    ('2025-06-15', 'year', '2026-01-01', '2026-12-31', 1),
    ('2024-02-29', 'year', '2025-02-28', '2025-02-28', 1),
    ('2026-01-31', 'month', '2026-02-28', '2026-02-28', 1),
])
def test_count_charges_manual_oracle(start, period, first, last, expected):
    assert service.count_charges_in_range(
        date.fromisoformat(start), period, date.fromisoformat(first), date.fromisoformat(last)
    ) == expected


@pytest.mark.parametrize(('start', 'months', 'expected'), [
    ('2026-01-31', 1, '2026-02-28'),
    ('2024-01-31', 1, '2024-02-29'),
    ('2026-12-31', 1, '2027-01-31'),
    ('2024-02-29', 12, '2025-02-28'),
])
def test_add_months_calendar_boundaries(start, months, expected):
    assert service.add_months(date.fromisoformat(start), months) == date.fromisoformat(expected)


@pytest.mark.parametrize(('period', 'expected'), [
    ('week', date(2026, 1, 8)), ('month', date(2026, 2, 1)), ('year', date(2027, 1, 1)),
])
def test_next_billing_date(period, expected):
    assert service.next_billing_date(date(2026, 1, 1), period) == expected


def test_unknown_period_raises():
    with pytest.raises(ValueError, match='Unknown period: day'):
        service.next_billing_date(date(2026, 1, 1), 'day')


@pytest.mark.parametrize(('rows', 'expected'), [
    ([], 0.0),
    ([sub(10), sub(50, status='deleted'), sub(70, status='paused')], 10.0),
    ([sub(100, 'week'), sub(300)], 800.0),
    ([sub(0.105), sub(0.105)], 0.21),
])
def test_total_and_input_immutability(rows, expected):
    before = deepcopy(rows)
    assert service.calculate_expenses(rows, date(2026, 1, 1), date(2026, 1, 31)) == expected
    assert rows == before


def test_only_active_rows_invoke_charge_counter():
    first, last = date(2026, 1, 1), date(2026, 1, 31)
    rows = [sub(7), sub(9, 'week'), sub(status='paused'), sub(status='deleted')]
    before = deepcopy(rows)
    with patch.object(service, 'count_charges_in_range', side_effect=[2, 3]) as count:
        assert service.calculate_expenses(rows, first, last) == 41.0
    assert count.call_args_list == [call(first, 'month', first, last),
                                    call(first, 'week', first, last)]
    assert rows == before


def test_invalid_range_neither_counts_nor_changes_input():
    rows = [sub()]
    before = deepcopy(rows)
    with patch.object(service, 'count_charges_in_range') as count:
        with pytest.raises(service.InvalidDateRangeError, match='date_from'):
            service.calculate_expenses(rows, date(2026, 2, 1), date(2026, 1, 1))
        count.assert_not_called()
    assert rows == before


def test_count_invalid_range_raises():
    with pytest.raises(service.InvalidDateRangeError, match='date_from'):
        service.count_charges_in_range(date(2026, 1, 1), 'month',
                                       date(2026, 2, 1), date(2026, 1, 1))
