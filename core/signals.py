from django.db.models.signals import post_save
from django.contrib.auth.models import User
from django.dispatch import receiver
import random

from .models import Profile


@receiver(post_save, sender=User)
def create_or_update_profile(sender, instance, created, **kwargs):
    if created:
        colors = ['#3b82f6', '#ffb648', '#3ddc97', '#4cc9f0', '#a78bfa', '#f472b6', '#fb923c', '#38bdf8']
        Profile.objects.get_or_create(
            user=instance,
            defaults={'avatar_color': random.choice(colors)}
        )
