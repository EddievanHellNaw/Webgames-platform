# Create your views here.
from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from .models import GameTemplate
from sessions.models import GameSession


@login_required
def teacher_dashboard(request):
    games = GameTemplate.objects.all().order_by("title")
    recent_sessions = GameSession.objects.filter(teacher=request.user).select_related(
        "game_template",
    ).order_by("-created_at", "-pk")[:5]

    return render(
        request,
        "games/teacher_dashboard.html",
        {
            "games": games,
            "recent_sessions": recent_sessions,
        },
    )
