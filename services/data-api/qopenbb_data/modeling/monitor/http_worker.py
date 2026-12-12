"""Read one internal response without importing the application or site packages."""

import json
import sys
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

_MAX = 16 * 1024 * 1024
_CODES = {
    "authentication",
    "entitlement",
    "missing_data",
    "throttling",
    "timeout",
    "invalid_response",
    "upstream",
    "too_large",
}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _error(error: HTTPError) -> str:
    status = {
        401: "authentication",
        403: "entitlement",
        404: "missing_data",
        408: "timeout",
        429: "throttling",
        504: "timeout",
    }.get(error.code)
    if status:
        return status
    if error.code in (400, 502):
        try:
            code = json.loads(error.read(4097))["code"]
            if code in _CODES:
                return code
        except (ValueError, TypeError, KeyError, RecursionError):
            pass
    return "upstream"


def _worker():
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    request = Request(
        sys.stdin.readline().strip(), headers={"Accept": "application/json"}
    )
    try:
        with opener.open(request, timeout=15) as response:
            if response.status == 200:
                data = response.read(_MAX + 1)
                if len(data) <= _MAX:
                    sys.stdout.buffer.write(data)
                    return 0
                code = "too_large"
            else:
                code = "missing_data" if response.status == 204 else "upstream"
    except HTTPError as error:
        with error:
            print(json.dumps([_error(error), error.headers.get("Retry-After", "")]))
            return 2
    except TimeoutError:
        code = "timeout"
    except OSError as error:
        code = (
            "timeout"
            if isinstance(getattr(error, "reason", None), TimeoutError)
            else "upstream"
        )
    print(json.dumps([code, ""]))
    return 2


if __name__ == "__main__":
    raise SystemExit(_worker())
