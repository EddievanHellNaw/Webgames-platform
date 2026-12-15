"""
URL configuration for webgames_project project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path("", RedirectView.as_view(url="/games/dashboard/", permanent=False)),

    path("admin/", admin.site.urls),

    path("accounts/", include("django.contrib.auth.urls")),

    path("games/", include("games.urls")),

    path("sessions/", include("sessions.urls")),
    
    path("fantasy-roles/", include("fantasy_roles.urls")),
    path("rise-and-roll/", include("rise_and_roll.urls")),
    path("word-heist/", include("word_heist.urls")),
    path("roleplay/", include("roleplay.urls"),),

    path(
        "choose-adventure/",
        include("choose_adventure.urls"),
    ),

    path("treasure-hunt/", include("treasure_hunt.urls")),
    path("creator/", include("creator.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
