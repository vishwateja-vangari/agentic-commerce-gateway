"""Check sampled JSON bodies against the pinned public UCP schemas, not conformance."""

import hashlib
import json
import re
import subprocess
import sys
from functools import cache
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

BASE = "https://ucp.dev/2026-08-25/schemas/"
CHECKOUT = BASE + "shopping/checkout.json"
ERROR = BASE + "common/types/error_response.json"


@cache
def schema(uri):
    if not re.fullmatch(re.escape(BASE) + r"[a-z0-9_/]+\.json", uri):
        raise ValueError("Unexpected schema URI")
    path = Path(".local/ucp/2026-08-25") / uri.removeprefix(BASE)
    if path.is_file():
        data = json.loads(path.read_text())
    else:
        data = json.loads(
            subprocess.check_output(
                ["curl", "--max-time", "25", "--retry", "2", "-fsS", uri]
            )
        )
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(json.dumps(data, indent=2))
    if data["$id"] != uri:
        raise ValueError(f"Schema ID mismatch at {path}")
    return data


def project(data, operation):
    # Apply the field annotations on the checkout, line_item and item objects
    # used by this demo. The unannotated payment schema is shared as-is.
    if not operation or not any(
        "ucp_request" in p for p in data.get("properties", {}).values()
    ):
        return data
    fields = {}
    required = []
    for name, prop in data["properties"].items():
        mode = prop.get("ucp_request")
        if isinstance(mode, dict):
            mode = mode.get(operation)
        if mode == "omit":
            continue
        fields[name] = prop
        if mode == "required" or (mode is None and name in data.get("required", [])):
            required.append(name)
    return {
        **data,
        "properties": fields,
        "required": required,
        "additionalProperties": False,
    }


@cache
def validator(uri, operation=None):
    def retrieve(url):
        return Resource.from_contents(project(schema(url), operation))

    return Draft202012Validator(
        project(schema(uri), operation),
        registry=Registry(retrieve=retrieve),
        format_checker=FormatChecker(),
    )


def validate(trace):
    if not trace:
        raise ValueError("No exchanges")
    seen = {}
    # The archived trace predates the retailer quote header. New traces must
    # carry it consistently on creation, never on completion.
    quote_header = "X-Retailer-Quote-Id"
    linked = any(quote_header in event["headers"] for event in trace)
    for event in trace:
        path = event["path"]
        operation = "create" if path == "/checkout-sessions" else "complete"
        quote_id = event["headers"].get(quote_header)
        if linked and operation == "create":
            if not isinstance(quote_id, str) or not re.fullmatch(
                r"[A-Za-z0-9_-]{24}", quote_id
            ):
                raise ValueError("Missing or invalid retailer quote ID")
        elif quote_header in event["headers"]:
            raise ValueError("Unexpected retailer quote ID")
        if event["method"] != "POST" or (
            operation == "complete"
            and not re.fullmatch(r"/checkout-sessions/chk_[a-z0-9]+/complete", path)
        ):
            raise ValueError("Unexpected checkout route")
        validator(CHECKOUT, operation).validate(event["request"])
        digest = hashlib.sha256(json.dumps(event["request"]).encode()).hexdigest()
        if digest != event["body_sha256"]:
            raise ValueError("Payload differs from the recorded demo serialization")
        response = event["response"]
        status = event["status"]
        key = (
            event["headers"]["UCP-Agent"],
            operation,
            event["headers"]["Idempotency-Key"],
        )
        if key in seen:
            earlier = seen[key]
            if (digest, path, quote_id) != (
                earlier["body_sha256"],
                earlier["path"],
                earlier["headers"].get(quote_header),
            ):
                if (
                    status != 409
                    or response.get("code") != "idempotency_conflict"
                    or not response.get("content")
                ):
                    raise ValueError("Expected a protocol conflict")
                continue
            if (status, response) != (earlier["status"], earlier["response"]):
                raise ValueError("Duplicate request changed its result")
        seen[key] = event
        if response.get("ucp", {}).get("version") != "2026-08-25":
            raise ValueError("Unexpected version or protocol error")
        error = response["ucp"]["status"] == "error"
        validator(ERROR if error else CHECKOUT).validate(response)
        if status != (201 if operation == "create" and not error else 200):
            raise ValueError("HTTP status contradicts the UCP business outcome")
        if error:
            continue
        state = response["status"]
        if operation == "create" and state != "ready_for_complete":
            raise ValueError("Expected a ready checkout")
        if operation == "complete" and (
            state not in {"completed", "canceled"}
            or path != "/checkout-sessions/" + response["id"] + "/complete"
        ):
            raise ValueError("Unexpected completion state or ID")
        if (state == "completed") != ("order" in response) or (
            state == "canceled" and not response.get("messages")
        ):
            raise ValueError("Invalid order or missing cancellation explanation")
    print(
        f"UCP 2026-08-25: {len(trace)} exchanges passed payload, HTTP outcome and duplicate checks."
    )


if __name__ == "__main__":
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "evidence/checkout.json")
    validate(json.loads(path.read_text()))
