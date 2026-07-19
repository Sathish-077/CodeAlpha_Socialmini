import re

from django import template
from django.urls import reverse
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

_HASHTAG_RE = re.compile(r'#(\w+)')


@register.inclusion_tag('core/_avatar.html')
def avatar(user, size='sm'):
    profile = getattr(user, 'profile', None)
    return {'user': user, 'profile': profile, 'size': size}


@register.filter
def dict_get(mapping, key):
    return mapping.get(key)


@register.filter
def linkify_hashtags(text):
    escaped = escape(text or '')

    def replace(match):
        tag = match.group(1)
        url = reverse('hashtag', kwargs={'tag_name': tag.lower()})
        return f'<a href="{url}" class="hashtag-link">#{tag}</a>'

    return mark_safe(_HASHTAG_RE.sub(replace, escaped))
