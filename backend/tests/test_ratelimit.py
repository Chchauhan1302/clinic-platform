from unittest.mock import patch
from tests.conftest import SAMPLE_PUBLIC_CHECKUP, MOCK_PUBLIC_PREDICTION
from app.core.config import settings
from app.core import ratelimit


def test_public_checkup_is_rate_limited(client, monkeypatch):
    # Rate limiting is off by default in tests; turn it on just for this case.
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    ratelimit._hits.clear()
    try:
        with patch("app.routes.public.ml_service.predict_public", return_value=MOCK_PUBLIC_PREDICTION):
            codes = [client.post("/api/public/checkup", json=SAMPLE_PUBLIC_CHECKUP).status_code for _ in range(22)]
        assert codes.count(200) == 20      # limit is 20/minute
        assert 429 in codes                # further calls are throttled
    finally:
        ratelimit._hits.clear()
