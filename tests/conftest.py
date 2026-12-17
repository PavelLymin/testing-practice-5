"""Изолированное хранилище, настоящий API и инструменты проверки побочных эффектов."""
from copy import deepcopy
from unittest.mock import Mock, create_autospec

import pytest
from fastapi.testclient import TestClient

from app.db.memory import InMemoryStore
from app.dependencies import get_store
from app.main import create_app
from tests.helpers import EMAIL, PASSWORD, SUBSCRIPTION


@pytest.fixture
def store():
    return InMemoryStore()


@pytest.fixture
def mock_store():
    """Строгий mock для юнит-тестов: неизвестные методы запрещены."""
    return create_autospec(InMemoryStore, instance=True, spec_set=True)


@pytest.fixture
def snapshot(store):
    # В учебном проекте нет SQL: проверяем ВСЕ состояние имитации БД,
    # включая счетчики ID и blacklist. deepcopy исключает сравнение ссылок.
    # Spy-методы, установленные на экземпляр, не являются данными БД.
    return lambda: deepcopy({key: value for key, value in vars(store).items()
                             if not callable(value)})


@pytest.fixture
def spy(monkeypatch):
    def install(target, name):
        wrapped = Mock(wraps=getattr(target, name))
        monkeypatch.setattr(target, name, wrapped)
        return wrapped
    return install


@pytest.fixture
def application(store):
    app = create_app()
    app.dependency_overrides[get_store] = lambda: store
    yield app
    app.dependency_overrides.clear()


@pytest.fixture
def client(application):
    with TestClient(application) as test_client:
        yield test_client


@pytest.fixture
def http_client(application):
    # Для воспроизведения дефектов видим HTTP 500. Остальные API-тесты
    # сразу пробрасывают необработанные исключения приложения.
    with TestClient(application, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def register_user(client, store):
    def register(email=EMAIL, password=PASSWORD):
        response = client.post('/api/v1/auth/register', json={
            'email': email, 'password': password,
        })
        assert response.status_code == 201, response.text
        assert response.json() == {'message': 'User registered successfully'}
        user = store.get_user_by_email(email)
        assert user is not None
        return user
    return register


@pytest.fixture
def login_user(client):
    def login(email=EMAIL, password=PASSWORD):
        response = client.post('/api/v1/auth/login', json={
            'email': email, 'password': password,
        })
        assert response.status_code == 200, response.text
        body = response.json()
        assert set(body) == {'access_token', 'token_type'}
        assert body['token_type'] == 'bearer'
        return {'Authorization': f"Bearer {body['access_token']}"}
    return login


@pytest.fixture
def auth_headers(register_user, login_user):
    register_user()
    return login_user()


@pytest.fixture
def other_headers(register_user, login_user):
    register_user('other@example.com')
    return login_user('other@example.com')


@pytest.fixture
def make_subscription(client, auth_headers):
    def create(headers=None, **changes):
        response = client.post('/api/v1/subscriptions',
                               headers=headers or auth_headers,
                               json={**SUBSCRIPTION, **changes})
        assert response.status_code == 201, response.text
        return response.json()
    return create
