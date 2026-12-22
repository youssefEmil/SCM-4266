import datetime as dt
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import jwt

BASE_URL = os.environ.get("SERVICE_A_URL", "http://127.0.0.1:8000")
JWT_SECRET = os.environ.get("JWT_SECRET")
if not JWT_SECRET:
    raise SystemExit("ERROR: Set JWT_SECRET before running E2E tests.")
ISSUER = os.environ.get("JWT_ISSUER", "scm-4266-auth")
AUDIENCE = os.environ.get("JWT_AUDIENCE", "scm-4266-api")


def make_token(role: str = "user", sub: str = "tester", expired: bool = False, bad_secret: bool = False) -> str:
    secret = "wrong-secret" if bad_secret else JWT_SECRET
    now = dt.datetime.now(dt.timezone.utc)
    exp = now - dt.timedelta(minutes=5) if expired else now + dt.timedelta(hours=1)
    payload = {
        "sub": sub,
        "role": role,
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def req(method: str, path: str, body: dict | str | None = None, headers: dict[str, str] | None = None) -> tuple[int, str]:
    hdrs = dict(headers or {})
    data: bytes | None = None
    if isinstance(body, dict):
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    elif isinstance(body, str):
        data = body.encode("utf-8")

    request = urllib.request.Request(f"{BASE_URL}{path}", data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(request, timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8")


def main() -> None:
    # 1. Health & WSDL
    code, out = req("GET", "/health")
    assert code == 200, f"Health failed: {code} {out}"

    code, wsdl = req("GET", "/soap?wsdl")
    assert code == 200 and "GetAvailabilityRequest" in wsdl, f"WSDL failed: {code}"

    # 2. SOAP valid & invalid resource
    soap_ok = """<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/"
                  xmlns:tns="http://scm-4266.local/availability/soap">
  <soapenv:Body>
    <tns:GetAvailabilityRequest>
      <tns:resourceId>4266-R1</tns:resourceId>
    </tns:GetAvailabilityRequest>
  </soapenv:Body>
</soapenv:Envelope>"""
    code, xml_out = req("POST", "/soap", soap_ok, {"Content-Type": "text/xml; charset=utf-8"})
    assert code == 200 and "<tns:remainingCapacity>4286</tns:remainingCapacity>" in xml_out, f"SOAP valid failed: {code} {xml_out}"

    soap_bad = soap_ok.replace("4266-R1", "INVALID-RES")
    code, xml_fault = req("POST", "/soap", soap_bad, {"Content-Type": "text/xml; charset=utf-8"})
    assert "Fault" in xml_fault, f"SOAP invalid did not return Fault: {code} {xml_fault}"

    # 3. JWT checks
    code, _ = req("GET", "/loans/LN-1")
    assert code == 401, f"Missing token should be 401, got {code}"

    code, _ = req("GET", "/loans/LN-1", headers={"Authorization": f"Bearer {make_token(bad_secret=True)}"})
    assert code == 401, f"Bad secret token should be 401, got {code}"

    code, _ = req("GET", "/loans/LN-1", headers={"Authorization": f"Bearer {make_token(expired=True)}"})
    assert code == 401, f"Expired token should be 401, got {code}"

    user_tok = make_token(role="user", sub="u1")
    admin_tok = make_token(role="admin", sub="a1")

    # Reset state as admin
    code, reset_out = req("POST", "/reset", headers={"Authorization": f"Bearer {admin_tok}"})
    assert code == 200, f"Reset failed: {code} {reset_out}"

    # 4. Business rule: max 3 active copies across titles for a borrower
    code, l1_raw = req(
        "POST",
        "/loans",
        {"borrower_id": "B-9", "resource_id": "4266-R1", "quantity": 2},
        {"Authorization": f"Bearer {user_tok}"},
    )
    assert code == 201, f"Loan 1 failed: {code} {l1_raw}"
    l1 = json.loads(l1_raw)
    assert l1["remaining_capacity"] == 4284, f"Expected remaining 4284, got {l1}"

    code, l2_raw = req(
        "POST",
        "/loans",
        {"borrower_id": "B-9", "resource_id": "4266-R2", "quantity": 2},
        {"Authorization": f"Bearer {user_tok}"},
    )
    assert code == 422, f"Expected 422 when exceeding 3 active copies, got {code} {l2_raw}"

    # 5. Non-admin forbidden on PUT and DELETE
    code, _ = req("PUT", f"/loans/{l1['loan_id']}", {"quantity": 1}, {"Authorization": f"Bearer {user_tok}"})
    assert code == 403, f"Non-admin PUT should be 403, got {code}"

    code, _ = req("DELETE", f"/loans/{l1['loan_id']}", headers={"Authorization": f"Bearer {user_tok}"})
    assert code == 403, f"Non-admin DELETE should be 403, got {code}"

    # 6. Admin PUT and DELETE and capacity restoration
    code, up_raw = req("PUT", f"/loans/{l1['loan_id']}", {"quantity": 1}, {"Authorization": f"Bearer {admin_tok}"})
    assert code == 200 and json.loads(up_raw)["remaining_capacity"] == 4285, f"Admin PUT failed: {code} {up_raw}"

    code, del_raw = req("DELETE", f"/loans/{l1['loan_id']}", headers={"Authorization": f"Bearer {admin_tok}"})
    assert code == 200 and json.loads(del_raw)["remaining_capacity"] == 4286, f"Admin DELETE failed: {code} {del_raw}"

    # Duplicate DELETE should fail (409) and keep capacity at 4286
    code, _ = req("DELETE", f"/loans/{l1['loan_id']}", headers={"Authorization": f"Bearer {admin_tok}"})
    assert code == 409, f"Duplicate DELETE should be 409, got {code}"

    print("ALL E2E CHECKS PASSED SUCCESSFULLY.")


if __name__ == "__main__":
    main()
