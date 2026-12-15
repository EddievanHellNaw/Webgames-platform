from django.contrib import admin

from .models import (
    BoardSpecialSpace, BoardTemplate, ChallengeCategory, HeistFeature,
    TreasurePlacement, VocabularyActivity, VocabularyChallenge,
)


class TreasureInline(admin.TabularInline):
    model = TreasurePlacement


@admin.register(BoardTemplate)
class BoardAdmin(admin.ModelAdmin):
    inlines = [TreasureInline]
    list_display = ("name", "width", "height", "is_active")


@admin.register(VocabularyActivity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ("title", "level", "is_active")
    list_filter = ("level", "is_active")


@admin.register(VocabularyChallenge)
class ChallengeAdmin(admin.ModelAdmin):
    list_display = ("prompt", "activity", "category", "format", "is_active")
    list_filter = ("activity", "category", "format", "is_active")


admin.site.register(ChallengeCategory)
admin.site.register(HeistFeature)
admin.site.register(BoardSpecialSpace)
