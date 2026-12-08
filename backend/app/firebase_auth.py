
import os

import firebase_admin
from firebase_admin import auth as firebase_auth
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


FIREBASE_PROJECT_ID = os.getenv(
    "FIREBASE_PROJECT_ID",
    "smart-form-login-management",
)

# Firebase Admin SDKの初期化
try:
    firebase_admin.get_app()
except ValueError:
    firebase_admin.initialize_app(
        options={"projectId": FIREBASE_PROJECT_ID}
    )


bearer_scheme = HTTPBearer(auto_error=False)


async def require_totp_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    """Firebase IDトークンとTOTP認証を検証する"""

    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        decoded_token = firebase_auth.verify_id_token(
            credentials.credentials,
            check_revoked=True,
        )

    except Exception as e:
        print(f"Firebase token verification failed: {type(e).__name__}: {e}")
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    firebase_claim = decoded_token.get("firebase", {})

    if firebase_claim.get("sign_in_second_factor") != "totp":
        raise HTTPException(
            status_code=403,
            detail="TOTP authentication required",
        )

    return decoded_token
