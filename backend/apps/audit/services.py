
from config.request_context import get_request_id

from .models import AuditLog


def get_request_ip(request):
    if request is None:
        return None

    address = request.META.get("REMOTE_ADDR")

    if not address:
        return None

    import ipaddress

    try:
        return str(ipaddress.ip_address(address))
    except ValueError:
        return None


def log_action(
    *,
    action,
    instance,
    user=None,
    request=None,
    old_data=None,
    new_data=None,
):
    if instance is None:
        raise ValueError("An instance is required for an audit entry.")

    if user is None and request is not None:
        user = request.user

    if user is not None and not getattr(user, "is_authenticated", False):
        user = None

    user_agent = ""

    if request is not None:
        user_agent = request.META.get("HTTP_USER_AGENT", "")[:512]

    return AuditLog.objects.create(
        user=user,
        action=action,
        model_name=instance._meta.label,
        object_id=str(instance.pk),
        old_data=old_data,
        new_data=new_data,
        ip_address=get_request_ip(request),
        user_agent=user_agent,
        request_id=(
            getattr(request, "request_id", None)
            or get_request_id()
            or ""
        ),
    )
