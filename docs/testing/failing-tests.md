# Список падающих тестов с причинами

Дата прогона: 17.12.2026. Список составлен из [full.xml](artifacts/full.xml); полный вывод assertions — в [full.txt](artifacts/full.txt). Все 21 падение — обычные FAIL, без xfail/skip. Подробные шаги, ожидаемые результаты и рекомендации — в [отчете о дефектах](defect-report.md).

Во всех строках исходный файл — [tests/test_defects.py](../../tests/test_defects.py). Node ID можно передать pytest целиком в кавычках. В assertions вида `(код, флаг)` флаг показывает, совпало ли состояние БД со снимком до запроса; `False` означает фактическое изменение данных.

| № | Полный node ID | Дефект | Фактическое падение (из JUnit) | Причина |
| ---: | --- | --- | --- | --- |
| 1 | `tests/test_defects.py::test_DEF_01_billing_keeps_original_calendar_day[month-early]` | DEF-01 | `assert 100.0 == 0` | Последовательный сдвиг использует уже укороченный день вместо исходного. |
| 2 | `tests/test_defects.py::test_DEF_01_billing_keeps_original_calendar_day[month-anchor]` | DEF-01 | `assert 0.0 == 100` | Последовательный сдвиг использует уже укороченный день вместо исходного. |
| 3 | `tests/test_defects.py::test_DEF_01_billing_keeps_original_calendar_day[leap-early]` | DEF-01 | `assert 100.0 == 0` | Последовательный сдвиг использует уже укороченный день вместо исходного. |
| 4 | `tests/test_defects.py::test_DEF_01_billing_keeps_original_calendar_day[leap-anchor]` | DEF-01 | `assert 0.0 == 100` | Последовательный сдвиг использует уже укороченный день вместо исходного. |
| 5 | `tests/test_defects.py::test_DEF_01_calendar_anchor_is_preserved_in_api` | DEF-01 | `assert 0.0 == 100.0` | Последовательный сдвиг использует уже укороченный день вместо исходного. |
| 6 | `tests/test_defects.py::test_DEF_02_deleted_subscription_cannot_be_restored_by_status_patch` | DEF-02 | `Failed: DID NOT RAISE SubscriptionNotFoundError` | Проверка владельца не исключает status=deleted; PATCH перезаписывает его. |
| 7 | `tests/test_defects.py::test_DEF_02_deleted_subscription_stays_deleted_via_api` | DEF-02 | `assert (200, False) == (404, True)` | Проверка владельца не исключает status=deleted; PATCH перезаписывает его. |
| 8 | `tests/test_defects.py::test_DEF_03_malformed_signed_jwt_is_401_not_200_or_500[missing-exp]` | DEF-03 | `assert 200 == 401` | Не требуются обязательные claims, KeyError/ValueError не обрабатываются. |
| 9 | `tests/test_defects.py::test_DEF_03_malformed_signed_jwt_is_401_not_200_or_500[missing-jti]` | DEF-03 | `assert 500 == 401` | Не требуются обязательные claims, KeyError/ValueError не обрабатываются. |
| 10 | `tests/test_defects.py::test_DEF_03_malformed_signed_jwt_is_401_not_200_or_500[missing-sub]` | DEF-03 | `assert 500 == 401` | Не требуются обязательные claims, KeyError/ValueError не обрабатываются. |
| 11 | `tests/test_defects.py::test_DEF_03_malformed_signed_jwt_is_401_not_200_or_500[invalid-sub]` | DEF-03 | `assert 500 == 401` | Не требуются обязательные claims, KeyError/ValueError не обрабатываются. |
| 12 | `tests/test_defects.py::test_DEF_04_token_subject_must_reference_existing_user[list]` | DEF-04 | `assert (200, True) == (401, True)` | get_current_user не проверяет наличие пользователя в хранилище. |
| 13 | `tests/test_defects.py::test_DEF_04_token_subject_must_reference_existing_user[create]` | DEF-04 | `assert (201, False) == (401, True)` | get_current_user не проверяет наличие пользователя в хранилище. |
| 14 | `tests/test_defects.py::test_DEF_04_token_subject_must_reference_existing_user[analytics]` | DEF-04 | `assert (200, True) == (401, True)` | get_current_user не проверяет наличие пользователя в хранилище. |
| 15 | `tests/test_defects.py::test_DEF_05_passwords_different_after_72_bytes_cannot_authenticate_same_account[ascii]` | DEF-05 | `assert 200 == 401` | bcrypt 4.0.1 сравнивает только первые 72 UTF-8-байта пароля. |
| 16 | `tests/test_defects.py::test_DEF_05_passwords_different_after_72_bytes_cannot_authenticate_same_account[utf8]` | DEF-05 | `assert 200 == 401` | bcrypt 4.0.1 сравнивает только первые 72 UTF-8-байта пароля. |
| 17 | `tests/test_defects.py::test_DEF_06_max_date_range_does_not_overflow[week]` | DEF-06 | `assert 500 == 200` | После последнего платежа вычисляется дата за пределами date.max. |
| 18 | `tests/test_defects.py::test_DEF_06_max_date_range_does_not_overflow[month]` | DEF-06 | `assert 500 == 200` | После последнего платежа вычисляется дата за пределами date.max. |
| 19 | `tests/test_defects.py::test_DEF_06_max_date_range_does_not_overflow[year]` | DEF-06 | `assert 500 == 200` | После последнего платежа вычисляется дата за пределами date.max. |
| 20 | `tests/test_defects.py::test_DEF_07_nonfinite_amount_is_rejected_without_persisting[Infinity]` | DEF-07 | `assert (201, False) == (400, True)` | Field(gt=0) не запрещает inf; запись и счетчик успевают измениться. |
| 21 | `tests/test_defects.py::test_DEF_07_nonfinite_amount_is_rejected_without_persisting[1e309]` | DEF-07 | `assert (201, False) == (400, True)` | Field(gt=0) не запрещает inf; запись и счетчик успевают измениться. |

Контрольное подмножество без метки defect: **145 passed, 21 deselected**. Полный набор: **145 passed, 21 failed**. Успех подмножества не заменяет полную приемку.
