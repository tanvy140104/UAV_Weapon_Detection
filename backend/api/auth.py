"""JSON-only login, session information, logout and password change."""
import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from backend.security import client_ip, csrf_token, security_settings
from backend.services.auth_service import AuthError, auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


async def read_fields(request, expected):
    if request.headers.get("content-type", "").split(";")[0].lower() != "application/json":
        raise HTTPException(415, "Send application/json")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 2048:
            raise HTTPException(413, "Authentication request too large")
        body.extend(chunk)
    try:
        fields = json.loads(body)
        if not isinstance(fields, dict) or set(fields) != set(expected):
            raise ValueError()
        if any(not isinstance(value, str) or len(value) > 128 or "\x00" in value for value in fields.values()):
            raise ValueError()
        return fields
    except (ValueError, TypeError, UnicodeError):
        # Never include submitted passwords in validation errors.
        raise HTTPException(400, "Invalid authentication request") from None


def clear_cookie(response):
    settings = security_settings()
    response.delete_cookie(settings.cookie_name, path="/", secure=settings.secure_cookie, httponly=True, samesite="strict")


@router.post("/login")
async def login(request: Request):
    fields = await read_fields(request, {"username", "password"})
    settings = security_settings()
    try:
        raw, user = await run_in_threadpool(auth_service.login, fields["username"], fields["password"],
                                          client_ip(request), request.cookies.get(settings.cookie_name))
    except AuthError as error:
        response = JSONResponse({"detail": error.detail}, status_code=error.status_code)
        if error.status_code == 429:
            response.headers["Retry-After"] = "900"
        return response
    response = JSONResponse({"user": {"username": user["username"], "role": user["role"]}, "csrf_token": csrf_token(raw)})
    response.set_cookie(settings.cookie_name, raw, max_age=settings.session_hours * 3600,
                        path="/", secure=settings.secure_cookie, httponly=True, samesite="strict")
    return response


@router.get("/me")
def me(request: Request):
    user = request.state.user
    return {"user": {"username": user["username"], "role": user["role"]},
            "expires_at": user["expires_at"].isoformat(),
            "csrf_token": csrf_token(request.cookies[security_settings().cookie_name])}


@router.post("/logout")
def logout(request: Request):
    auth_service.logout(request.state.auth_token_hash)
    response = JSONResponse({"status": "signed_out"})
    clear_cookie(response)
    return response


@router.post("/password")
async def change_password(request: Request):
    fields = await read_fields(request, {"current_password", "new_password"})
    try:
        await run_in_threadpool(auth_service.change_password, request.state.user["user_id"],
                               fields["current_password"], fields["new_password"])
    except AuthError as error:
        raise HTTPException(error.status_code, error.detail) from None
    except ValueError:
        raise HTTPException(400, "New password must contain 12-128 characters") from None
    response = JSONResponse({"status": "password_changed", "sign_in_again": True})
    clear_cookie(response)
    return response
