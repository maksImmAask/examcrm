
from django.utils.dateparse import parse_date
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.filters import OrderingFilter
from rest_framework.permissions import IsAuthenticated

from .models import AuditLog
from .permissions import IsAdminRole
from .serializers import AuditLogSerializer


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditLogSerializer
    permission_classes = [IsAuthenticated, IsAdminRole]
    filter_backends = [OrderingFilter]
    ordering_fields = [
        "created_at",
        "action",
        "model_name",
    ]
    ordering = ["-created_at"]

    def get_queryset(self):
        queryset = AuditLog.objects.select_related("user")

        params = self.request.query_params

        user_id = params.get("user_id")
        action = params.get("action")
        model_name = params.get("model")
        object_id = params.get("object_id")
        date_from = params.get("date_from")
        date_to = params.get("date_to")

        if user_id:
            queryset = queryset.filter(user_id=user_id)

        if action:
            queryset = queryset.filter(action=action)

        if model_name:
            queryset = queryset.filter(model_name__iexact=model_name)

        if object_id:
            queryset = queryset.filter(object_id=object_id)

        if date_from:
            parsed_date = parse_date(date_from)

            if parsed_date is None:
                raise ValidationError({
                    "date_from": "Use YYYY-MM-DD format."
                })

            queryset = queryset.filter(created_at__date__gte=parsed_date)

        if date_to:
            parsed_date = parse_date(date_to)

            if parsed_date is None:
                raise ValidationError({
                    "date_to": "Use YYYY-MM-DD format."
                })

            queryset = queryset.filter(created_at__date__lte=parsed_date)

        return queryset
