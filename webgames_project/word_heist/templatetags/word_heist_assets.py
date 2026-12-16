from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def word_heist_logo_url():
    path = "word_heist/img/word-heist-logo.png"
    return static(path) if finders.find(path) else ""
