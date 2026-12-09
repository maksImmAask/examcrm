from django.db.models import Count
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.users.models import User

from .models import Question
from .permissions import QuestionPermission
from .serializers import QuestionSerializer


class QuestionViewSet(viewsets.ModelViewSet):
    serializer_class = QuestionSerializer
    permission_classes = [QuestionPermission]

    filter_backends = [
        filters.SearchFilter,
        filters.OrderingFilter,
    ]

    search_fields = [
        "title",
        "explanation",
    ]

    ordering_fields = [
        "title",
        "points",
        "question_type",
        "created_at",
        "updated_at",
    ]

    ordering = ["-created_at"]

    def get_queryset(self):
        queryset = (
            Question.objects
            .select_related("teacher")
            .prefetch_related("options")
            .annotate(options_count=Count("options"))
        )

        user = self.request.user

        if not user.is_authenticated:
            return queryset.none()

        if user.role == User.Role.ADMIN:
            pass
        elif user.role == User.Role.TEACHER:
            queryset = queryset.filter(teacher=user)
        else:
            return queryset.none()

        question_type = self.request.query_params.get("question_type")
        is_active = self.request.query_params.get("is_active")

        if question_type:
            queryset = queryset.filter(
                question_type=question_type,
            )

        if is_active is not None:
            if is_active.lower() not in ["true", "false"]:
                raise ValidationError({
                    "is_active": "Допустимые значения: true или false."
                })

            queryset = queryset.filter(
                is_active=is_active.lower() == "true",
            )

        return queryset

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):
        question = self.get_object()

        if not question.is_active:
            return Response(
                {"detail": "Вопрос уже находится в архиве."},
                status=status.HTTP_200_OK,
            )

        question.is_active = False
        question.save(update_fields=["is_active", "updated_at"])

        return Response(
            {
                "detail": "Вопрос успешно архивирован.",
                "id": question.id,
                "is_active": question.is_active,
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"])
    def restore(self, request, pk=None):
        question = self.get_object()

        if question.is_active:
            return Response(
                {"detail": "Вопрос уже активен."},
                status=status.HTTP_200_OK,
            )

        question.is_active = True
        question.save(update_fields=["is_active", "updated_at"])

        return Response(
            {
                "detail": "Вопрос успешно восстановлен.",
                "id": question.id,
                "is_active": question.is_active,
            },
            status=status.HTTP_200_OK,
        )