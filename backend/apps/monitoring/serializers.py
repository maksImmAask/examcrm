
from rest_framework import serializers


class StudentAttemptMonitoringSerializer(serializers.Serializer):
    assignment_id = serializers.UUIDField()
    attempt_id = serializers.UUIDField(allow_null=True)
    student_id = serializers.IntegerField()
    username = serializers.CharField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    status = serializers.CharField()
    is_online = serializers.BooleanField()
    started_at = serializers.DateTimeField(allow_null=True)
    deadline_at = serializers.DateTimeField(allow_null=True)
    finished_at = serializers.DateTimeField(allow_null=True)
    finish_reason = serializers.CharField(allow_null=True)
    answered_questions = serializers.IntegerField()
    total_questions = serializers.IntegerField()
    progress_percent = serializers.IntegerField()
    event_version = serializers.IntegerField()
    assigned_at = serializers.DateTimeField()
