from django.db.models import Prefetch
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.audit.services import log_action
from config.api import AppError

from .models import (
    Exam,
    ExamPublication,
    ExamGroup,
    ExamQuestion,
)
from .permissions import (
    ExamPermission,
    ExamPublicationPermission,
)
from .serializers import (
    ExamReadSerializer,
    ExamWriteSerializer,
    ExamPublicationSerializer,
)
from .services.archive import archive_exam
from .services.publication import (
    publish_exam,
    ExamPublicationError,
)


EXAM_LOCKED_DETAIL = "Опубликованный экзамен нельзя изменить."


class ExamViewSet(viewsets.ModelViewSet):
    permission_classes = [ExamPermission]

    def get_queryset(self):
        user = self.request.user

        queryset = Exam.objects.select_related(
            "owner"
        ).prefetch_related(
            Prefetch(
                "exam_groups",
                queryset=ExamGroup.objects.select_related("group"),
            ),
            Prefetch(
                "exam_questions",
                queryset=ExamQuestion.objects.select_related("question"),
            ),
        )

        if user.role == "admin":
            return queryset

        return queryset.filter(owner=user)

    def get_serializer_class(self):
        if self.action in ["list", "retrieve"]:
            return ExamReadSerializer

        return ExamWriteSerializer

    def ensure_draft(self, exam):
        if exam.status != Exam.Status.DRAFT:
            raise AppError("exam_locked", EXAM_LOCKED_DETAIL, 409)

    def update(self, request, *args, **kwargs):
        self.ensure_draft(self.get_object())
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        exam = serializer.save()

        log_action(
            action="exam.updated",
            instance=exam,
            request=self.request,
            new_data={"name": exam.name},
        )

    def perform_destroy(self, instance):
        self.ensure_draft(instance)

        log_action(
            action="exam.deleted",
            instance=instance,
            request=self.request,
            old_data={"name": instance.name},
        )

        instance.delete()

    @action(
        detail=True,
        methods=["put"],
        url_path="configuration",
    )
    def configuration(self, request, pk=None):
        exam = self.get_object()
        self.ensure_draft(exam)

        data = {
            "groups": request.data.get("groups", []),
            "questions": request.data.get("questions", []),
        }

        serializer = ExamWriteSerializer(
            exam,
            data=data,
            partial=True,
            context=self.get_serializer_context(),
        )
        serializer.is_valid(raise_exception=True)
        exam = serializer.save()

        log_action(
            action="exam.configured",
            instance=exam,
            request=request,
            new_data={
                "groups": [str(group.pk) for group in serializer.validated_data.get("groups", [])],
                "questions": len(serializer.validated_data.get("questions", [])),
            },
        )

        return Response(ExamReadSerializer(exam).data)

    @action(
        detail=True,
        methods=["post"],
        url_path="archive",
    )
    def archive(self, request, pk=None):
        exam = self.get_object()
        exam = archive_exam(exam.pk, request.user, request=request)

        return Response(ExamReadSerializer(exam).data)

    def perform_create(self, serializer):
        exam = serializer.save()

        log_action(
            action="exam.created",
            instance=exam,
            request=self.request,
            new_data={
                "name": exam.name,
                "status": exam.status,
            },
        )

    @action(
        detail=True,
        methods=["post"],
        url_path="publish",
    )
    def publish(self, request, pk=None):
        exam = self.get_object()

        try:
            publication = publish_exam(
                exam_id=exam.pk,
                user=request.user,
                request=request,
            )
        except ExamPublicationError as exc:
            raise ValidationError(exc.args[0])

        return Response(
            {
                "message": "Экзамен опубликован.",
                "publication": ExamPublicationSerializer(
                    publication
                ).data,
            },
            status=status.HTTP_200_OK,
        )


class ExamPublicationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ExamPublicationSerializer
    permission_classes = [ExamPublicationPermission]

    def get_queryset(self):
        user = self.request.user

        queryset = ExamPublication.objects.select_related(
            "exam",
            "exam__owner",
        )

        if user.role == "admin":
            return queryset

        return queryset.filter(exam__owner=user)