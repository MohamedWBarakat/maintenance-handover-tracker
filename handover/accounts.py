"""Optional loopback HTTP Basic accounts, configured at startup."""

import base64, hmac, os


def accounts():
    user = os.environ.get("HANDOVER_EMPLOYEE")
    lead = os.environ.get("HANDOVER_SUPERVISOR")
    if user is None and lead is None:
        return {}
    if not user or not lead or user == lead or min(len(user), len(lead)) < 12:
        raise ValueError(
            "Configure both roles with distinct passwords of at least 12 characters."
        )
    return {"employee": user, "supervisor": lead}


def authenticate(header, users):
    try:
        scheme, value = header.split(" ", 1)
        name, password = base64.b64decode(value, validate=True).decode().split(":", 1)
        if (
            scheme.lower() == "basic"
            and name in users
            and hmac.compare_digest(password.encode(), users[name].encode())
        ):
            return name
    except (ValueError, UnicodeError):
        pass
    return None
