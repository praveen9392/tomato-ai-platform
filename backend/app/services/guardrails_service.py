import json
import re
from typing import Any

from app.core.config import settings
from app.core.exceptions import OutputValidationError, PolicyViolationError
from app.models.team import Team
from app.providers.mock import MockProvider
from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse, ChatMessage

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PAN_RE = re.compile(r"\b[A-Za-z]{5}[0-9]{4}[A-Za-z]\b")
_AADHAAR_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?\d{1,3}[\s-]?)?"
    r"(?:\(\d{3}\)\s?\d{3}[\s-]?\d{4}|\d{5}[\s-]\d{5}|\d{3}[\s-]\d{3}[\s-]\d{4}|\d{10})(?!\w)"
)


def redact_pii(text: str) -> str:
    """Redact emails, PAN, Aadhaar, and phone numbers from text."""
    redacted = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    redacted = _PAN_RE.sub("[REDACTED_PAN]", redacted)
    redacted = _AADHAAR_RE.sub("[REDACTED_AADHAAR]", redacted)
    redacted = _PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    return redacted


def _redact_json_value(val: Any) -> Any:
    if isinstance(val, str):
        return redact_pii(val)
    if isinstance(val, list):
        return [_redact_json_value(item) for item in val]
    if isinstance(val, dict):
        return {k: _redact_json_value(v) for k, v in val.items()}
    return val


def redact_request_pii(request: ChatCompletionRequest) -> ChatCompletionRequest:
    """Return a deep copy of the request with PII redacted from messages and tool args."""
    cleaned = request.model_copy(deep=True)
    for msg in cleaned.messages:
        if msg.content:
            msg.content = redact_pii(msg.content)
        if msg.tool_calls:
            for tc in msg.tool_calls:
                args = tc.function.arguments
                try:
                    parsed = json.loads(args)
                    tc.function.arguments = json.dumps(_redact_json_value(parsed))
                except json.JSONDecodeError:
                    tc.function.arguments = redact_pii(args)
    return cleaned


def check_blocked_topics(team: Team, request: ChatCompletionRequest) -> None:
    """Raise PolicyViolationError (403) if any message contains a team-blocked topic."""
    blocked = [topic.lower() for topic in (team.blocked_topics or [])]
    if not blocked:
        return
    for msg in request.messages:
        if not msg.content:
            continue
        lowered = msg.content.lower()
        for topic in blocked:
            if topic in lowered:
                raise PolicyViolationError(f"Request blocked by team policy: '{topic}'")


def _extract_json_schema(response_format: dict[str, Any] | None) -> dict[str, Any] | None:
    if not response_format:
        return None
    if response_format.get("type") == "json_schema":
        js = response_format.get("json_schema")
        if isinstance(js, dict):
            schema = js.get("schema")
            if isinstance(schema, dict):
                return schema
            return js
    if response_format.get("type") == "json_object":
        return {"type": "object"}
    return None


_TYPE_MAP: dict[str, type | tuple[type, ...]] = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "array": list,
    "object": dict,
}


def _validate_value_against_schema(
    value: Any, schema: dict[str, Any], path: str = "$"
) -> str | None:
    expected_type = schema.get("type")
    if expected_type:
        py_type = _TYPE_MAP.get(expected_type)
        if py_type is not None:
            # In Python, bool is a subclass of int; reject bool for integer/number.
            if expected_type in ("integer", "number") and isinstance(value, bool):
                return f"Expected {expected_type} at {path}, got boolean"
            if not isinstance(value, py_type):
                return f"Expected {expected_type} at {path}"

    if "enum" in schema and value not in schema["enum"]:
        return f"Value at {path} not in allowed enum {schema['enum']}"

    if isinstance(value, dict):
        for field in schema.get("required") or []:
            if field not in value:
                return f"Missing required field '{field}' at {path}"
        props = schema.get("properties") or {}
        for key, prop_schema in props.items():
            if key in value and isinstance(prop_schema, dict):
                err = _validate_value_against_schema(value[key], prop_schema, f"{path}.{key}")
                if err:
                    return err

    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for idx, item in enumerate(value):
            err = _validate_value_against_schema(item, schema["items"], f"{path}[{idx}]")
            if err:
                return err

    return None


def _synthesize_from_schema(schema: dict[str, Any]) -> Any:
    expected_type = schema.get("type", "object")
    if expected_type == "string":
        return schema["enum"][0] if schema.get("enum") else "repaired"
    if expected_type == "integer":
        return 0
    if expected_type == "number":
        return 0.0
    if expected_type == "boolean":
        return True
    if expected_type == "array":
        return []
    if expected_type == "object":
        props = schema.get("properties") or {}
        result: dict[str, Any] = {}
        for field in schema.get("required") or []:
            raw_prop = props.get(field)
            prop_schema = raw_prop if isinstance(raw_prop, dict) else {"type": "string"}
            result[field] = _synthesize_from_schema(prop_schema)
        return result
    return "repaired"


def validate_json_response(
    content: str | None,
    response_format: dict[str, Any] | None,
) -> tuple[bool, str | None]:
    """Validate response content against response_format JSON schema."""
    schema = _extract_json_schema(response_format)
    if schema is None:
        return True, None

    if not content:
        return False, "Empty response content for JSON schema validation"

    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        return False, f"Invalid JSON: {exc.msg}"

    err = _validate_value_against_schema(parsed, schema)
    if err:
        return False, err

    return True, None


async def validate_or_repair_response(
    response: ChatCompletionResponse,
    response_format: dict[str, Any] | None,
) -> ChatCompletionResponse:
    """Validate structured output; perform at most one mock repair attempt if invalid."""
    if not response_format or not response.choices:
        return response

    content = response.choices[0].message.content
    is_valid, error = validate_json_response(content, response_format)
    if is_valid:
        return response

    # One controlled repair attempt using MockProvider ONLY (never real provider calls)
    repair_provider = MockProvider()
    repair_request = ChatCompletionRequest(
        model="mock-repair",
        messages=[
            ChatMessage(
                role="user",
                content=(
                    f"Repair invalid JSON ({error}). "
                    f"Return valid JSON matching schema: {json.dumps(response_format)}"
                ),
            )
        ],
    )
    repaired = await repair_provider.chat_completion(repair_request)
    repaired_content = repaired.choices[0].message.content if repaired.choices else None
    is_repaired_valid, repair_error = validate_json_response(repaired_content, response_format)
    if not is_repaired_valid and settings.LLM_MODE == "mock":
        # MockProvider returns plain text by default; synthesize schema-valid JSON in mock mode
        # only (never disguise synthetic content as a real provider response).
        schema = _extract_json_schema(response_format) or {}
        if repaired_content and repaired_content.startswith("[mock:"):
            repaired_content = json.dumps(_synthesize_from_schema(schema))
            is_repaired_valid, repair_error = validate_json_response(
                repaired_content, response_format
            )
    if not is_repaired_valid:
        raise OutputValidationError(
            f"Structured output failed JSON-schema validation after repair: {repair_error}"
        )

    response.choices[0].message.content = repaired_content
    return response
