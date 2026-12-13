"""Entry point: reads secrets from the environment and refuses to start without them.

    RISHIDRISHTI_API_KEY    >= 16 chars, required
    RISHIDRISHTI_DATA_KEY   Fernet key (python -c "from rishidrishti.api.store import generate_key; print(generate_key())")
    RISHIDRISHTI_DB         path to the SQLite file (default var/rishidrishti.db)
    RISHIDRISHTI_HOST/PORT  default 127.0.0.1 / 8000 (bind to 0.0.0.0 deliberately, behind TLS)
"""
from __future__ import annotations

import os
import sys


def main() -> int:
    api_key = os.environ.get("RISHIDRISHTI_API_KEY")
    data_key = os.environ.get("RISHIDRISHTI_DATA_KEY")
    missing = [n for n, v in (("RISHIDRISHTI_API_KEY", api_key), ("RISHIDRISHTI_DATA_KEY", data_key)) if not v]
    if missing:
        print(f"refusing to start: set {', '.join(missing)}", file=sys.stderr)
        return 2
    import uvicorn

    from .app import create_app
    from .store import Store

    try:
        app = create_app(api_key, Store(os.environ.get("RISHIDRISHTI_DB", "var/rishidrishti.db"), key=data_key))
    except (RuntimeError, ValueError) as e:  # bad key length / malformed Fernet key: a clear message, not a traceback
        print(f"refusing to start: {e}", file=sys.stderr)
        return 2
    uvicorn.run(app, host=os.environ.get("RISHIDRISHTI_HOST", "127.0.0.1"),
                port=int(os.environ.get("RISHIDRISHTI_PORT", "8000")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
