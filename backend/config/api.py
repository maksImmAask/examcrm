from rest_framework import exceptions, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.views import exception_handler as drf_exception_handler


class AppError(exceptions.APIException):

    def __init__(self, code, detail, status_code=400, meta=None):
        self.status_code = status_code
        self.app_code = code
        self.app_meta = meta or {}
        super().__init__(detail=detail, code=code)


STATUS_CODES = {
    status.HTTP_400_BAD_REQUEST: "validation_error",
    status.HTTP_401_UNAUTHORIZED: "authentication_required",
    status.HTTP_403_FORBIDDEN: "forbidden",
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_405_METHOD_NOT_ALLOWED: "method_not_allowed",
    status.HTTP_406_NOT_ACCEPTABLE: "not_acceptable",
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: "unsupported_media_type",
    status.HTTP_429_TOO_MANY_REQUESTS: "rate_limited",
}


def _first_message(data):
    if isinstance(data, dict):
        for value in data.values():
            message = _first_message(value)
            if message:
                return message
        return None

    if isinstance(data, (list, tuple)):
        for value in data:
            message = _first_message(value)
            if message:
                return message
        return None

    return str(data) if data is not None else None


def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)

    if response is None:
        return None

    if isinstance(exc, AppError):
        response.data = {
            "code": exc.app_code,
            "detail": str(exc.detail),
            "meta": exc.app_meta,
        }
        return response

    data = response.data

    if isinstance(data, dict) and "code" in data and "detail" in data:
        data.setdefault("meta", {})
        return response

    code = STATUS_CODES.get(response.status_code, "error")

    if isinstance(exc, exceptions.PermissionDenied) and "CSRF" in str(
        getattr(exc, "detail", "")
    ):
        code = "csrf_failed"

    if isinstance(exc, exceptions.ValidationError):
        fields = data if isinstance(data, dict) else {"non_field_errors": data}
        body = dict(fields)
        body.update({
            "code": "validation_error",
            "detail": _first_message(data) or "Проверьте введённые данные.",
            "meta": {"fields": fields},
        })
        response.data = body
        return response

    detail = data.get("detail") if isinstance(data, dict) else data
    response.data = {
        "code": code,
        "detail": str(detail) if detail is not None else "",
        "meta": {},
    }
    return response


class StandardPagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 100
