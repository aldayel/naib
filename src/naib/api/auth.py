"""Access control: two shared access codes, two roles.

``LAWYER_ACCESS_CODE`` and ``STUDENT_ACCESS_CODE`` are optional settings. When both are
unset (local development) the API is open and every caller is a lawyer. When at least one
is set, every ``/api`` route needs ``Authorization: Bearer <code>`` and the code decides the
role. The browser's EventSource cannot send headers, so the events route alone also accepts
the code as the query parameter ``access``.

These are shared codes, not user accounts: the API knows a caller's role, not who they are.
"""

import hmac
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request, status
from pydantic import SecretStr

from naib.settings import Settings, get_settings

Role = Literal["lawyer", "student"]

UNAUTHORIZED_DETAIL = "رمز الدخول مفقود أو غير صحيح (access code missing or wrong)"
FORBIDDEN_DETAIL = "هذا الإجراء متاح للمحامي فقط (this action is for the lawyer role only)"


def _matches(expected: SecretStr | None, given: str) -> bool:
    """Constant-time comparison; an unset or empty code never matches."""
    if expected is None or not expected.get_secret_value() or not given:
        return False
    return hmac.compare_digest(expected.get_secret_value().encode(), given.encode())


def auth_required(settings: Settings) -> bool:
    """True when at least one access code is configured."""
    codes = (settings.lawyer_access_code, settings.student_access_code)
    return any(code is not None and code.get_secret_value() for code in codes)


def role_for_code(settings: Settings, code: str) -> Role | None:
    # Both comparisons always run, so timing does not tell which code was close.
    is_lawyer = _matches(settings.lawyer_access_code, code)
    is_student = _matches(settings.student_access_code, code)
    if is_lawyer:
        return "lawyer"
    return "student" if is_student else None


def _code_from(request: Request) -> str:
    scheme, _, code = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() == "bearer" and code.strip():
        return code.strip()
    if request.method == "GET" and request.url.path.endswith("/events"):
        return request.query_params.get("access", "")
    return ""


def current_role(request: Request, settings: Annotated[Settings, Depends(get_settings)]) -> Role:
    """The caller's role, or 401. With no code configured everyone is a lawyer."""
    if not auth_required(settings):
        return "lawyer"
    role = role_for_code(settings, _code_from(request))
    if role is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            UNAUTHORIZED_DETAIL,
            headers={"WWW-Authenticate": "Bearer"},
        )
    return role


RoleDep = Annotated[Role, Depends(current_role)]


def require_lawyer(role: RoleDep) -> None:
    """Dependency for the routes a student may not use (memo, approval, export)."""
    if role != "lawyer":
        raise HTTPException(status.HTTP_403_FORBIDDEN, FORBIDDEN_DETAIL)
