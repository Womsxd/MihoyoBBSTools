"""Subprocess entrypoint for executing the legacy flat-module sign-in runtime."""

from __future__ import annotations

import json
import traceback

import main as legacy_main
from error import CookieError, StokenError

RESULT_PREFIX = "__MHY_RESULT__"


def main() -> int:
    try:
        status_code, message = legacy_main.main()
        result = {"status_code": status_code, "message": message, "error_type": None}
    except CookieError as exc:
        result = {"status_code": 1, "message": str(exc), "error_type": "credential_expired"}
    except StokenError as exc:
        result = {"status_code": 1, "message": str(exc), "error_type": "credential_expired"}
    except Exception as exc:  # subprocess boundary: convert unexpected failures into structured output
        result = {
            "status_code": 1,
            "message": f"{exc.__class__.__name__}: {exc}",
            "error_type": "failure",
            "traceback_tail": traceback.format_exc()[-2000:],
        }
    print(RESULT_PREFIX + json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
