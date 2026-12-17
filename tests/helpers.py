"""Детерминированные данные и независимые средства проверки тестов."""
from datetime import datetime, timedelta, timezone

import jwt

from app.core.config import settings

EMAIL = 'user@example.com'
PASSWORD = 'password123'
SUBSCRIPTION = {
    'title': 'Netflix', 'amount': 10.0, 'period': 'month',
    'start_date': '2026-01-01',
}


def signed_headers(user_id, *, remove=(), secret=None, **claims):
    """Токены отрицательных тестов без подмены проверки JWT в API.

    Некорректные claims моделируют ошибку доверенного издателя. Этот helper
    не означает, что клиент может подделать подпись без серверного секрета.
    """
    payload = {
        'sub': str(user_id), 'jti': 'test-jti',
        'exp': datetime.now(timezone.utc) + timedelta(minutes=5),
        **claims,
    }
    for key in remove:
        payload.pop(key)
    token = jwt.encode(payload, secret or settings.SECRET_KEY,
                       algorithm=settings.ALGORITHM)
    return {'Authorization': f'Bearer {token}'}
