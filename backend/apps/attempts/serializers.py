from django.utils import timezone
from rest_framework import serializers

from apps.attempts.models import FINISHED_STATUSES, Attempt
from apps.exams.models import ExamAssignment
from apps.results.models import ExamResult


def publication_stage(publication, now=None):
    now = now or timezone.now()

    if now < publication.opens_at:
        return "scheduled"

    if now < publication.closes_at:
        return "open"

    return "closed"


class StudentExamResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExamResult
        fields = [
            "id",
            "total_points",
            "earned_points",
            "percentage",
            "is_passed",
            "released_at",
        ]
        read_only_fields = fields


class StudentExamSerializer(serializers.ModelSerializer):
    exam_id = serializers.UUIDField(
        source="publication.exam_id",
        read_only=True,
    )
    publication_id = serializers.UUIDField(
        read_only=True,
    )
    name = serializers.CharField(
        source="publication.name",
        read_only=True,
    )
    instructions = serializers.CharField(
        source="publication.instructions",
        read_only=True,
    )
    opens_at = serializers.DateTimeField(
        source="publication.opens_at",
        read_only=True,
    )
    closes_at = serializers.DateTimeField(
        source="publication.closes_at",
        read_only=True,
    )
    duration_minutes = serializers.IntegerField(
        source="publication.duration_minutes",
        read_only=True,
    )

    attempt_id = serializers.SerializerMethodField()
    attempt_status = serializers.SerializerMethodField()
    deadline_at = serializers.SerializerMethodField()
    exam_status = serializers.SerializerMethodField()
    stage = serializers.SerializerMethodField()
    server_now = serializers.SerializerMethodField()
    result = serializers.SerializerMethodField()

    class Meta:
        model = ExamAssignment
        fields = [
            "id",
            "exam_id",
            "publication_id",
            "name",
            "instructions",
            "opens_at",
            "closes_at",
            "duration_minutes",
            "assigned_at",
            "exam_status",
            "stage",
            "server_now",
            "attempt_id",
            "attempt_status",
            "deadline_at",
            "result",
        ]
        read_only_fields = fields

    def get_attempt(self, obj):
        try:
            return obj.attempt
        except Attempt.DoesNotExist:
            return None

    def get_attempt_id(self, obj):
        attempt = self.get_attempt(obj)
        return attempt.id if attempt else None

    def get_attempt_status(self, obj):
        attempt = self.get_attempt(obj)
        return attempt.status if attempt else None

    def get_deadline_at(self, obj):
        attempt = self.get_attempt(obj)
        return attempt.deadline_at if attempt else None

    def get_exam_status(self, obj):
        attempt = self.get_attempt(obj)

        if attempt and attempt.status in FINISHED_STATUSES:
            return "submitted"

        if attempt and attempt.status == Attempt.Status.IN_PROGRESS:
            return "in_progress"

        now = timezone.now()
        publication = obj.publication

        if now < publication.opens_at:
            return "upcoming"

        if now >= publication.closes_at:
            return "closed"

        return "available"

    def get_stage(self, obj):
        return publication_stage(obj.publication)

    def get_server_now(self, obj):
        return timezone.now()

    def get_result(self, obj):
        attempt = self.get_attempt(obj)

        if not attempt:
            return None

        try:
            result = attempt.result
        except ExamResult.DoesNotExist:
            return None

        if result.status != ExamResult.Status.RELEASED:
            return None

        return StudentExamResultSerializer(result).data