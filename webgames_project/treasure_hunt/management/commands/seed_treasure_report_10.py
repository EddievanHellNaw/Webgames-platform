"""Update the Career Gallery report to 10 Unit 3 / Lesson 1 questions.

Install: treasure_hunt/management/commands/seed_treasure_report_10.py
Run:     python manage.py seed_treasure_report_10

Changes only ReportQuestion records in the 'career-gallery' exhibition.
Preserves all six original question codes, which are keys in students' saved answers.
Will refuse to update if student reports already exist unless --force is supplied.
IMPORTANT: --force DOES NOT delete reports, but earlier responses may no longer
match the revised wording. Use it only if you accept that historical effect.

The original command 'seed_treasure_jobs' may restore the original wording for
six prompts if run again. Re-run this command afterwards to restore the 10-question
version (provided no reports were created meanwhile, or with explicit --force).
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from treasure_hunt.models import Exhibition, ReportQuestion, TreasureHuntReport


# Keep existing codes unchanged: students' answers are stored using these keys.
QUESTIONS = [
    {
        "code": "weekend_job", "position": 1,
        "prompt": (
            "Find two jobs that include weekend work. What are the job titles, "
            "and how much does each job pay?"
        ),
        "hint": "Check the schedule and salary. Some jobs pay by the weekend or by the event.",
    },    
{
        "code": "nature_job", "position": 2,
        "prompt": (
            "Find a job that helps protect nature. Write the job title and "
            "two duties or responsibilities."
        ),
        "hint": "Look for jobs about forests, nature, or the environment.",
    },
    {
        "code": "remote_job", "position": 3,
        "prompt": (
            "Find two jobs that offer remote work (work from home). "
            "Write one requirement for each job."
        ),
        "hint": "Remote work may appear under Location, Schedule, or Benefits.",
    },
    {
        "code": "benefits_job", "position": 4,
        "prompt": (
            "Find two jobs that offer benefits. Name both jobs and write "
            "one benefit from each."
        ),
        "hint": "Examples: insurance, grocery vouchers, training, discounts, or bonuses.",
    },
    {
        "code": "university_job", "position": 5,
        "prompt": (
            "Find two jobs that require a university degree. Name the jobs "
            "and describe the education required."
        ),
        "hint": "Look for phrases such as university degree, bachelor's degree, or doctorate.",
    },
    {
        "code": "experience_compare", "position": 6,
        "prompt": (
            "Find one job that requires previous work experience and one "
            "that does not. Name both jobs and explain the difference."
        ),
        "hint": "Read the Requirements section. Look for 'experience' or 'no experience needed'.",
    },
    {
        "code": "work_hours", "position": 7,
        "prompt": (
            "Find one part-time job and one full-time job that mentions overtime. "
            "Name both jobs and compare their schedules."
        ),
        "hint": "Check for part-time, full-time, shifts, and overtime under Schedule.",
    },
    {
        "code": "application_steps", "position": 8,
        "prompt": (
            "Choose two jobs. How can a candidate apply for each one? "
            "Explain what they must send, bring, or fill out."
        ),
        "hint": "Read the 'To apply' information at the end of the advertisements.",
    },
    {
        "code": "missing_information", "position": 9,
        "prompt": (
            "Find a job advertisement with no clear salary or work hours. "
            "What information is missing? Write one polite question you "
            "would ask the employer."
        ),
        "hint": "Try: 'Could you tell me what the working hours are?'",
    },
    {
        "code": "personal_choice", "position": 10,
        "prompt": (
            "Choose two jobs and compare their pay, schedules, or requirements. "
            "Which job would you apply for, and why?"
        ),
        "hint": "Try: 'Job A pays ..., but Job B ... . I would apply for ... because ... .'",
    },
]


class Command(BaseCommand):
    help = "Set exactly 10 Career Gallery questions for English 5, Unit 3, Lesson 1."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force", action="store_true",
            help=(
                "Allow changing questions even if student reports exist. "
                "Old answers remain but may not match the updated questions."
            ),
        )

    @transaction.atomic
    def handle(self, *args, **options):
        exhibition = Exhibition.objects.select_for_update().filter(slug="career-gallery").first()
        if exhibition is None:
            raise CommandError(
                "Career Gallery not found. Run 'python manage.py seed_treasure_jobs' first."
            )

        desired_codes = {question["code"] for question in QUESTIONS}
        existing_codes = set(
            ReportQuestion.objects.filter(exhibition=exhibition).values_list("code", flat=True)
        )
        extra_codes = existing_codes - desired_codes
        if extra_codes:
            raise CommandError(
                "This gallery has other report questions not covered by the update: "
                + ", ".join(sorted(extra_codes))
                + ". Nothing was changed. Review those questions in Django Admin first."
            )

        existing_reports = TreasureHuntReport.objects.filter(run__exhibition=exhibition)
        if existing_reports.exists() and not options["force"]:
            raise CommandError(
                "Student reports already exist for this gallery. Nothing was changed. "
                "Updating these questions would also change their wording in old reports. "
                "If these are only pilot reports, back up your database and run "
                "'python manage.py seed_treasure_report_10 --force' if you accept that "
                "previous answers may no longer match the new prompts."
            )

        for question in QUESTIONS:
            ReportQuestion.objects.update_or_create(
                exhibition=exhibition,
                code=question["code"],
                defaults={
                    "position": question["position"],
                    "prompt": question["prompt"],
                    "hint": question["hint"],
                    "required": True,
                },
            )

        count = ReportQuestion.objects.filter(exhibition=exhibition).count()
        if count != 10:
            raise CommandError(f"Expected 10 questions; got {count}. Changes rolled back.")

        self.stdout.write(self.style.SUCCESS(
            f"Career Gallery report updated to {count} required questions. "
            "Job exhibits and saved answers were not modified."
        ))
