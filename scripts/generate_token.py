import argparse
import datetime as dt
import os
import jwt


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate local JWT access token for testing")
    parser.add_argument("--role", default="user", choices=["user", "admin"], help="Token role claim")
    parser.add_argument("--sub", default="borrower-1", help="Subject / user identifier")
    parser.add_argument("--expired", action="store_true", help="Generate an already-expired token")
    parser.add_argument("--bad-secret", action="store_true", help="Sign with a wrong secret")
    parser.add_argument("--bad-aud", action="store_true", help="Use invalid audience")
    parser.add_argument("--bad-iss", action="store_true", help="Use invalid issuer")
    args = parser.parse_args()

    secret = os.environ.get("JWT_SECRET", "dev-secret-change-in-runtime")
    if args.bad_secret:
        secret = "wrong-secret-key"

    issuer = os.environ.get("JWT_ISSUER", "scm-4266-auth")
    audience = os.environ.get("JWT_AUDIENCE", "scm-4266-api")
    if args.bad_iss:
        issuer = "wrong-issuer"
    if args.bad_aud:
        audience = "wrong-audience"

    now = dt.datetime.now(dt.timezone.utc)
    exp = now - dt.timedelta(minutes=5) if args.expired else now + dt.timedelta(hours=2)

    payload = {
        "sub": args.sub,
        "role": args.role,
        "iss": issuer,
        "aud": audience,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, secret, algorithm="HS256")
    print(token)


if __name__ == "__main__":
    main()
