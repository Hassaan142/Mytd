from __future__ import annotations

from enum import Enum


class JwtClaims(str, Enum):
    USER_ID = "uid"
    EMAIL = "email"
    ORGANIZATION_ID = "oid"
    IS_SUPERUSER = "su"
    ROLE = "role"
    ORGANIZATION_ADMIN_USER_ID = "oadmin"
    PERMISSIONS = "perms"
    TIMEZONE = "tz"
