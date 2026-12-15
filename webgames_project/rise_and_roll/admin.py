from django.contrib import admin

from .models import Activity, Board, Challenge, Space


class SpaceInline(admin.TabularInline):
    model = Space
    extra = 0


class ChallengeInline(admin.StackedInline):
    model = Challenge
    extra = 0


@admin.register(Board)
class BoardAdmin(admin.ModelAdmin):
    inlines = [SpaceInline]


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ["title", "level", "is_active"]
    list_filter = ["level", "is_active"]
    inlines = [ChallengeInline]
