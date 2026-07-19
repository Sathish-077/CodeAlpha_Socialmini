import re

from django.contrib.auth.models import User
from django.core.paginator import Paginator

HASHTAG_RE = re.compile(r'#(\w+)')
MENTION_RE = re.compile(r'@(\w+)')


def extract_hashtags(text):
    return {tag.lower() for tag in HASHTAG_RE.findall(text or '')}


def extract_mentioned_users(text):
    usernames = set(MENTION_RE.findall(text or ''))
    if not usernames:
        return User.objects.none()
    return User.objects.filter(username__in=usernames)


def paginate_queryset(request, queryset, per_page=12):
    paginator = Paginator(queryset, per_page)
    page_obj = paginator.get_page(request.GET.get('page') or 1)
    return page_obj, page_obj.has_next()
