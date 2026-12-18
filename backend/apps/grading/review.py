from apps.answers.models import Answer
from apps.attempts.models import Attempt
from apps.results.models import ExamResult

from .models import Grade


def load_attempt(attempt_id):
    return (
        Attempt.objects
        .select_related(
            "assignment__publication__exam",
            "assignment__student",
        )
        .filter(pk=attempt_id)
        .first()
    )


def get_result(attempt):
    return ExamResult.objects.filter(attempt=attempt).first()


def build_questions(attempt, for_reviewer):
    publication = attempt.assignment.publication

    answers = {
        answer.question_id: answer
        for answer in Answer.objects.filter(attempt=attempt)
    }

    grades = {
        grade.answer.question_id: grade
        for grade in Grade.objects.filter(
            answer__attempt=attempt,
        ).select_related("answer", "graded_by")
    }

    questions = []

    for question in publication.questions.prefetch_related("options").order_by("position"):
        answer = answers.get(question.id)
        grade = grades.get(question.id)

        options = []

        for option in question.options.all():
            item = {
                "id": str(option.id),
                "text": option.text,
                "order": option.order,
            }

            if for_reviewer:
                item["is_correct"] = option.is_correct

            options.append(item)

        row = {
            "id": str(question.id),
            "position": question.position,
            "title": question.title,
            "question_type": question.question_type,
            "points": question.points,
            "options": options,
            "answer": answer.value if answer else None,
            "score": int(grade.points_awarded) if grade else 0,
            "comment": grade.feedback if grade else "",
        }

        if for_reviewer:
            row["answer_revision"] = answer.revision if answer else 0
            row["grade"] = (
                {
                    "id": grade.id,
                    "status": grade.status,
                    "grading_type": grade.grading_type,
                    "is_correct": grade.is_correct,
                    "max_points": int(grade.max_points),
                    "revision": grade.revision,
                    "graded_by": (
                        grade.graded_by.username if grade.graded_by else None
                    ),
                    "graded_at": grade.graded_at,
                }
                if grade
                else None
            )
            row["explanation"] = question.explanation

        questions.append(row)

    return questions


def result_summary(result):
    if result is None:
        return None

    return {
        "id": str(result.id),
        "status": result.status,
        "score": result.earned_points,
        "max_score": result.total_points,
        "percentage": result.percentage,
        "is_passed": result.is_passed,
        "calculated_at": result.calculated_at,
        "released_at": result.released_at,
    }


def build_review(attempt):
    publication = attempt.assignment.publication
    student = attempt.assignment.student

    return {
        "attempt_id": str(attempt.id),
        "exam_id": str(publication.exam_id),
        "exam_name": publication.name,
        "pass_percent": publication.pass_percent,
        "student": {
            "id": student.id,
            "username": student.username,
            "first_name": student.first_name,
            "last_name": student.last_name,
        },
        "status": attempt.status,
        "started_at": attempt.started_at,
        "deadline_at": attempt.deadline_at,
        "finished_at": attempt.finished_at,
        "finish_reason": attempt.finish_reason,
        "event_version": attempt.event_version,
        "result": result_summary(get_result(attempt)),
        "questions": build_questions(attempt, for_reviewer=True),
    }


def build_student_result(attempt):
    publication = attempt.assignment.publication
    result = get_result(attempt)

    return {
        "attempt_id": str(attempt.id),
        "exam_id": str(publication.exam_id),
        "exam_name": publication.name,
        "status": attempt.status,
        "finished_at": attempt.finished_at,
        "finish_reason": attempt.finish_reason,
        "score": result.earned_points,
        "max_score": result.total_points,
        "percentage": result.percentage,
        "pass_percent": publication.pass_percent,
        "is_passed": result.is_passed,
        "released_at": result.released_at,
        "questions": build_questions(attempt, for_reviewer=False),
    }
