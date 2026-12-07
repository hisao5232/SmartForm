
import os

from fastapi import Header, HTTPException
from google.auth.transport import requests
from google.oauth2 import id_token


TASK_SERVICE_ACCOUNT = (
    "smartform-tasks@smartform-app-2026.iam.gserviceaccount.com"
)

BACKEND_URL = os.getenv(
    "BACKEND_URL",
    "https://smartform-backend-lvsgl2wxtq-an.a.run.app"
).rstrip("/")


async def verify_cloud_task(
    authorization: str | None = Header(default=None),
):
    """Cloud TasksからのOIDCトークンを検証する"""

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Cloud Tasks authentication required",
        )

    token = authorization.split(" ", 1)[1]

    try:
        claims = id_token.verify_oauth2_token(
            token,
            requests.Request(),
            audience=BACKEND_URL,
        )

        # 専用サービスアカウントから発行されたトークンか確認
        if claims.get("email") != TASK_SERVICE_ACCOUNT:
            raise HTTPException(
                status_code=403,
                detail="Invalid service account",
            )

        if claims.get("email_verified") is not True:
            raise HTTPException(
                status_code=403,
                detail="Service account email is not verified",
            )

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Invalid Cloud Tasks token",
        )

    return claims
