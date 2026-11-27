from django.contrib import admin
from .models import Exhibition, Exhibit, ExhibitSection, ReportQuestion, TreasureHuntRun, TreasureHuntReport


class ExhibitInline(admin.StackedInline):
    model = Exhibit
    extra = 0
    fields = (
        "position", "is_active", "slug", "title", "organization", "category",
        "location", "salary", "schedule", "introduction", "requirements",
        "responsibilities", "benefits", "extra_info", "icon",
    )


class QuestionInline(admin.TabularInline):
    model = ReportQuestion
    extra = 0


class ExhibitSectionInline(admin.TabularInline):
    model = ExhibitSection
    extra = 0


@admin.register(Exhibit)
class ExhibitAdmin(admin.ModelAdmin):
    list_display = ("title", "exhibition", "category", "position", "is_active")
    list_filter = ("exhibition", "is_active")
    inlines = [ExhibitSectionInline]


@admin.register(Exhibition)
class ExhibitionAdmin(admin.ModelAdmin):
    list_display = ("title", "created_by", "slug", "is_active")
    list_filter = ("is_active", "created_by")
    prepopulated_fields = {"slug": ("title",)}
    inlines = [ExhibitInline, QuestionInline]


@admin.register(TreasureHuntRun)
class TreasureHuntRunAdmin(admin.ModelAdmin):
    list_display = ("game_session", "exhibition", "created_at")
    list_select_related = ("game_session", "exhibition")


@admin.register(TreasureHuntReport)
class TreasureHuntReportAdmin(admin.ModelAdmin):
    list_display = ("participant", "run", "submitted_at", "updated_at")
    readonly_fields = ("answers", "updated_at", "submitted_at")
