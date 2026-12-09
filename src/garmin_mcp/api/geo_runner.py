"""Client of the geo-runner service, shared by every `geographic` command.

geo-runner runs next to garmin-mcp, on the same machine: in production it is a
process of the same Hugging Face Space (neural-runner's
`hf_space/process-compose.yaml`), locally a container on the host network.
Never through the public `*.hf.space` proxy: since 2026-11-27 it answers 429
to the Space's shared egress IP.

So one POST, no wake-up and no retry. A failure (exit 1) says what happened:
- no connection: geo-runner is down. It restarts on its own: try once more,
  then tell the developer;
- an error answer: its status and its message, never an empty message.

The URL comes from `GEO_RUNNER_URL`, else `DEFAULT_URL`.
"""

import os

import requests

from garmin_mcp.api.contract import Unavailable, http_failure

DEFAULT_URL = "http://127.0.0.1:7870"

# A POST does the real work: a 10-FIT ingest can take a while.
REQUEST_TIMEOUT_S = 120

DOWN_MESSAGE = ("geo-runner ne répond pas : réessaie une fois dans 30 s ; s'il ne répond toujours pas, "
                "préviens l'athlète et Mathieu (dev)")


def base_url() -> str:
    """The geo-runner base URL: `GEO_RUNNER_URL`, else `DEFAULT_URL`."""
    return (os.environ.get("GEO_RUNNER_URL") or DEFAULT_URL).rstrip("/")


def post(path: str, what: str, **request) -> requests.Response:
    """POST `path` on geo-runner; its 2xx response.

    `what` names the call in failure messages ("geo-runner ingest 400: …").
    `request` holds the `requests.post` arguments (`files`, `data`, `params`).
    """
    url = f"{base_url()}{path}"
    try:
        resp = requests.post(url, timeout=REQUEST_TIMEOUT_S, **request)
    except requests.ConnectionError as e:
        raise Unavailable(f"{DOWN_MESSAGE} ({what}: no connection to {base_url()}: {type(e).__name__})")
    except requests.RequestException as e:
        raise Unavailable(f"{what} request failed: {e}")
    if not resp.ok:
        raise http_failure(resp.status_code, f"{what} {resp.status_code}: {_detail(resp)}")
    return resp


def _detail(resp: requests.Response) -> str:
    """The message of an error answer: geo-runner's `{"error": …}`, else the
    start of the body, else the HTTP reason. Never empty."""
    try:
        body = resp.json()
    except ValueError:
        body = None
    if isinstance(body, dict) and body.get("error"):
        return str(body["error"])
    text = (resp.text or "").strip()
    if text:
        return text[:300]
    return f"{resp.reason or 'no reason'} (empty body)"
