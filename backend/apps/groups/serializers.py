from django.db import transaction
from rest_framework import serializers

from apps.users.models import User

from .models import StudyGroup


class StudyGroupSerializer(serializers.ModelSerializer):
    teacher_name = serializers.SerializerMethodField()

    teachers = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(
            role=User.Role.TEACHER,
            is_active=True,
        ),
        many=True,
        required=False,
    )

    teachers_names = serializers.SerializerMethodField()

    students = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(
            role=User.Role.STUDENT,
            is_active=True,
        ),
        many=True,
        required=False,
    )

    students_count = serializers.SerializerMethodField()

    class Meta:
        model = StudyGroup
        fields = [
            "id",
            "name",
            "description",
            "teacher",
            "teacher_name",
            "teachers",
            "teachers_names",
            "students",
            "students_count",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
            "teacher_name",
            "teachers_names",
            "students_count",
        ]

    def get_teacher_name(self, obj):
        return obj.teacher.get_full_name() or obj.teacher.username

    def get_teachers_names(self, obj):
        return [
            user.get_full_name() or user.username
            for user in obj.teachers.all()
        ]

    def get_students_count(self, obj):
        return obj.students.count()

    def validate_teacher(self, value):
        if value.role not in [User.Role.TEACHER, User.Role.ADMIN]:
            raise serializers.ValidationError(
                "Основным преподавателем может быть только преподаватель или администратор."
            )

        if not value.is_active:
            raise serializers.ValidationError(
                "Нельзя назначить неактивного пользователя."
            )

        return value

    def validate_teachers(self, value):
        ids = [user.pk for user in value]

        if len(ids) != len(set(ids)):
            raise serializers.ValidationError(
                "Один преподаватель не может быть назначен дважды."
            )

        return value

    def validate_students(self, value):
        ids = [user.pk for user in value]

        if len(ids) != len(set(ids)):
            raise serializers.ValidationError(
                "Один студент не может быть добавлен дважды."
            )

        return value

    @transaction.atomic
    def create(self, validated_data):
        teachers = validated_data.pop("teachers", [])
        students = validated_data.pop("students", [])

        group = StudyGroup.objects.create(**validated_data)

        if group.teacher.role == User.Role.TEACHER:
            teachers.append(group.teacher)

        unique_teachers = {
            teacher.pk: teacher
            for teacher in teachers
        }

        group.teachers.set(unique_teachers.values())
        group.students.set(students)

        return group

    @transaction.atomic
    def update(self, instance, validated_data):
        teachers = validated_data.pop("teachers", None)
        students = validated_data.pop("students", None)

        for field, value in validated_data.items():
            setattr(instance, field, value)

        instance.save()

        if teachers is not None:
            assigned_teachers = list(teachers)
        else:
            assigned_teachers = list(instance.teachers.all())

        if instance.teacher.role == User.Role.TEACHER:
            assigned_teachers.append(instance.teacher)

        unique_teachers = {
            teacher.pk: teacher
            for teacher in assigned_teachers
        }

        if teachers is not None or "teacher" in validated_data:
            instance.teachers.set(unique_teachers.values())

        if students is not None:
            instance.students.set(students)

        return instance