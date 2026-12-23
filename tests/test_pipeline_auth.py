"""The bearer token guard on the routes other services call."""

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from cv_core.pipeline_auth import verify_pipeline_token


def bearer(token: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


@pytest.mark.unit
def test_our_token_passes(monkeypatch):
    monkeypatch.setenv("PIPELINE_API_TOKEN", "token-123")
    assert verify_pipeline_token(bearer("token-123")) == "token-123"


@pytest.mark.unit
def test_another_token_is_refused(monkeypatch):
    monkeypatch.setenv("PIPELINE_API_TOKEN", "token-123")
    with pytest.raises(HTTPException) as refused:
        verify_pipeline_token(bearer("wrong-token"))
    assert (refused.value.status_code, refused.value.detail) == (401, "Invalid pipeline authentication token")


@pytest.mark.unit
def test_a_service_with_no_token_set_refuses_everyone(monkeypatch):
    monkeypatch.delenv("PIPELINE_API_TOKEN", raising=False)
    with pytest.raises(HTTPException) as refused:
        verify_pipeline_token(bearer("anything"))
    assert refused.value.status_code == 500
    assert "PIPELINE_API_TOKEN not set" in refused.value.detail
