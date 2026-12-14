import csv

"""Treasure Hunt gallery, draft/submission flow, teacher monitor, and export."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponse, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from sessions.models import GameSession, Participant
from .models import TreasureHuntRun, TreasureHuntReport


MAX_ANSWER_LENGTH = 1800


def _get_student_run(request, join_code):
    """The browser session, not a URL-supplied participant ID, proves identity."""
    run = get_object_or_404(
        TreasureHuntRun.objects.select_related("game_session", "exhibition"),
        game_session__join_code=join_code,
    )
    participant = get_object_or_404(
        Participant,
        pk=request.session.get("participant_id"),
        session=run.game_session,
    )
    return run, participant


def _question_rows(run, report):
    return [
        {"question": q, "answer": report.answers.get(q.code, "")}
        for q in run.exhibition.questions.all()
    ]


def student_gallery(request, join_code):
    run, participant = _get_student_run(request, join_code)
    session = run.game_session
    if session.status == GameSession.Status.LOBBY:
        return redirect("sessions:student_waiting_room", join_code=join_code)

    if session.status == GameSession.Status.ENDED:
        report = TreasureHuntReport.objects.filter(run=run, participant=participant).first()
        if report is None:
            return redirect("sessions:join_session", join_code=join_code)
    else:
        report, _ = TreasureHuntReport.objects.get_or_create(run=run, participant=participant)
    question_rows = _question_rows(run, report)
    answered = sum(bool(row["answer"].strip()) for row in question_rows)
    exhibits = run.exhibition.exhibits.filter(is_active=True).prefetch_related("sections")
    template_name = (
        "treasure_hunt/health_gallery.html"
        if run.exhibition.slug == "health-clinic"
        else "treasure_hunt/gallery.html"
    )
    return render(
        request,
        template_name,
        {
            "session": session,
            "run": run,
            "participant": participant,
            "exhibits": exhibits,
            "report": report,
            "question_rows": question_rows,
            "question_count": len(question_rows),
            "answered_count": answered,
            "reopen_report": request.GET.get("report") == "open",
            "session_ended": session.status == GameSession.Status.ENDED,
        },
    )


def save_report(request, join_code):
    """Save a draft or submit a report once its required questions are answered."""
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    run, participant = _get_student_run(request, join_code)
    if run.game_session.status != GameSession.Status.ACTIVE:
        messages.error(request, "This activity is not accepting answers right now.")
        return redirect("treasure_hunt:student_gallery", join_code=join_code)

    submit = request.POST.get("action") == "submit"
    questions = list(run.exhibition.questions.all())
    # The transaction guards against a double submission from two browser tabs.
    with transaction.atomic():
        report, _ = TreasureHuntReport.objects.get_or_create(run=run, participant=participant)
        report = TreasureHuntReport.objects.select_for_update().get(pk=report.pk)
        if report.submitted_at is not None:
            messages.info(request, "You have already submitted this report.")
            return redirect("treasure_hunt:student_gallery", join_code=join_code)

        # Codes, not display prompts, are the stable keys in the JSON report.
        answers = {
            q.code: request.POST.get(f"answer_{q.code}", "").strip()[:MAX_ANSWER_LENGTH]
            for q in questions
        }
        report.answers = answers

        missing = [q for q in questions if q.required and not answers[q.code]]
        if submit and not missing:
            report.submitted_at = timezone.now()
            report.save(update_fields=["answers", "submitted_at", "updated_at"])
            messages.success(request, "Report submitted. Great investigation!")
        else:
            report.save(update_fields=["answers", "updated_at"])
            if submit and missing:
                messages.warning(
                    request,
                    f"Draft saved. Answer {len(missing)} remaining required question(s) before submitting.",
                )
            else:
                messages.success(request, "Draft saved. You can keep exploring the gallery.")

    return redirect(reverse("treasure_hunt:student_gallery", args=[join_code]) + "?report=open")


@login_required
def teacher_monitor(request, join_code):
    run = get_object_or_404(
        TreasureHuntRun.objects.select_related("game_session", "exhibition"),
        game_session__join_code=join_code,
        game_session__teacher=request.user,
    )
    questions = list(run.exhibition.questions.all())
    # Index once by participant ID rather than scan every report for each
    # student in the roster (including students who have not started).
    reports = {
        report.participant_id: report
        for report in run.reports.select_related("participant")
    }
    participants = run.game_session.participants.order_by("joined_at")
    roster = []
    submitted_count = 0
    for participant in participants:
        report = reports.get(participant.pk)
        answer_items = [
            {"prompt": q.prompt, "answer": report.answers.get(q.code, "") if report else ""}
            for q in questions
        ]
        done = sum(bool(row["answer"].strip()) for row in answer_items)
        if report and report.submitted_at:
            submitted_count += 1
        roster.append({
            "participant": participant,
            "report": report,
            "items": answer_items,
            "done": done,
        })

    return render(
        request,
        "treasure_hunt/teacher_monitor.html",
        {
            "run": run,
            "session": run.game_session,
            "roster": roster,
            "question_count": len(questions),
            "submitted_count": submitted_count,
            "participant_count": len(roster),
        },
    )


def _csv_safe(value):
    """Avoid spreadsheet formula execution when opening student-written CSV cells."""
    string = str(value or "")
    if string.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + string
    return string


@login_required
def export_reports(request, join_code):
    run = get_object_or_404(
        TreasureHuntRun.objects.select_related("game_session", "exhibition"),
        game_session__join_code=join_code,
        game_session__teacher=request.user,
    )
    questions = list(run.exhibition.questions.all())
    reports = {
        report.participant_id: report
        for report in run.reports.all()
    }
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="treasure_hunt_{join_code}.csv"'
    response.write("\ufeff")  # Excel-compatible UTF-8 BOM
    writer = csv.writer(response)
    writer.writerow(["Student", "Status", *[q.prompt for q in questions]])
    for participant in run.game_session.participants.order_by("joined_at"):
        report = reports.get(participant.pk)
        status = "Submitted" if report and report.submitted_at else "Draft" if report else "Not started"
        writer.writerow([
            _csv_safe(participant.display_name),
            status,
            *[_csv_safe(report.answers.get(q.code, "") if report else "") for q in questions],
        ])
    return response
