"""Single-attempt adaptation of FlowerMaster/live2d-skill scripts/nb3.py.
Copyright (c) 2026 live2d-skill contributors. MIT, see adjacent LICENSE.
Environment-only credentials, no redirects, raw error logging or internal retries.
"""
import base64
import json
import os
import urllib.error
import urllib.request

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
API_REVISION = "2026-05-20"
DEFAULT_MODEL = "gemini-nano-banana-3"


class NB3Error(RuntimeError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _extract_images(doc):
    out = []
    for step in doc.get("steps") or []:
        if step.get("type") != "model_output":
            continue
        for block in step.get("content") or []:
            if block.get("type") == "image" and block.get("data"):
                data = base64.b64decode(block["data"], validate=True)
                if not out or out[-1] != data:
                    out.append(data)
    return out


def call(prompt, images, image_size="2K", thinking="medium", *, model=DEFAULT_MODEL,
         retries=1):
    """Send one labelled PNG request. The caller handles authorization and audit."""
    if retries != 1:
        raise NB3Error("Only one attempt is supported")
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise NB3Error("Missing GEMINI_API_KEY")
    inputs = []
    for label, data in images:
        inputs.append({"type": "text", "text": label})
        inputs.append({"type": "image", "mime_type": "image/png",
                       "data": base64.b64encode(data).decode("ascii")})
    inputs.append({"type": "text", "text": prompt})
    payload = {
        "model": model,
        "input": inputs,
        "generation_config": {"thinking_level": thinking},
        "response_format": {"type": "image", "aspect_ratio": "1:1",
                            "mime_type": "image/png", "image_size": image_size},
    }
    req = urllib.request.Request(
        ENDPOINT, data=json.dumps(payload).encode(), method="POST",
        headers={"x-goog-api-key": key, "Content-Type": "application/json",
                 "Api-Revision": API_REVISION})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=420) as r:
            return _extract_images(json.loads(r.read()))
    except urllib.error.HTTPError as exc:
        raise NB3Error(f"HTTP {exc.code}") from None
    except Exception as exc:
        raise NB3Error("Uncertain response: " + type(exc).__name__) from None
