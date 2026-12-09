from django.db.models import Q

from rest_framework import filters, viewsets
from rest_framework.exceptions import PermissionDenied

from apps.users.models import User

from .models import StudyGroup
from .serializers import StudyGroupSerializer
from .permissions import StudyGroupPermission


class StudyGroupViewSet(viewsets.ModelViewSet):
    serializer_class = StudyGroupSerializer
    permission_classes = [StudyGroupPermission]

    filter_backends = [
        filters.SearchFilter,
        filters.OrderingFilter,
    ]

    search_fields = [
        "name",
        "description",
    ]

    ordering_fields = [
        "name",
        "created_at",
        "updated_at",
    ]

    ordering = ["-created_at"]

    def get_queryset(self):
        user = self.request.user

        queryset = StudyGroup.objects.select_related(
            "teacher"
        ).prefetch_related(
            "teachers",
            "students",
        )

        if user.role == User.Role.ADMIN:
            return queryset

        if user.role == User.Role.TEACHER:
            return queryset.filter(
                Q(teacher=user) | Q(teachers=user)
            ).distinct()

        if user.role == User.Role.STUDENT:
            return queryset.filter(
                students=user
            ).distinct()

        return queryset.none()

    def perform_create(self, serializer):
        if self.request.user.role != User.Role.ADMIN:
            raise PermissionDenied(
                "Создавать учебные группы может только администратор."
            )

        serializer.save()

    def perform_update(self, serializer):
        if self.request.user.role != User.Role.ADMIN:
            raise PermissionDenied(
                "Изменять учебные группы может только администратор."
            )

        serializer.save()

    def perform_destroy(self, instance):
        if self.request.user.role != User.Role.ADMIN:
            raise PermissionDenied(
                "Удалять учебные группы может только администратор."
            )

        instance.delete()