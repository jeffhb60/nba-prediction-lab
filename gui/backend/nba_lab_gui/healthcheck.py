"""Local process check; HTTPS uses normal hostname and CA verification."""
import json
import os
import ssl
from urllib.request import build_opener, HTTPSHandler, HTTPRedirectHandler, ProxyHandler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def main():
    origin = os.environ.get("NBA_LAB_HEALTH_ORIGIN", "http://127.0.0.1:8502")
    if origin not in ("http://127.0.0.1:8502", "https://localhost:8502"):
        raise SystemExit("Invalid healthcheck origin")
    context = ssl.create_default_context(cafile=os.environ.get("NBA_LAB_HEALTH_CA"))
    opener = build_opener(ProxyHandler({}), HTTPSHandler(context=context), NoRedirect())
    with opener.open(origin + "/healthz", timeout=3) as response:
        if response.status != 200 or json.load(response) != {"status": "ok"}:
            raise SystemExit("Healthcheck failed")


if __name__ == "__main__":
    main()
