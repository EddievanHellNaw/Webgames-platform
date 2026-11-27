"""Add ten Unit 3 Lesson 1 practice job ads to the existing Career Gallery.

Place this file in: treasure_hunt/management/commands/seed_treasure_jobs_extra.py
Run: python manage.py seed_treasure_jobs_extra

The nine original student exhibits and the report questions are not modified.
Rerunning this command updates only these ten additional exhibits by their unique slugs.
All companies, vacancies, salaries, and application procedures below are fictional.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from treasure_hunt.models import Exhibition, Exhibit


EXTRA_JOBS = [
    {
        "slug": "unit3-hotel-receptionist",
        "title": "Hotel Receptionist",
        "organization": "Sunrise Hotel",
        "category": "Hotels & tourism",
        "location": "San Luis Potosí, SLP",
        "salary": "MXN $11,500 per month",
        "schedule": "Full-time; morning or evening shift",
        "introduction": "We are looking for a friendly receptionist to welcome our guests.",
        "requirements": "Good communication skills\nBasic computer skills\nOne year of work experience\nEnglish is helpful",
        "responsibilities": "Answer phone calls\nWelcome guests and answer questions\nFile documents and manage reservations",
        "benefits": "Medical insurance\nOne free meal per workday",
        "extra_info": "To apply: Bring your CV to the hotel reception. Ask for the hiring manager. Interviews are on Thursdays.",
        "icon": "🏨",
        "position": 10,
    },
    {
        "slug": "unit3-cafe-assistant-manager",
        "title": "Café Assistant Manager",
        "organization": "Morning Cup Café",
        "category": "Food & management",
        "location": "San Luis Potosí, SLP",
        "salary": "MXN $12,000 per month plus a bonus",
        "schedule": "Full-time; Monday to Saturday; some overtime",
        "introduction": "Our café needs an assistant manager to help the team serve customers.",
        "requirements": "A university degree\nTwo years of work experience\nGood organization and communication skills",
        "responsibilities": "Help the manager plan the work schedule\nOrganize staff duties\nHelp customers with problems",
        "benefits": "Grocery vouchers\nMonthly punctuality bonus",
        "extra_info": "To apply: Send your CV and a short cover letter to the café's hiring team. Applications close in two weeks.",
        "icon": "☕",
        "position": 11,
    },
    {
        "slug": "unit3-restaurant-cashier",
        "title": "Restaurant Cashier",
        "organization": "Fresh Bite Restaurant",
        "category": "Food & customer service",
        "location": "Soledad de Graciano Sánchez, SLP",
        "salary": "MXN $6,500 per month",
        "schedule": "Part-time; afternoons, Monday to Friday",
        "introduction": "Would you like to work with people? Join our friendly restaurant team!",
        "requirements": "Basic math skills\nBe friendly and responsible\nNo previous work experience needed",
        "responsibilities": "Take payments and give change\nAnswer customer questions\nKeep the cashier area clean",
        "benefits": "Free lunch on workdays\nPaid training",
        "extra_info": "To apply: Fill out a job application at the restaurant. Interviews are held every Friday.",
        "icon": "💳",
        "position": 12,
    },
    {
        "slug": "unit3-bookstore-sales-assistant",
        "title": "Bookstore Sales Assistant",
        "organization": "Page by Page Bookstore",
        "category": "Retail & sales",
        "location": "Downtown San Luis Potosí",
        "salary": "MXN $7,200 per month",
        "schedule": "Part-time; afternoons and Saturdays",
        "introduction": "Do you enjoy books and meeting people? We are hiring a sales assistant.",
        "requirements": "Good communication skills\nBasic computer skills\nEnjoy helping customers",
        "responsibilities": "Help customers find books\nOrganize books on the shelves\nWork at the cash register",
        "benefits": "Employee discount on books\nSales bonus",
        "extra_info": "To apply: Bring your résumé to the store before the end of the month. All candidates may be invited to an interview.",
        "icon": "📖",
        "position": 13,
    },
    {
        "slug": "unit3-it-support-assistant",
        "title": "IT Support Assistant",
        "organization": "Blue Circuit Solutions",
        "category": "Information technology",
        "location": "San Luis Potosí, SLP",
        "salary": "MXN $14,500 per month",
        "schedule": "Full-time; Monday to Friday, 9 a.m.–6 p.m.",
        "introduction": "Help our office workers solve simple computer problems.",
        "requirements": "A degree or studies in information technology\nGood computer skills\nAbility to solve problems\nSome work experience is helpful",
        "responsibilities": "Help workers with computer problems\nInstall basic software\nCheck computers and keep records",
        "benefits": "Medical insurance\nTraining courses",
        "extra_info": "To apply: Send your CV and a list of your computer skills to the recruitment team. Selected candidates will attend an interview.",
        "icon": "💻",
        "position": 14,
    },
    {
        "slug": "unit3-auto-mechanic",
        "title": "Auto Mechanic",
        "organization": "Fast Fix Auto Workshop",
        "category": "Repairs & manual work",
        "location": "San Luis Potosí, SLP",
        "salary": "MXN $12,500 per month",
        "schedule": "Full-time; Monday to Saturday; occasional overtime",
        "introduction": "We need a careful mechanic to repair cars and help customers.",
        "requirements": "Two years of experience repairing cars\nKnowledge of basic tools\nAbility to work safely\nNo university degree required",
        "responsibilities": "Find and repair simple car problems\nCheck engines and brakes\nExplain repairs to customers",
        "benefits": "Work uniform\nYearly bonus",
        "extra_info": "To apply: Fill out an application at the workshop. There is a short practical test during the interview.",
        "icon": "🔧",
        "position": 15,
    },
    {
        "slug": "unit3-junior-graphic-designer",
        "title": "Junior Graphic Designer",
        "organization": "Bright Ideas Studio",
        "category": "Design & creative work",
        "location": "Remote (work from home)",
        "salary": "MXN $10,200 per month",
        "schedule": "Part-time; flexible hours, 25 hours per week",
        "introduction": "Are you creative? Design posters and social media pictures for our clients.",
        "requirements": "A portfolio with examples of your work\nComputer design skills\nGood organization\nNo previous job experience required",
        "responsibilities": "Make simple posters and online ads\nEdit pictures\nFinish projects before the deadline",
        "benefits": "Remote work\nFlexible work hours",
        "extra_info": "To apply: Send your résumé and a small portfolio to the studio's hiring team. Interviews are online.",
        "icon": "🎨",
        "position": 16,
          },
    {
        "slug": "unit3-customer-service-representative",
        "title": "Customer Service Representative",
        "organization": "ConnectNow Services",
        "category": "Customer service",
        "location": "San Luis Potosí, SLP",
        "salary": "MXN $10,500 per month",
        "schedule": "Full-time; evening shift; one weekend day off",
        "introduction": "We are looking for people who enjoy talking and solving problems.",
        "requirements": "Speak Spanish and English\nGood communication skills\nBasic computer skills\nStay calm when work is busy",
        "responsibilities": "Answer calls from customers\nExplain services and answer questions\nWrite short reports about problems",
        "benefits": "Medical insurance\nPerformance bonus",
        "extra_info": "To apply: Complete the job application on the company's recruitment website. An interview is required.",
        "icon": "🎧",
        "position": 17,
    },
    {
        "slug": "unit3-science-museum-guide",
        "title": "Science Museum Guide",
        "organization": "Discovery Science Museum",
        "category": "Education & museums",
        "location": "San Luis Potosí, SLP",
        "salary": "MXN $8,500 per month",
        "schedule": "Part-time; Tuesday to Saturday, mornings",
        "introduction": "Help visitors learn about science in a fun and friendly museum.",
        "requirements": "Enjoy science and education\nGood speaking skills\nEnglish is helpful\nNo university degree required",
        "responsibilities": "Welcome museum visitors\nExplain simple science activities\nAnswer questions from children and adults",
        "benefits": "Free museum entry\nPaid training",
        "extra_info": "To apply: Send your CV and a short paragraph about why you like museums. Applications close in three weeks.",
        "icon": "🔭",
        "position": 18,
    },
    {
        "slug": "unit3-event-assistant",
        "title": "Event Assistant",
        "organization": "City Events Team",
        "category": "Events & organization",
        "location": "San Luis Potosí, SLP; different event locations",
        "salary": "MXN $800 per event",
        "schedule": "Temporary work; mainly Friday evenings and weekends",
        "introduction": "Help our team prepare small events, shows, and local celebrations.",
        "requirements": "Good teamwork skills\nBe organized and on time\nBe available on weekends\nNo previous experience required",
        "responsibilities": "Prepare tables and materials\nWelcome visitors\nHelp the team clean up after events",
        "benefits": "Transportation support\nMeals during long events",
        "extra_info": "To apply: Fill out a job application and tell us which days you are available. Ask for the event coordinator.",
        "icon": "🎟️",
        "position": 19,
    },
]


class Command(BaseCommand):
    help = "Add/update ten fictional Unit 3 job ads; preserve the original nine student exhibits."

    @transaction.atomic
    def handle(self, *args, **options):
        try:
            exhibition = Exhibition.objects.get(slug="career-gallery")
        except Exhibition.DoesNotExist as exc:
            raise CommandError(
                "Career Gallery not found. Run 'python manage.py seed_treasure_jobs' first."
            ) from exc

        created = 0
        updated = 0
        for job in EXTRA_JOBS:
            _exhibit, was_created = Exhibit.objects.update_or_create(
                exhibition=exhibition,
                slug=job["slug"],
                defaults={
                    **{k: v for k, v in job.items() if k != "slug"},
                    "is_active": True,
                },
            )
            if was_created:
                created += 1
            else:
                updated += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Added {created} job(s), updated {updated} job(s). "
                f"Career Gallery now contains {exhibition.exhibits.count()} exhibits "
                f"({exhibition.exhibits.filter(is_active=True).count()} active). "
                f"Existing report questions were not changed."
            )
        )
