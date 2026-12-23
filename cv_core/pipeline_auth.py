"""
The bearer token a service asks for on the routes other services call: gofer's clocks and flows,
data-platform, the ops dashboard. Separate from Clerk, which signs people in.

A FastAPI dependency: `Depends(verify_pipeline_token)`. The token is `PIPELINE_API_TOKEN` in the
environment, read on each request.
"""

from __future__ import annotations

import os

from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

security = HTTPBearer()


def verify_pipeline_token(
    credentials: HTTPAuthorizationCredentials = Security(security),
) -> str:
    """The token, once it matches ours. Raises HTTPException: 401 for a wrong one, 500 when the
    service has none set."""
    expected = os.getenv("PIPELINE_API_TOKEN")
    if not expected:
        raise HTTPException(
            status_code=500,
            detail="Server misconfigured: PIPELINE_API_TOKEN not set",
        )

    if credentials.credentials != expected:
        raise HTTPException(
            status_code=401,
            detail="Invalid pipeline authentication token",
        )

    return credentials.credentials
