
import os
import base64
import binascii
import secrets

from fastapi import Request
from starlette.responses import JSONResponse


def install_auth(app):
    username = os.getenv("APP_USERNAME", "")
    password = os.getenv("APP_PASSWORD", "")

    on_render = os.getenv("RENDER", "").lower() == "true"

    auth_required = (
        on_render
        or os.getenv("APP_AUTH_ENABLED", "false").lower() == "true"
    )

    if auth_required and (not username or not password):
        raise RuntimeError(
            "Authentication credentials are missing."
        )

    @app.middleware("http")
    async def authentication_middleware(request: Request, call_next):

        if not auth_required:
            return await call_next(request)

        if request.url.path == "/health" and request.method == "GET":
            return JSONResponse({"status": "ok"})

        authorization = request.headers.get("Authorization", "")
        scheme, _, token = authorization.partition(" ")

        valid = False

        if scheme.lower() == "basic" and token:
            try:
                decoded = base64.b64decode(
                    token, validate=True
                ).decode("utf-8")

                supplied_user, separator, supplied_password = (
                    decoded.partition(":")
                )

                user_valid = secrets.compare_digest(
                    supplied_user.encode("utf-8"),
                    username.encode("utf-8")
                )

                password_valid = secrets.compare_digest(
                    supplied_password.encode("utf-8"),
                    password.encode("utf-8")
                )

                valid = bool(
                    separator and user_valid and password_valid
                )

            except (ValueError, UnicodeError, binascii.Error):
                valid = False

        if valid:
            return await call_next(request)

        return JSONResponse(
            status_code=401,
            content={"detail": "Authentication required"},
            headers={
                "WWW-Authenticate": 'Basic realm="CNC MachineCare"',
                "Cache-Control": "no-store"
            }
        )
