from django.core.management.base import BaseCommand
from treasure_hunt.models import Exhibition, Exhibit, ReportQuestion


JOBS = [
    {
        "slug": "style-corrector-remote", "title": "Style Corrector", "organization": "Editorial Office",
        "category": "Editing & language", "location": "Office or remote", "salary": "MXN $4,000 every two weeks",
        "schedule": "Morning shift; one day off each week", "icon": "✍️", "position": 1,
        "introduction": "This job is for someone who reads carefully and helps improve writing.",
        "requirements": "Have a portfolio of your work\nBe a good reader\nBe good at giving helpful criticism",
        "responsibilities": "Read and correct written texts",
        "benefits": "Office space\nRemote work is possible\nOne day off per week",
        "extra_info": "The original student advertisement mentions remote work and a morning shift.",
    },
    {
        "slug": "style-editor-publishing", "title": "Style Editor", "organization": "Great Random House",
        "category": "Publishing", "location": "Not specified", "salary": "MXN $12,000 every two weeks",
        "schedule": "Not specified", "icon": "📚", "position": 2,
        "introduction": "Work with written material at a publishing house.",
        "requirements": "A related university degree or specialization\nWork experience",
        "responsibilities": "Edit written texts",
        "benefits": "Work insurance\nOther employment benefits (not listed)",
        "extra_info": "The student advertisement does not give a city or exact schedule.",
    },
    {
        "slug": "basketball-coach", "title": "Basketball Coach", "organization": "Sports Team",
        "category": "Sports & training", "location": "San Luis Potosí", "salary": "MXN $4,000–$5,000 per weekend",
        "schedule": "Weekends", "icon": "🏀", "position": 3,
        "introduction": "Help basketball players train and work together as a team.",
        "requirements": "A bachelor's degree in sports\nAt least 30 years old (as written in the sample)\nExperience leading teams",
        "responsibilities": "Coach basketball players\nLead a team",
        "benefits": "Not listed",
        "extra_info": "This is a fictional classroom advertisement. The age condition comes from the student sample.",
    },
    {
        "slug": "literary-proofreader", "title": "Proofreader", "organization": "Star Editorial",
        "category": "Editing & language", "location": "Not specified", "salary": "Not specified",
        "schedule": "Not specified", "icon": "📝", "position": 4,
        "introduction": "Read books and correct mistakes before publication.",
        "requirements": "Study language\nHave experience correcting texts\nEnjoy literature",
        "responsibilities": "Correct written texts",
        "benefits": "Grocery vouchers\nYearly bonus",
        "extra_info": "The original advertisement describes the pay as good but does not give a clear amount.",
    },
    {
        "slug": "language-style-corrector", "title": "Language Corrector", "organization": "Language Services",
        "category": "Editing & language", "location": "Not specified", "salary": "MXN $6,849 per month",
        "schedule": "Not specified", "icon": "🔎", "position": 5,
        "introduction": "Help people write clear and correct texts.",
        "requirements": "Good knowledge of languages\nAnalysis skills\nExperience correcting texts",
        "responsibilities": "Find and correct language mistakes",
        "benefits": "Grocery vouchers\nMedical insurance",
        "extra_info": "The salary is kept as written in the student advertisement.",
    },
    {
        "slug": "forest-keeper", "title": "Forest Keeper", "organization": "Nature Protection Team",
        "category": "Nature & environment", "location": "Huasteca Potosina, Tamaulipas, Veracruz, or Amazon region in Brazil",
        "salary": "MXN $20,000 per month", "schedule": "Not specified", "icon": "🌿", "position": 6,
        "introduction": "Work outdoors to care for forests and nature.",
        "requirements": "Know how to create maps\nLove nature",
        "responsibilities": "Create maps\nProtect and conserve biodiversity",
        "benefits": "Not listed",
        "extra_info": "The student sample lists several possible work regions.",
    },
    {
        "slug": "environmental-researcher", "title": "Environmental Researcher", "organization": "UNAM, Morelia campus (student sample)",
        "category": "Research & science", "location": "Morelia, Michoacán", "salary": "MXN $50,000 per weekend (as written)",
        "schedule": "Weekend pay period mentioned; actual work schedule not specified", "icon": "🔬", "position": 7,
        "introduction": "Study environmental geography in a research center.",
        "requirements": "An academic degree\nA completed doctorate\nScientific publications and research experience",
        "responsibilities": "Carry out scientific research",
        "benefits": "Not listed",
        "extra_info": "This is a fictional student-created listing. It is not an actual UNAM vacancy.",
    },
    {
        "slug": "school-administrator", "title": "School Administrator", "organization": "School Office",
        "category": "Education & administration", "location": "Downtown (city not specified)", "salary": "MXN $300 per week",
        "schedule": "Not specified", "icon": "🏫", "position": 8,
        "introduction": "Help a school with administrative work.",
        "requirements": "A university major\nComputer skills\nWork experience",
        "responsibilities": "Help organize school office tasks",
        "benefits": "Grocery vouchers\nYearly bonus",
        "extra_info": "Pay and benefits are copied from the student sample for the language activity.",
    },
    {
        "slug": "kitchen-helper", "title": "Kitchen Helper", "organization": "The Great Kitchen",
        "category": "Food & service", "location": "At the restaurant (city not specified)",
        "salary": "MXN $2,000 per weekend", "schedule": "Weekends", "icon": "🍳", "position": 9,
        "introduction": "Help the kitchen team prepare food for customers.",
        "requirements": "Work quickly\nWork efficiently\nKnow how to cook",
        "responsibilities": "Help prepare meals in the kitchen",
        "benefits": "Meals at the restaurant",
        "extra_info": "The student advertisement says that people who cook well are welcome.",
    },
]

QUESTIONS = [
    ("weekend_job", "Find a job with weekend work. What is the job, and how much does it pay?",
     "Look at the schedule and pay.", 1),
    ("nature_job", "Find a job for someone who likes nature. Write two things this person must do.",
     "Look for the responsibilities.", 2),
    ("remote_job", "Which job offers remote work? Write its pay and schedule.",
     "Remote means working away from the office.", 3),
    ("benefits_job", "Find a job that offers two benefits. Name the job and both benefits.",
     "Benefits are extras, such as insurance or vouchers.", 4),
    ("university_job", "Find a job that requires a university degree. What education does it require?",
     "More than one exhibit may have a correct answer.", 5),
    ("personal_choice", "Choose two jobs. Compare their pay or requirements. Which job would you like, and why?",
     "Use: 'Job A pays ... but Job B pays ...' or 'I would like to ... because ...'", 6),
]


class Command(BaseCommand):
    help = "Create/update the sample Career Gallery from the nine student-created job advertisements."

    def handle(self, *args, **options):
        exhibition, _ = Exhibition.objects.update_or_create(
            slug="career-gallery",
            defaults={
                "title": "The Career Gallery",
                "subtitle": "A job-hunting treasure hunt",
                "introduction": "You are visiting a museum of job advertisements. Open the exhibits, collect clues, and complete your report. There may be more than one correct answer.",
                "is_active": True,
            },
        )
        for info in JOBS:
            Exhibit.objects.update_or_create(
                exhibition=exhibition,
                slug=info["slug"],
                defaults={key: value for key, value in info.items() if key != "slug"},
            )
        for code, prompt, hint, position in QUESTIONS:
            ReportQuestion.objects.update_or_create(
                exhibition=exhibition, code=code,
                defaults={"prompt": prompt, "hint": hint, "position": position, "required": True},
            )
        self.stdout.write(self.style.SUCCESS(
            f"Career Gallery ready: {exhibition.exhibits.count()} exhibits and {exhibition.questions.count()} questions."
        ))
