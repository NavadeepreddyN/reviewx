import uuid


class RequestIDMiddleware:
    """Attach a correlation ID to every request and response."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get("X-Request-ID")
        request.request_id = incoming[:64] if incoming else f"req_{uuid.uuid4().hex[:16]}"
        response = self.get_response(request)
        response["X-Request-ID"] = request.request_id
        return response
