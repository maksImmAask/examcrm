import contextvars
import logging
import uuid


_request_id = contextvars.ContextVar("request_id", default=None)


def get_request_id():
    return _request_id.get()


def set_request_id(value):
    return _request_id.set(value)


def _clean_request_id(raw):
    if not raw:
        return None

    try:
        return str(uuid.UUID(str(raw)))
    except (ValueError, TypeError, AttributeError):
        return None


class RequestIdMiddleware:

    header_name = "HTTP_X_REQUEST_ID"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = (
            _clean_request_id(request.META.get(self.header_name))
            or str(uuid.uuid4())
        )
        request.request_id = request_id
        token = set_request_id(request_id)

        try:
            response = self.get_response(request)
        finally:
            _request_id.reset(token)

        response["X-Request-ID"] = request_id
        return response


class RequestIdLogFilter(logging.Filter):

    def filter(self, record):
        record.request_id = get_request_id() or "-"
        return True
