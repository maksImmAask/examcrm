
from django.db import transaction
from rest_framework import serializers

from .models import Question, QuestionOption


class QuestionOptionSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(read_only=True)
    text = serializers.CharField(max_length=500, trim_whitespace=True)
    is_correct = serializers.BooleanField(required=False, default=False)
    order = serializers.IntegerField(min_value=0, required=False)

    class Meta:
        model = QuestionOption
        fields = [
            "id",
            "text",
            "is_correct",
            "order",
        ]

    def validate_text(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Текст варианта ответа не может быть пустым."
            )

        return value


class QuestionSerializer(serializers.ModelSerializer):
    options = QuestionOptionSerializer(
        many=True,
        required=False,
    )

    teacher_username = serializers.CharField(
        source="teacher.username",
        read_only=True,
    )

    class Meta:
        model = Question
        fields = [
            "id",
            "teacher",
            "teacher_username",
            "title",
            "question_type",
            "points",
            "explanation",
            "options",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "teacher",
            "teacher_username",
            "created_at",
            "updated_at",
        ]

    def validate_title(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Текст вопроса не может быть пустым."
            )

        if len(value) > 5000:
            raise serializers.ValidationError(
                "Текст вопроса не может превышать 5000 символов."
            )

        return value

    def validate_explanation(self, value):
        if len(value) > 5000:
            raise serializers.ValidationError(
                "Пояснение не может превышать 5000 символов."
            )

        return value

    def validate(self, attrs):
        instance = self.instance

        question_type = attrs.get(
            "question_type",
            instance.question_type if instance else None,
        )

        if "options" in attrs:
            options = attrs["options"]

            for index, option in enumerate(options):
                option.setdefault("order", index)
        elif instance:
            options = list(
                instance.options.values(
                    "text",
                    "is_correct",
                    "order",
                )
            )
        else:
            options = []

        option_texts = [
            option["text"].strip().casefold()
            for option in options
        ]

        if len(option_texts) != len(set(option_texts)):
            raise serializers.ValidationError({
                "options": "Варианты ответа не должны повторяться."
            })

        orders = [
            option["order"]
            for option in options
        ]

        if len(orders) != len(set(orders)):
            raise serializers.ValidationError({
                "options": "Позиции вариантов ответа должны быть уникальными."
            })

        if question_type == Question.QuestionType.TEXT:
            if options:
                raise serializers.ValidationError({
                    "options": "Текстовый вопрос не должен содержать варианты ответов."
                })

        elif question_type in [
            Question.QuestionType.SINGLE_CHOICE,
            Question.QuestionType.MULTIPLE_CHOICE,
        ]:
            if not 2 <= len(options) <= 10:
                raise serializers.ValidationError({
                    "options": "Вопрос должен содержать от 2 до 10 вариантов ответа."
                })

            correct_count = sum(
                option["is_correct"]
                for option in options
            )

            if question_type == Question.QuestionType.SINGLE_CHOICE:
                if correct_count != 1:
                    raise serializers.ValidationError({
                        "options": "Для вопроса с одним вариантом должен быть ровно один правильный ответ."
                    })

            if question_type == Question.QuestionType.MULTIPLE_CHOICE:
                if not 2 <= correct_count < len(options):
                    raise serializers.ValidationError({
                        "options": "Для вопроса с несколькими вариантами должно быть от 2 до n-1 правильных ответов."
                    })

        else:
            raise serializers.ValidationError({
                "question_type": "Неизвестный тип вопроса."
            })

        return attrs

    @transaction.atomic
    def create(self, validated_data):
        options = validated_data.pop("options", [])
        teacher = validated_data.pop("teacher", self.context["request"].user)

        question = Question.objects.create(
            teacher=teacher,
            **validated_data,
        )

        QuestionOption.objects.bulk_create([
            QuestionOption(
                question=question,
                text=option["text"],
                is_correct=option["is_correct"],
                order=option["order"],
            )
            for option in options
        ])

        return question

    @transaction.atomic
    def update(self, instance, validated_data):
        options = validated_data.pop("options", None)
        validated_data.pop("teacher", None)

        for field, value in validated_data.items():
            setattr(instance, field, value)

        instance.save()

        if options is not None:
            instance.options.all().delete()

            QuestionOption.objects.bulk_create([
                QuestionOption(
                    question=instance,
                    text=option["text"],
                    is_correct=option["is_correct"],
                    order=option["order"],
                )
                for option in options
            ])

        return instance


class QuestionBankSerializer(serializers.ModelSerializer):
    teacher_username = serializers.CharField(
        source="teacher.username",
        read_only=True,
    )

    options_count = serializers.IntegerField(
        source="options.count",
        read_only=True,
    )

    class Meta:
        model = Question
        fields = [
            "id",
            "teacher",
            "teacher_username",
            "title",
            "question_type",
            "points",
            "is_active",
            "options_count",
            "created_at",
        ]
        read_only_fields = fields
