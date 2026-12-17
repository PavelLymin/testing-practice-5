# Чек-лист приемочного тестирования

Объект: Subscription Manager API, префикс `/api/v1`. Дата: 17.12.2026.

Каждая строка задает предусловия/данные, действия и проверяемый результат. `PASS` и `FAIL` — фактические результаты итогового автопрогона, а не отметки о наличии теста. FAIL связан с DEF-* в [отчете](defect-report.md). Подробные node ID всех 21 падений вынесены в [перечень](failing-tests.md).

Общие предусловия: отдельное пустое InMemoryStore для каждого теста; приложение создано через `create_app`; для защищенных действий сначала выполнены регистрация и вход. Тестовые учетные записи — `user@example.com` и `other@example.com`, пароль `password123`. Базовая подписка: Netflix, 10.00, month, 2026-01-01. Даты и суммы в эталонах заданы явно.

Снимок БД означает глубокую копию всех сохраненных пользователей, подписок, blacklist и обоих счетчиков ID. При каждом отказе ожидается равенство снимков до и после. Для успешного изменения сравнивается точный ожидаемый снимок. В проверках вызовов spy выполняет настоящий метод; «не вызывается» означает отсутствие вызова, а не проверку HTTP-кода.

## Регистрация, вход и сессии

Автоматизация: [test_auth_api.py](../../tests/test_auth_api.py), [test_auth_service.py](../../tests/test_auth_service.py), [test_defects.py](../../tests/test_defects.py).

| ID / требование | Предусловия и действия | Ожидаемые результаты, данные и вызовы | Факт / автотест |
| --- | --- | --- | --- |
| AUTH-01 / FR-01 | Новая почта; POST auth/register; отдельно пароль длиной ровно 8 символов | 201, точное сообщение; одна запись и один новый ID; реальный bcrypt-хеш принимает исходный пароль, отвергает другой; `register_user` и `add_user` по одному вызову с точными данными | PASS — `test_registration_persists_verifiable_hash_and_hides_password` |
| AUTH-02 / RLR-01/02 | Отсутствующий email/пароль, невалидная почта, пароль 7 символов, null или число; POST register | 400, структурированный `detail` с loc/msg/type; сервис регистрации не вызван, полный снимок БД совпадает | PASS — `test_invalid_registration_does_not_call_service_or_change_db` |
| AUTH-03 / FR-01 | Зарегистрировать пользователя; повторить email с другим паролем | 400 `Email already exists`; исходный хеш и ID сохранены; нет хеширования, выделения ID и вставки | PASS — `test_duplicate_registration_preserves_hash_record_and_sequences`, unit `test_duplicate_does_not_hash_allocate_id_or_insert` |
| AUTH-04 / FR-02 | Существующий пользователь; POST login с правильным паролем | 200; только access_token/token_type; подпись JWT валидна, sub совпадает с ID, exp соответствует настройке, jti непустой; аутентификация и выпуск токена по одному вызову; БД не меняется | PASS — `test_login_issues_signed_expiring_token_for_saved_user_without_db_writes` |
| AUTH-05 / FR-02 | Неверный пароль существующего пользователя или неизвестная почта; POST login | 401 `Invalid email or password`; токен не выпускается, БД не меняется; неизвестный email не вызывает `verify_password` | PASS — `test_bad_credentials_do_not_issue_token_or_write_db`, unit `test_unknown_email_does_not_verify_password_or_write` |
| AUTH-06 / FR-02 | GET auth/me с действующим JWT | 200; точные ID и email из хранилища; без пароля и хеша; БД не меняется | PASS — `test_me_returns_saved_user_without_password_and_without_writes` |
| AUTH-07 / NFR-04 | Существуют записи-приманки; обратиться ко всем 7 защищенным операциям без токена, с Basic и с `Bearer garbage` | Всего 21 комбинация: 401; бизнес-методы создания/просмотра/изменения/удаления, расчета и отзыва не вызваны; ни одна запись или счетчик не меняется | PASS — `test_protected_routes_reject_invalid_auth_without_business_calls_or_db_changes` |
| AUTH-08 / NFR-04 | JWT с прошедшим exp; GET me | 401 `Token expired`; БД без изменений | PASS — `test_invalid_jwt_is_rejected_without_writes[expired]` |
| AUTH-09 / NFR-04 | JWT, подписанный другим ключом; GET me | 401 `Invalid token`; БД без изменений | PASS — `test_invalid_jwt_is_rejected_without_writes[bad-signature]` |
| AUTH-10 / FR-06 | Два входа одного пользователя; POST logout с первым JWT, затем повторное использование и повторный logout | 200 `Logged out`, blacklist пополняется только первым jti; повторные действия 401 `Token revoked`; второй JWT работает; `revoke_token` вызван один раз | PASS — `test_logout_revokes_only_current_session_and_repeated_logout_is_read_only` |
| AUTH-11 / FR-02, NFR-04 | Корректная подпись, но поочередно отсутствует exp/jti/sub либо sub не является числом; GET me | Каждый случай — 401 с JSON detail, без необработанных 500 и изменений БД | FAIL — DEF-03, `test_DEF_03_malformed_signed_jwt_is_401_not_200_or_500` |
| AUTH-12 / NFR-04 | Подписанный JWT с sub=999, такого пользователя нет; GET/POST subscriptions и GET analytics | 401; не создаются подписки несуществующего владельца; чтение не считается авторизованным | FAIL — DEF-04, `test_DEF_04_token_subject_must_reference_existing_user` |
| AUTH-13 / FR-01/02 | Зарегистрировать пароль из 72 ASCII-байт + X; войти с тем же префиксом + Y; повторить с 36 буквами «я» (72 UTF-8-байта) | Регистрация явно отклонена с 400 без изменений либо другой пароль дает 401; разные полные пароли не считаются одинаковыми | FAIL — DEF-05, `test_DEF_05_passwords_different_after_72_bytes_cannot_authenticate_same_account` |

## Подписки и контроль доступа

Автоматизация: [test_api.py](../../tests/test_api.py), [test_subscriptions_service.py](../../tests/test_subscriptions_service.py), [test_defects.py](../../tests/test_defects.py).

| ID / требование | Предусловия и действия | Ожидаемые результаты, данные и вызовы | Факт / автотест |
| --- | --- | --- | --- |
| SUB-01 / FR-03 | POST subscriptions для week, month, year | 201; все поля ответа соответствуют записи; правильный user_id, status=active; один ID и одна вставка; сервис получает точные аргументы | PASS — `test_create_persists_exact_subscription_and_delegates_once` |
| SUB-02 / FR-03 | Создать подписку без start_date и отдельно с null; текущая дата зафиксирована 2026-07-17 | 201; start_date=2026-07-17 и в ответе, и в БД | PASS — `test_default_start_date_is_today` |
| SUB-03 / RLR-02 | Пустое/null название, amount=0/-1/abc/null, несуществующая дата 2026-02-30 | 400; сервис не вызван; полный снимок БД не изменился | PASS — `test_invalid_create_schema_does_not_call_service_or_write` |
| SUB-04 / RLR-02 | Поочередно не передавать title, amount, period | 400 с указанием конкретного отсутствующего поля; нет вызова сервиса и записи | PASS — `test_missing_required_create_field_does_not_write` |
| SUB-05 / FR-03 | POST с period=day, пустой строкой и MONTH | 400 с перечислением допустимых периодов; `next_subscription_id` и `add_subscription` не вызываются; БД совпадает со снимком | PASS — `test_invalid_period_does_not_allocate_id_or_insert` |
| SUB-06 / FR-04, NFR-04 | У владельца есть active, paused, deleted; у другого пользователя есть своя запись; GET subscriptions | 200; точный список только собственных active/paused, без deleted и чужих; `list_subscriptions` получает ID владельца; чтение не меняет БД | PASS — `test_list_contains_only_own_active_and_paused_without_writes` |
| SUB-07 / FR-04 | PATCH active→paused→active | 200; изменяется только status; ID, владелец, сумма, период, дата и счетчики сохранены; точные аргументы `update_status` | PASS — `test_patch_changes_only_status_and_calls_service` |
| SUB-08 / FR-04 | Повторный PATCH active→active; unit также paused→paused | 200; запись остается прежней, не появляется дополнительная запись | PASS — `test_patch_changes_only_status_and_calls_service`, unit `test_update_changes_only_status` |
| SUB-09 / RLR-02 | PATCH со status=deleted/пустая строка/PAUSED/null | 400; `update_status` не вызывается, данные не меняются | PASS — `test_invalid_status_does_not_call_service_or_mutate` |
| SUB-10 / NFR-04 | PATCH и DELETE ID=999, отсутствующего в хранилище | 404 `Subscription not found`; все данные и счетчики неизменны | PASS — `test_missing_or_foreign_subscription_returns_404_and_preserves_entire_db[missing-*]` |
| SUB-11 / NFR-04 | Второй пользователь делает PATCH и DELETE существующей чужой подписки | 404 без раскрытия данных; запись первого пользователя и вся БД неизменны | PASS — `test_missing_or_foreign_subscription_returns_404_and_preserves_entire_db[foreign-*]` |
| SUB-12 / FR-04 | DELETE собственной подписки, затем GET списка | 200, status=deleted; запись физически сохранена со всеми прочими полями; из списка исключена; `soft_delete` вызывается один раз | PASS — `test_delete_keeps_full_record_and_hides_it_from_list` |
| SUB-13 / принятое правило удаления | Удалить подписку, затем PATCH status=active | 404, статус остается deleted, запись не возвращается в список/расчет; правило требует согласования при наличии функции восстановления | FAIL — DEF-02, `test_DEF_02_deleted_subscription_stays_deleted_via_api` и unit-воспроизведение |
| SUB-14 / RLR-01/02 | PATCH/DELETE с `not-an-id` в пути | 400 с loc=path/subscription_id; бизнес-методы не вызваны; БД не меняется | PASS — `test_invalid_path_id_does_not_call_service_or_change_db` |
| SUB-15 / RLR-01/02 | Поврежденный JSON и отсутствующее тело для register/login/create/PATCH | 400 с массивом detail; ни один соответствующий сервис не вызван; состояние не изменилось | PASS — `test_invalid_json_does_not_reach_business_logic_or_write` |
| SUB-16 / корректность суммы | POST с amount="Infinity" и "1e309" (валидные JSON-строки) | 400; нет бесконечных сумм в БД, новых записей и сдвига счетчика | FAIL — DEF-07, `test_DEF_07_nonfinite_amount_is_rejected_without_persisting` |

## Аналитика и календарь

Автоматизация: [test_analytics_api.py](../../tests/test_analytics_api.py), [test_analytics_service.py](../../tests/test_analytics_service.py), [test_defects.py](../../tests/test_defects.py).

| ID / требование | Предусловия и действия | Ожидаемые результаты, данные и вызовы | Факт / автотест |
| --- | --- | --- | --- |
| ANA-01 / FR-05 | Нет подписок; запрос января 2026 | 200, исходные date_from/date_to, total_expenses=0.0; БД без изменений | PASS — `test_analytics_empty_store_is_zero` |
| ANA-02 / FR-05, NFR-04 | Свои: 100/week с 01.01 и 300/month с 01.01; дополнительно paused, deleted, будущая и чужая подписки; запрос января | Ровно 800.0: 5×100+300; прочие не учитываются; хранилище выбирается по владельцу, сервис получает точные записи/даты; БД не меняется | PASS — `test_analytics_uses_only_own_active_subscriptions_and_does_not_mutate_db` |
| ANA-03 / FR-05 | Запрос одного дня 08.01 при week с 01.01; отдельно 09.01 | 100.0 и 0.0 соответственно; обе границы включены; состояние не меняется | PASS — `test_single_day_range_has_inclusive_boundaries` |
| ANA-04 / FR-05 | Month с 01.01 за полный год; year с 15.06.2025 за 2026 | Количество платежей 12 и 1; эталоны рассчитаны вручную | PASS — unit `test_count_charges_manual_oracle` |
| ANA-05 / FR-05 | Начало подписки после конца периода или платеж до date_from | 0 платежей/расходов; входные словари не изменяются | PASS — `test_count_charges_manual_oracle`, `test_total_and_input_immutability`, ANA-02 |
| ANA-06 / FR-05 | Две месячные суммы 0.105 в январе | Итог 0.21 после суммирования; входные данные неизменны | PASS — unit `test_total_and_input_immutability` |
| ANA-07 / RLR-01 | date_from > date_to при наличии подписок | 400 с точным сообщением; счетчик списаний не вызывается; БД/входные данные не изменяются | PASS — `test_reversed_range_returns_business_error_without_changes`, unit `test_invalid_range_neither_counts_nor_changes_input` |
| ANA-08 / RLR-01/02 | Неверный формат даты, 30 февраля, отсутствующие обязательные query-параметры | 400 с массивом detail; расчет не вызывается; БД без изменений | PASS — `test_invalid_query_does_not_calculate_or_change_db` |
| ANA-09 / календарные границы | Разовый сдвиг 31.01→февраль обычного/високосного года, декабрь→январь, 29.02→следующий год | Даты 28/29.02, 31.01, 28.02 соответственно; корректно меняется год | PASS — unit `test_add_months_calendar_boundaries` |
| ANA-10 / FR-05, исходный день | Month с 31.01.2026; отдельные запросы 28.03 и 31.03 | На 28.03 — 0, на 31.03 — 100; укороченный февраль не сдвигает все последующие платежи | FAIL — DEF-01, `test_DEF_01_billing_keeps_original_calendar_day[month-*]`, API-воспроизведение |
| ANA-11 / FR-05, исходный день | Year с 29.02.2024; отдельные запросы 28.02.2028 и 29.02.2028 | На 28.02 — 0, на 29.02 — 100; в високосном году восстанавливается 29 число | FAIL — DEF-01, `test_DEF_01_billing_keeps_original_calendar_day[leap-*]` |
| ANA-12 / RLR-01, FR-05 | Для каждого week/month/year создать подписку с датой 9999-12-31; запросить тот же день | 200, ровно один платеж 100.0; нет расчета за пределами поддерживаемого диапазона; БД не меняется | FAIL — DEF-06, `test_DEF_06_max_date_range_does_not_overflow` |

## Сквозные приемочные сценарии

Автоматизация: [test_acceptance.py](../../tests/test_acceptance.py). Действия выполняются только через публичные маршруты; хранилище используется для независимой сверки результатов.

| ID | Предусловия и последовательность | Ожидаемые результаты | Факт / автотест |
| --- | --- | --- | --- |
| SYS-01 | Зарегистрироваться → войти → создать 100/week и 300/month с 01.01 → аналитика → пауза weekly → аналитика → возобновление → аналитика → удалить monthly → список/аналитика → logout → попытки создать/PATCH/DELETE/аналитика | Январские итоги последовательно 800→300→800→500; реальные статусы в БД; deleted физически сохранена; после logout все 4 операции дают 401, полный снимок остается прежним | PASS — `test_subscription_lifecycle_pause_resume_delete_and_logout` |
| SYS-02 | Два пользователя регистрируются и создают свои подписки; каждый смотрит список/аналитику и пытается изменить/удалить чужую запись | У каждого только свои данные и расходы (500/300); все чужие PATCH/DELETE дают 404; ни одна попытка не меняет снимок БД | PASS — `test_two_users_cannot_read_change_delete_or_count_each_others_subscriptions` |
| SYS-03 | Зарегистрироваться/войти → неуспешный create с day → успешный create с week → аналитика | Отказ 400 не меняет БД и счетчик; успешная запись имеет ID=1 и сумму 100; аналитика января=500 | PASS — `test_failed_create_does_not_affect_next_successful_operation` |

Всего 44 строки чек-листа, часть строк разворачивается в несколько параметризованных автотестов. Непроверенные области: SQL-транзакции (SQL-БД отсутствует), конкурентность, нагрузка, перезапуск, доступность развернутого сервиса по сети. Для их оценки нужен отдельный стенд и согласованные нефункциональные требования; в результаты PASS они не включены.
