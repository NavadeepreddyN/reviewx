import uuid
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler


ERROR_CODE_MAP = {
    400: "validation_error",
    401: "authentication_required",
    403: "permission_denied",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    429: "rate_limited",
}


def reviewx_exception_handler(exc, context):
    """Return a consistent enterprise JSON error envelope for every API error."""
    response = exception_handler(exc, context)
    request = context.get("request")
    request_id = getattr(request, "request_id", None) or f"req_{uuid.uuid4().hex[:16]}"

    if response is None:
        return Response(
            {
                "error": {
                    "code": "internal_server_error",
                    "message": "An unexpected server error occurred.",
                    "details": None,
                    "request_id": request_id,
                }
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    code = getattr(exc, "default_code", None)
    if isinstance(exc, APIException) and isinstance(code, str) and code not in ("error", "invalid"):
        error_code = code
    else:
        error_code = ERROR_CODE_MAP.get(response.status_code, "request_error")

    data = response.data
    details = None
    message = "Request failed."

    if isinstance(data, dict):
        if "detail" in data and len(data) == 1:
            message = str(data["detail"])
        else:
            details = data
            first_key = next(iter(data), None)
            if first_key is not None:
                first_val = data[first_key]
                if isinstance(first_val, list) and first_val:
                    message = str(first_val[0]) if first_key == "non_field_errors" else f"{first_key}: {first_val[0]}"
                else:
                    message = str(first_val)
    elif isinstance(data, list) and data:
        message = str(data[0])
        details = data

    response.data = {
        "error": {
            "code": error_code,
            "message": message,
            "details": details,
            "request_id": request_id,
        }
    }
    return response
