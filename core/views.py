from datetime import timedelta

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.views.decorators.http import require_POST, require_GET
from django.db.models import Q, Count
from django.contrib import messages
from django.utils import timezone
import json
import random

from .models import (
    Profile, Post, PostImage, Comment, CommentLike, Like, Follow, FollowRequest,
    Message, Notification, Story, StoryView, StoryReaction, Hashtag,
    SavedPost, Collection, CollectionItem, Reel, ReelLike, ReelComment, ReelCommentLike, ReelSave,
)
from .forms import RegisterForm, LoginForm, PostForm, CommentForm, ProfileEditForm, MessageForm
from .utils import extract_hashtags, extract_mentioned_users, paginate_queryset


def notify(recipient, actor, verb, post=None, reel=None):
    if recipient.id == actor.id:
        return
    Notification.objects.create(recipient=recipient, actor=actor, verb=verb, post=post, reel=reel)


def get_or_create_profile(user):
    profile, _ = Profile.objects.get_or_create(user=user)
    return profile


# ── Auth Views ──────────────────────────────────────────────────────────────

def register_view(request):
    if request.user.is_authenticated:
        return redirect('feed')
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    user = form.save()
            except IntegrityError:
                # Two requests raced past validation with the same username
                # (double-submit / resubmit) — the DB's UNIQUE constraint is
                # the actual source of truth, so surface it as a form error.
                form.add_error('username', 'A user with that username already exists.')
            else:
                # Profile is auto-created by signal in signals.py
                login(request, user)
                return redirect('feed')
    else:
        form = RegisterForm()
    return render(request, 'core/register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('feed')
    error = None
    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            identifier = form.cleaned_data['username_or_email'].strip()
            password = form.cleaned_data['password']

            user = None
            if '@' in identifier:
                user_obj = User.objects.filter(email__iexact=identifier).first()
                if user_obj:
                    user = authenticate(request, username=user_obj.username, password=password)
            else:
                user = authenticate(request, username=identifier, password=password)

            if user:
                login(request, user)
                get_or_create_profile(user)
                return redirect('feed')
            error = 'Invalid username/email or password.'
        else:
            error = 'Please enter a valid username or email and password.'
    else:
        form = LoginForm()

    return render(request, 'core/login.html', {'error': error, 'form': form})


@login_required
def logout_view(request):
    logout(request)
    return redirect('login')


# ── Feed ────────────────────────────────────────────────────────────────────

@login_required
def feed_view(request):
    get_or_create_profile(request.user)
    # Posts + reels from people the user follows + own content
    following_ids = Follow.objects.filter(follower=request.user).values_list('following_id', flat=True)
    author_filter = Q(author__in=following_ids) | Q(author=request.user)

    posts_qs = Post.objects.filter(author_filter & Q(is_archived=False)) \
        .select_related('author', 'author__profile').prefetch_related('likes', 'comments', 'images')
    reels_qs = Reel.objects.filter(author_filter & Q(is_archived=False)) \
        .select_related('author', 'author__profile').prefetch_related('likes', 'comments')

    feed_items = sorted(
        [{'type': 'post', 'obj': p} for p in posts_qs] + [{'type': 'reel', 'obj': r} for r in reels_qs],
        key=lambda item: item['obj'].created_at, reverse=True,
    )
    page_obj, has_next = paginate_queryset(request, feed_items)

    liked_post_ids = set(Like.objects.filter(user=request.user).values_list('post_id', flat=True))
    saved_post_ids = set(SavedPost.objects.filter(user=request.user).values_list('post_id', flat=True))
    liked_reel_ids = set(ReelLike.objects.filter(user=request.user).values_list('reel_id', flat=True))
    saved_reel_ids = set(ReelSave.objects.filter(user=request.user).values_list('reel_id', flat=True))

    context = {
        'feed_items': page_obj,
        'has_next': has_next,
        'next_query': f'page={page_obj.next_page_number()}&ajax=1' if has_next else '',
        'liked_post_ids': liked_post_ids,
        'saved_post_ids': saved_post_ids,
        'liked_reel_ids': liked_reel_ids,
        'saved_reel_ids': saved_reel_ids,
    }

    if request.GET.get('ajax'):
        return render(request, 'core/_feed_list.html', context)

    # Suggested users: not yet following, not self
    suggested = User.objects.exclude(id=request.user.id).exclude(id__in=following_ids).order_by('?')[:5]

    return render(request, 'core/feed.html', {
        **context,
        'suggested': suggested,
        'post_form': PostForm(user=request.user),
        'story_groups': get_story_groups(request.user, following_ids),
    })


# ── Stories ──────────────────────────────────────────────────────────────────

def get_story_groups(user, following_ids):
    visible_author_ids = list(following_ids) + [user.id]
    stories = list(
        Story.active().filter(author_id__in=visible_author_ids)
        .select_related('author__profile').order_by('author_id', 'created_at')
    )
    viewed_ids = set(StoryView.objects.filter(viewer=user, story__in=stories).values_list('story_id', flat=True))

    groups = {}
    for story in stories:
        group = groups.setdefault(story.author_id, {'author': story.author, 'stories': [], 'has_unseen': False})
        group['stories'].append(story)
        if story.id not in viewed_ids:
            group['has_unseen'] = True

    # own story tile always first (even with no stories), then unseen, then seen
    return sorted(
        groups.values(),
        key=lambda g: (g['author'].id != user.id, not g['has_unseen']),
    )


@login_required
@require_POST
def story_create(request):
    image = request.FILES.get('image')
    caption = request.POST.get('caption', '').strip()[:Story.CAPTION_MAX_LENGTH]
    if not image:
        messages.error(request, 'Choose an image for your story.')
        return redirect('feed')
    if image.size > PostForm.MAX_IMAGE_BYTES:
        messages.error(request, 'Story image must be smaller than 5MB.')
        return redirect('feed')
    Story.objects.create(author=request.user, image=image, caption=caption)
    messages.success(request, 'Story posted! It disappears in 24 hours.')
    return redirect('feed')


@login_required
def story_view(request, username):
    author = get_object_or_404(User, username=username)
    stories = list(
        Story.active().filter(author=author)
        .select_related('shared_post', 'shared_post__author', 'shared_post__author__profile')
        .prefetch_related('shared_post__images')
        .order_by('created_at')
    )
    if not stories:
        messages.info(request, 'No active stories.')
        return redirect('feed')

    idx = max(0, min(int(request.GET.get('n', 0) or 0), len(stories) - 1))
    current = stories[idx]
    is_owner = author == request.user
    if not is_owner:
        StoryView.objects.get_or_create(story=current, viewer=request.user)

    viewers = []
    my_reaction = None
    if is_owner:
        reactions_by_user = {
            r.user_id: r.emoji
            for r in StoryReaction.objects.filter(story=current)
        }
        views = StoryView.objects.filter(story=current).select_related('viewer', 'viewer__profile')
        viewers = [
            {'user': v.viewer, 'viewed_at': v.viewed_at, 'emoji': reactions_by_user.get(v.viewer_id)}
            for v in views
        ]
    else:
        reaction = StoryReaction.objects.filter(story=current, user=request.user).first()
        my_reaction = reaction.emoji if reaction else None

    return render(request, 'core/story_view.html', {
        'author': author,
        'stories': stories,
        'current': current,
        'idx': idx,
        'has_next': idx < len(stories) - 1,
        'has_prev': idx > 0,
        'is_owner': is_owner,
        'viewers': viewers,
        'reaction_emojis': StoryReaction.DEFAULT_EMOJIS,
        'my_reaction': my_reaction,
    })


@login_required
@require_POST
def story_delete(request, story_id):
    story = get_object_or_404(Story, id=story_id, author=request.user)
    story.delete()
    return redirect('feed')


@login_required
@require_POST
def story_react(request, story_id):
    story = get_object_or_404(Story, id=story_id)
    if story.is_expired():
        return JsonResponse({'error': 'This story has expired.'}, status=404)
    if story.author_id == request.user.id:
        return JsonResponse({'error': "You can't react to your own story."}, status=400)

    data = json.loads(request.body)
    emoji = (data.get('emoji') or '').strip()
    if emoji not in StoryReaction.DEFAULT_EMOJIS:
        return JsonResponse({'error': 'Invalid emoji.'}, status=400)

    existing = StoryReaction.objects.filter(story=story, user=request.user).first()
    if existing and existing.emoji == emoji:
        existing.delete()
        return JsonResponse({'reacted': False, 'emoji': None})

    if existing:
        existing.emoji = emoji
        existing.save(update_fields=['emoji'])
    else:
        StoryReaction.objects.create(story=story, user=request.user, emoji=emoji)
        notify(story.author, request.user, Notification.STORY_REACTION)

    return JsonResponse({'reacted': True, 'emoji': emoji})


@login_required
@require_POST
def story_reply(request, story_id):
    story = get_object_or_404(Story, id=story_id)
    if story.author_id == request.user.id:
        return JsonResponse({'error': "You can't reply to your own story."}, status=400)
    data = json.loads(request.body)
    content = data.get('content', '').strip()
    if not content or len(content) > Message.MAX_LENGTH:
        return JsonResponse({'success': False}, status=400)
    Message.objects.create(sender=request.user, recipient=story.author, content=content, reply_to_story=story)
    notify(story.author, request.user, Notification.STORY_REPLY)
    return JsonResponse({'success': True})


@login_required
@require_POST
def share_to_story(request, post_id):
    post = get_object_or_404(Post, id=post_id)
    Story.objects.create(author=request.user, shared_post=post)
    messages.success(request, 'Shared to your story! It disappears in 24 hours.')
    return redirect('feed')


# ── Posts ────────────────────────────────────────────────────────────────────

def _sync_post_hashtags_and_tags(post, content, tagged_users):
    hashtags = [Hashtag.objects.get_or_create(name=name)[0] for name in extract_hashtags(content)]
    post.hashtags.set(hashtags)
    post.tagged_users.set(tagged_users)
    for user in tagged_users:
        notify(user, post.author, Notification.TAGGED, post=post)


@login_required
@require_POST
def create_post(request):
    form = PostForm(request.POST, request.FILES, user=request.user)
    if form.is_valid():
        post = form.save(commit=False)
        post.author = request.user
        post.save()
        for order, image in enumerate(form.cleaned_data.get('images') or []):
            PostImage.objects.create(post=post, image=image, order=order)
        _sync_post_hashtags_and_tags(post, post.content, form.cleaned_data.get('tagged_usernames'))
    else:
        all_errors = [err for errs in form.errors.values() for err in errs]
        messages.error(request, ' '.join(all_errors) or 'Could not create post.')
    return redirect('feed')


@login_required
def delete_post(request, post_id):
    post = get_object_or_404(Post, id=post_id, author=request.user)
    post.delete()
    return redirect('feed')


@login_required
def edit_post(request, post_id):
    post = get_object_or_404(Post, id=post_id, author=request.user)
    if request.method == 'POST':
        form = PostForm(request.POST, request.FILES, user=request.user, instance=post)
        if form.is_valid():
            post = form.save()
            _sync_post_hashtags_and_tags(post, post.content, form.cleaned_data.get('tagged_usernames'))
            for order, image in enumerate(form.cleaned_data.get('images') or []):
                PostImage.objects.create(post=post, image=image, order=post.images.count() + order)
            return redirect('post_detail', post_id=post.id)
        messages.error(request, ' '.join(err for errs in form.errors.values() for err in errs) or 'Could not update post.')
    else:
        form = PostForm(user=request.user, instance=post, initial={
            'tagged_usernames': ' '.join(f'@{u.username}' for u in post.tagged_users.all()),
        })
    return render(request, 'core/edit_post.html', {'form': form, 'post': post})


@login_required
@require_POST
def archive_post(request, post_id):
    post = get_object_or_404(Post, id=post_id, author=request.user)
    post.is_archived = not post.is_archived
    post.save(update_fields=['is_archived'])
    if post.is_archived:
        return redirect('archived_posts')
    return redirect('profile', username=request.user.username)


@login_required
def archived_posts_view(request):
    posts = Post.objects.filter(author=request.user, is_archived=True).select_related('author__profile').prefetch_related('images')
    liked_post_ids = set(Like.objects.filter(user=request.user).values_list('post_id', flat=True))
    saved_post_ids = set(SavedPost.objects.filter(user=request.user).values_list('post_id', flat=True))
    return render(request, 'core/archived_posts.html', {
        'posts': posts,
        'liked_post_ids': liked_post_ids,
        'saved_post_ids': saved_post_ids,
    })


@login_required
def post_detail(request, post_id):
    post = get_object_or_404(Post, id=post_id)
    comments = post.comments.filter(parent__isnull=True).select_related('author', 'author__profile').prefetch_related('replies__author__profile')
    liked = Like.objects.filter(user=request.user, post=post).exists()
    saved = SavedPost.objects.filter(user=request.user, post=post).exists()
    is_following = Follow.objects.filter(follower=request.user, following=post.author).exists()
    liked_comment_ids = set(CommentLike.objects.filter(user=request.user, comment__post=post).values_list('comment_id', flat=True))
    return render(request, 'core/post_detail.html', {
        'post': post,
        'comments': comments,
        'liked': liked,
        'saved': saved,
        'liked_comment_ids': liked_comment_ids,
        'comment_form': CommentForm(),
        'is_following': is_following,
    })


# ── Comments ─────────────────────────────────────────────────────────────────

@login_required
@require_POST
def add_comment(request, post_id):
    post = get_object_or_404(Post, id=post_id)
    data = json.loads(request.body)
    content = data.get('content', '').strip()
    parent_id = data.get('parent_id')
    parent = None
    if parent_id:
        parent = get_object_or_404(Comment, id=parent_id, post=post)
        # 1-level cap: replying to a reply collapses onto its top-level parent
        if parent.parent_id:
            parent = parent.parent
    if content:
        comment = Comment.objects.create(post=post, author=request.user, content=content, parent=parent)
        if parent:
            notify(parent.author, request.user, Notification.COMMENT, post=post)
        else:
            notify(post.author, request.user, Notification.COMMENT, post=post)
        for mentioned_user in extract_mentioned_users(content):
            notify(mentioned_user, request.user, Notification.MENTION, post=post)
        profile = get_or_create_profile(request.user)
        return JsonResponse({
            'success': True,
            'id': comment.id,
            'content': comment.content,
            'author': request.user.username,
            'avatar_color': profile.avatar_color,
            'is_premium': profile.is_premium,
            'created_at': comment.created_at.strftime('%b %d, %Y'),
            'parent_id': parent.id if parent else None,
            'count': post.comments.count(),
        })
    return JsonResponse({'success': False}, status=400)


@login_required
def delete_comment(request, comment_id):
    comment = get_object_or_404(Comment, id=comment_id, author=request.user)
    post_id = comment.post_id
    comment.delete()
    return JsonResponse({'success': True})


@login_required
@require_POST
def edit_comment(request, comment_id):
    comment = get_object_or_404(Comment, id=comment_id, author=request.user)
    data = json.loads(request.body)
    content = data.get('content', '').strip()
    if not content:
        return JsonResponse({'success': False}, status=400)
    comment.content = content
    comment.edited = True
    comment.save(update_fields=['content', 'edited'])
    return JsonResponse({'success': True, 'content': comment.content})


@login_required
@require_POST
def toggle_comment_like(request, comment_id):
    comment = get_object_or_404(Comment, id=comment_id)
    like, created = CommentLike.objects.get_or_create(user=request.user, comment=comment)
    if not created:
        like.delete()
        liked = False
    else:
        liked = True
        notify(comment.author, request.user, Notification.LIKE, post=comment.post)
    return JsonResponse({'liked': liked, 'count': comment.likes.count()})


# ── Likes ─────────────────────────────────────────────────────────────────────

@login_required
@require_POST
def toggle_like(request, post_id):
    post = get_object_or_404(Post, id=post_id)
    like, created = Like.objects.get_or_create(user=request.user, post=post)
    if not created:
        like.delete()
        liked = False
    else:
        liked = True
        notify(post.author, request.user, Notification.LIKE, post=post)
    return JsonResponse({'liked': liked, 'count': post.likes.count()})


# ── Save & Collections ───────────────────────────────────────────────────────

@login_required
@require_POST
def toggle_save(request, post_id):
    post = get_object_or_404(Post, id=post_id)
    saved_post, created = SavedPost.objects.get_or_create(user=request.user, post=post)
    if not created:
        saved_post.delete()
        return JsonResponse({'saved': False})
    return JsonResponse({'saved': True})


@login_required
def saved_posts_view(request):
    collections = Collection.objects.filter(owner=request.user)
    collection_id = request.GET.get('collection')

    saved_posts_qs = SavedPost.objects.filter(user=request.user)
    if collection_id:
        saved_posts_qs = saved_posts_qs.filter(collection_items__collection_id=collection_id)
    saved_posts_qs = saved_posts_qs.select_related('post__author', 'post__author__profile').prefetch_related('post__images')

    saved_reels_qs = ReelSave.objects.filter(user=request.user).select_related('reel__author', 'reel__author__profile')
    if collection_id:
        saved_reels_qs = saved_reels_qs.none()

    saved_items = [
        {'type': 'post', 'obj': sp.post, 'saved_at': sp.created_at}
        for sp in saved_posts_qs
    ] + [
        {'type': 'reel', 'obj': sr.reel, 'saved_at': sr.created_at}
        for sr in saved_reels_qs
    ]
    saved_items.sort(key=lambda item: item['saved_at'], reverse=True)

    liked_post_ids = set(Like.objects.filter(user=request.user).values_list('post_id', flat=True))
    liked_reel_ids = set(ReelLike.objects.filter(user=request.user).values_list('reel_id', flat=True))
    return render(request, 'core/saved.html', {
        'saved_items': saved_items,
        'collections': collections,
        'active_collection': int(collection_id) if collection_id else None,
        'liked_post_ids': liked_post_ids,
        'liked_reel_ids': liked_reel_ids,
        'saved_post_ids': {sp.post_id for sp in SavedPost.objects.filter(user=request.user)},
        'saved_reel_ids': {sr.reel_id for sr in ReelSave.objects.filter(user=request.user)},
    })


@login_required
@require_POST
def collection_create(request):
    name = request.POST.get('name', '').strip()[:60]
    if name:
        Collection.objects.get_or_create(owner=request.user, name=name)
    return redirect('saved_posts')


@login_required
@require_POST
def add_to_collection(request, post_id, collection_id):
    post = get_object_or_404(Post, id=post_id)
    collection = get_object_or_404(Collection, id=collection_id, owner=request.user)
    saved_post, _ = SavedPost.objects.get_or_create(user=request.user, post=post)
    item, created = CollectionItem.objects.get_or_create(collection=collection, saved_post=saved_post)
    if not created:
        item.delete()
        return JsonResponse({'added': False})
    return JsonResponse({'added': True})


# ── Share ────────────────────────────────────────────────────────────────────

@login_required
@require_POST
def share_post_to_dm(request, post_id, username):
    post = get_object_or_404(Post, id=post_id)
    target = get_object_or_404(User, username=username)
    if target == request.user:
        return JsonResponse({'error': 'Cannot share to yourself'}, status=400)
    Message.objects.create(sender=request.user, recipient=target, content='', shared_post=post)
    notify(target, request.user, Notification.MESSAGE)
    return JsonResponse({'success': True})


# ── Follow ───────────────────────────────────────────────────────────────────

@login_required
@require_POST
def toggle_follow(request, username):
    target = get_object_or_404(User, username=username)
    if target == request.user:
        return JsonResponse({'error': 'Cannot follow yourself'}, status=400)

    existing_follow = Follow.objects.filter(follower=request.user, following=target).first()
    if existing_follow:
        existing_follow.delete()
        return JsonResponse({'following': False, 'requested': False, 'followers_count': Follow.objects.filter(following=target).count()})

    existing_request = FollowRequest.objects.filter(from_user=request.user, to_user=target).first()
    if existing_request:
        existing_request.delete()
        return JsonResponse({'following': False, 'requested': False, 'followers_count': Follow.objects.filter(following=target).count()})

    if get_or_create_profile(target).is_private:
        FollowRequest.objects.create(from_user=request.user, to_user=target)
        notify(target, request.user, Notification.FOLLOW_REQUEST)
        return JsonResponse({'following': False, 'requested': True, 'followers_count': Follow.objects.filter(following=target).count()})

    Follow.objects.create(follower=request.user, following=target)
    notify(target, request.user, Notification.FOLLOW)
    return JsonResponse({'following': True, 'requested': False, 'followers_count': Follow.objects.filter(following=target).count()})


@login_required
@require_POST
def respond_follow_request(request, request_id, action):
    follow_request = get_object_or_404(FollowRequest, id=request_id, to_user=request.user)
    if action == 'accept':
        Follow.objects.get_or_create(follower=follow_request.from_user, following=request.user)
        notify(follow_request.from_user, request.user, Notification.FOLLOW)
    follow_request.delete()
    return redirect('notifications')


# ── Profiles ─────────────────────────────────────────────────────────────────

@login_required
def profile_view(request, username):
    user = get_object_or_404(User, username=username)
    profile = get_or_create_profile(user)
    is_following = Follow.objects.filter(follower=request.user, following=user).exists()
    is_owner = user == request.user
    has_requested = FollowRequest.objects.filter(from_user=request.user, to_user=user).exists()
    is_locked = profile.is_private and not is_following and not is_owner

    posts = []
    reels = []
    followers = []
    following = []
    if not is_locked:
        posts = Post.objects.filter(author=user, is_archived=False).select_related('author__profile').prefetch_related('images')
        reels = Reel.objects.filter(author=user, is_archived=False).select_related('author__profile')
        followers = Follow.objects.filter(following=user).select_related('follower', 'follower__profile')
        following = Follow.objects.filter(follower=user).select_related('following', 'following__profile')

    liked_post_ids = set(Like.objects.filter(user=request.user).values_list('post_id', flat=True))
    saved_post_ids = set(SavedPost.objects.filter(user=request.user).values_list('post_id', flat=True))
    liked_reel_ids = set(ReelLike.objects.filter(user=request.user).values_list('reel_id', flat=True))
    saved_reel_ids = set(ReelSave.objects.filter(user=request.user).values_list('reel_id', flat=True))

    return render(request, 'core/profile.html', {
        'profile_user': user,
        'profile': profile,
        'posts': posts,
        'reels': reels,
        'is_following': is_following,
        'has_requested': has_requested,
        'is_locked': is_locked,
        'liked_post_ids': liked_post_ids,
        'saved_post_ids': saved_post_ids,
        'liked_reel_ids': liked_reel_ids,
        'saved_reel_ids': saved_reel_ids,
        'followers': followers,
        'following_list': following,
    })


@login_required
def edit_profile(request):
    profile = get_or_create_profile(request.user)
    if request.method == 'POST':
        form = ProfileEditForm(request.POST, request.FILES, instance=profile, user=request.user)
        if form.is_valid():
            # Update user fields
            request.user.first_name = request.POST.get('first_name', '')
            request.user.last_name = request.POST.get('last_name', '')
            request.user.save()
            form.save()
            return redirect('profile', username=request.user.username)
    else:
        form = ProfileEditForm(instance=profile, user=request.user, initial={
            'first_name': request.user.first_name,
            'last_name': request.user.last_name,
        })
    return render(request, 'core/edit_profile.html', {'form': form, 'profile': profile})


# ── Premium ──────────────────────────────────────────────────────────────────

@login_required
def premium_page(request):
    profile = get_or_create_profile(request.user)
    return render(request, 'core/premium.html', {'profile': profile})


@login_required
@require_POST
def premium_upgrade(request):
    profile = get_or_create_profile(request.user)
    if not profile.is_premium:
        profile.activate_premium()
        messages.success(request, "You're now Premium! Enjoy longer posts and profile customization.")
    return redirect('premium')


@login_required
@require_POST
def premium_cancel(request):
    profile = get_or_create_profile(request.user)
    if profile.is_premium:
        profile.cancel_premium()
        messages.success(request, 'Premium canceled. You can resubscribe anytime.')
    return redirect('premium')


# ── Messages ─────────────────────────────────────────────────────────────────

@login_required
def inbox_view(request):
    my_messages = Message.objects.filter(
        Q(sender=request.user) | Q(recipient=request.user)
    ).select_related('sender__profile', 'recipient__profile').order_by('-created_at')

    conversations = {}
    for msg in my_messages:
        partner = msg.recipient if msg.sender_id == request.user.id else msg.sender
        convo = conversations.setdefault(partner.id, {
            'partner': partner,
            'last_message': msg,
            'unread_count': 0,
        })
        if msg.recipient_id == request.user.id and msg.read_at is None:
            convo['unread_count'] += 1

    conversation_list = sorted(conversations.values(), key=lambda c: c['last_message'].created_at, reverse=True)
    return render(request, 'core/inbox.html', {'conversations': conversation_list})


@login_required
def conversation_view(request, username):
    partner = get_object_or_404(User, username=username)
    if partner == request.user:
        return redirect('inbox')

    thread = list(Message.objects.filter(
        Q(sender=request.user, recipient=partner) | Q(sender=partner, recipient=request.user)
    ).select_related(
        'sender__profile', 'recipient__profile',
        'shared_post__author', 'shared_reel__author', 'reply_to_story__author',
    ).prefetch_related('shared_post__images'))

    Message.objects.filter(sender=partner, recipient=request.user, read_at__isnull=True).update(read_at=timezone.now())

    return render(request, 'core/conversation.html', {
        'partner': partner,
        'thread': thread,
        'message_form': MessageForm(),
        'last_message_id': thread[-1].id if thread else 0,
        'is_following': Follow.objects.filter(follower=request.user, following=partner).exists(),
    })


@login_required
@require_POST
def send_message(request, username):
    partner = get_object_or_404(User, username=username)
    if partner == request.user:
        return JsonResponse({'error': 'Cannot message yourself'}, status=400)
    data = json.loads(request.body)
    content = data.get('content', '').strip()
    if not content or len(content) > Message.MAX_LENGTH:
        return JsonResponse({'success': False}, status=400)
    msg = Message.objects.create(sender=request.user, recipient=partner, content=content)
    notify(partner, request.user, Notification.MESSAGE)
    return JsonResponse({
        'success': True,
        'id': msg.id,
        'content': msg.content,
        'sender': request.user.username,
        'created_at': msg.created_at.strftime('%I:%M %p'),
    })


@login_required
@require_GET
def poll_messages(request, username):
    partner = get_object_or_404(User, username=username)
    after_id = int(request.GET.get('after', 0) or 0)
    new_messages = list(Message.objects.filter(
        Q(sender=request.user, recipient=partner) | Q(sender=partner, recipient=request.user),
        id__gt=after_id,
    ).select_related('sender', 'shared_post', 'shared_reel', 'reply_to_story'))

    incoming_ids = [m.id for m in new_messages if m.recipient_id == request.user.id]
    if incoming_ids:
        Message.objects.filter(id__in=incoming_ids).update(read_at=timezone.now())

    return JsonResponse({
        'messages': [
            {
                'id': m.id,
                'content': m.content,
                'sender': m.sender.username,
                'is_mine': m.sender_id == request.user.id,
                'created_at': m.created_at.strftime('%I:%M %p'),
                'shared_post_id': m.shared_post_id,
                'shared_reel_id': m.shared_reel_id,
                'is_story_reply': bool(m.reply_to_story_id),
            }
            for m in new_messages
        ]
    })


# ── Notifications ────────────────────────────────────────────────────────────

@login_required
def notifications_view(request):
    notifications = list(
        Notification.objects.filter(recipient=request.user)
        .select_related('actor__profile', 'post')[:50]
    )
    unread_ids = [n.id for n in notifications if not n.is_read]
    if unread_ids:
        Notification.objects.filter(id__in=unread_ids).update(is_read=True)
    pending_requests = {
        fr.from_user_id: fr.id
        for fr in FollowRequest.objects.filter(to_user=request.user)
    }
    return render(request, 'core/notifications.html', {
        'notifications': notifications,
        'pending_requests': pending_requests,
    })


# ── Search ───────────────────────────────────────────────────────────────────

@login_required
def search_view(request):
    q = request.GET.get('q', '').strip()
    users = []
    posts = []
    if q:
        if q.startswith('#'):
            posts = Post.objects.filter(hashtags__name=q[1:].lower(), is_archived=False)
        else:
            users = User.objects.filter(
                Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q)
            ).exclude(id=request.user.id)[:10]
            posts = Post.objects.filter(
                Q(content__icontains=q) | Q(location__icontains=q), is_archived=False,
            )
        posts = posts.select_related('author', 'author__profile').prefetch_related('images')[:20]

        if request.GET.get('ajax'):
            return JsonResponse({
                'users': [{'username': u.username, 'full_name': u.get_full_name()} for u in users[:5]],
                'posts': [{'id': p.id, 'author': p.author.username, 'content': p.content[:60]} for p in posts[:5]],
            })

    following_ids = set(Follow.objects.filter(follower=request.user).values_list('following_id', flat=True))
    liked_post_ids = set(Like.objects.filter(user=request.user).values_list('post_id', flat=True))
    saved_post_ids = set(SavedPost.objects.filter(user=request.user).values_list('post_id', flat=True))
    return render(request, 'core/search.html', {
        'q': q,
        'users': users,
        'posts': posts,
        'following_ids': following_ids,
        'liked_post_ids': liked_post_ids,
        'saved_post_ids': saved_post_ids,
    })


# ── Explore ──────────────────────────────────────────────────────────────────

def _rank_posts(request, sort):
    base_qs = Post.objects.filter(is_archived=False, is_sponsored=False).select_related('author', 'author__profile').prefetch_related('likes', 'comments', 'images')

    if sort == 'trending':
        since = timezone.now() - timedelta(days=7)
        return base_qs.filter(created_at__gte=since).annotate(
            score=Count('likes', distinct=True) * 2 + Count('comments', distinct=True) * 3 + Count('saves', distinct=True)
        ).order_by('-score', '-created_at')

    if sort == 'recommended':
        following_ids = list(Follow.objects.filter(follower=request.user).values_list('following_id', flat=True))
        friend_of_friend_ids = Follow.objects.filter(follower_id__in=following_ids).exclude(
            following_id__in=following_ids + [request.user.id]
        ).values_list('following_id', flat=True)
        recommended = base_qs.filter(author_id__in=friend_of_friend_ids).annotate(
            score=Count('likes', distinct=True)
        ).order_by('-score', '-created_at')
        if recommended.exists():
            return recommended
        return _rank_posts(request, 'trending')

    return base_qs.order_by('-created_at')


def _interleave_sponsored(posts):
    sponsored = list(Post.objects.filter(is_sponsored=True, is_archived=False).select_related('author', 'author__profile').prefetch_related('images')[:10])
    if not sponsored:
        return posts
    result = []
    for i, post in enumerate(posts):
        result.append(post)
        if (i + 1) % 5 == 0:
            result.append(random.choice(sponsored))
    return result


@login_required
def explore_view(request):
    sort = request.GET.get('sort', 'latest')
    if sort not in ('latest', 'trending', 'recommended'):
        sort = 'latest'
    posts_qs = _rank_posts(request, sort)
    page_obj, has_next = paginate_queryset(request, posts_qs)
    posts = _interleave_sponsored(list(page_obj))

    liked_post_ids = set(Like.objects.filter(user=request.user).values_list('post_id', flat=True))
    saved_post_ids = set(SavedPost.objects.filter(user=request.user).values_list('post_id', flat=True))
    next_query = f'sort={sort}&page={page_obj.next_page_number()}&ajax=1' if has_next else ''

    if request.GET.get('ajax'):
        return render(request, 'core/_post_list.html', {
            'posts': posts, 'has_next': has_next, 'next_query': next_query,
            'liked_post_ids': liked_post_ids, 'saved_post_ids': saved_post_ids,
        })

    return render(request, 'core/explore.html', {
        'posts': posts,
        'sort': sort,
        'has_next': has_next,
        'next_query': next_query,
        'liked_post_ids': liked_post_ids,
        'saved_post_ids': saved_post_ids,
    })


@login_required
def hashtag_view(request, tag_name):
    hashtag = get_object_or_404(Hashtag, name=tag_name.lower())
    posts_qs = hashtag.posts.filter(is_archived=False).select_related('author', 'author__profile').prefetch_related('images').order_by('-created_at')
    page_obj, has_next = paginate_queryset(request, posts_qs)
    liked_post_ids = set(Like.objects.filter(user=request.user).values_list('post_id', flat=True))
    saved_post_ids = set(SavedPost.objects.filter(user=request.user).values_list('post_id', flat=True))
    return render(request, 'core/hashtag.html', {
        'hashtag': hashtag,
        'posts': page_obj,
        'has_next': has_next,
        'next_query': f'page={page_obj.next_page_number()}' if has_next else '',
        'liked_post_ids': liked_post_ids,
        'saved_post_ids': saved_post_ids,
    })


# ── Reels ────────────────────────────────────────────────────────────────────

@login_required
def reels_feed_view(request):
    reels_qs = Reel.objects.filter(is_archived=False).select_related('author', 'author__profile').order_by('-created_at')
    page_obj, has_next = paginate_queryset(request, reels_qs, per_page=8)
    liked_reel_ids = set(ReelLike.objects.filter(user=request.user).values_list('reel_id', flat=True))
    saved_reel_ids = set(ReelSave.objects.filter(user=request.user).values_list('reel_id', flat=True))

    if request.GET.get('ajax'):
        return render(request, 'core/_reel_list.html', {
            'reels': page_obj, 'has_next': has_next,
            'next_query': f'page={page_obj.next_page_number()}&ajax=1' if has_next else '',
            'liked_reel_ids': liked_reel_ids, 'saved_reel_ids': saved_reel_ids,
        })

    return render(request, 'core/reels.html', {
        'reels': page_obj,
        'has_next': has_next,
        'next_query': f'page={page_obj.next_page_number()}&ajax=1' if has_next else '',
        'liked_reel_ids': liked_reel_ids,
        'saved_reel_ids': saved_reel_ids,
    })


@login_required
@require_POST
def reel_create(request):
    video = request.FILES.get('video')
    caption = request.POST.get('caption', '').strip()[:500]
    if not video:
        messages.error(request, 'Choose a video for your reel.')
        return redirect('reels_feed')
    if video.size > Reel.MAX_VIDEO_BYTES:
        messages.error(request, 'Reel video must be smaller than 25MB.')
        return redirect('reels_feed')
    Reel.objects.create(author=request.user, video=video, caption=caption)
    messages.success(request, 'Reel posted!')
    return redirect('reels_feed')


@login_required
def reel_detail(request, reel_id):
    reel = get_object_or_404(Reel.objects.select_related('author', 'author__profile'), id=reel_id)
    comments = reel.comments.filter(parent__isnull=True).select_related('author', 'author__profile').prefetch_related('replies__author__profile')
    liked = ReelLike.objects.filter(user=request.user, reel=reel).exists()
    saved = ReelSave.objects.filter(user=request.user, reel=reel).exists()
    liked_comment_ids = set(ReelCommentLike.objects.filter(user=request.user, comment__reel=reel).values_list('comment_id', flat=True))
    return render(request, 'core/reel_detail.html', {
        'reel': reel,
        'comments': comments,
        'liked': liked,
        'saved': saved,
        'liked_comment_ids': liked_comment_ids,
    })


@login_required
@require_POST
def toggle_reel_like(request, reel_id):
    reel = get_object_or_404(Reel, id=reel_id)
    like, created = ReelLike.objects.get_or_create(user=request.user, reel=reel)
    if not created:
        like.delete()
        liked = False
    else:
        liked = True
        notify(reel.author, request.user, Notification.LIKE, reel=reel)
    return JsonResponse({'liked': liked, 'count': reel.likes.count()})


@login_required
@require_POST
def toggle_reel_save(request, reel_id):
    reel = get_object_or_404(Reel, id=reel_id)
    save, created = ReelSave.objects.get_or_create(user=request.user, reel=reel)
    if not created:
        save.delete()
        return JsonResponse({'saved': False})
    return JsonResponse({'saved': True})


@login_required
@require_POST
def add_reel_comment(request, reel_id):
    reel = get_object_or_404(Reel, id=reel_id)
    data = json.loads(request.body)
    content = data.get('content', '').strip()
    parent_id = data.get('parent_id')
    parent = None
    if parent_id:
        parent = get_object_or_404(ReelComment, id=parent_id, reel=reel)
        # 1-level cap: replying to a reply collapses onto its top-level parent
        if parent.parent_id:
            parent = parent.parent
    if not content:
        return JsonResponse({'success': False}, status=400)
    comment = ReelComment.objects.create(reel=reel, author=request.user, content=content, parent=parent)
    notify(parent.author if parent else reel.author, request.user, Notification.COMMENT, reel=reel)
    profile = get_or_create_profile(request.user)
    return JsonResponse({
        'success': True,
        'id': comment.id,
        'content': comment.content,
        'author': request.user.username,
        'avatar_color': profile.avatar_color,
        'parent_id': parent.id if parent else None,
        'count': reel.comments.count(),
    })


@login_required
def delete_reel_comment(request, comment_id):
    comment = get_object_or_404(ReelComment, id=comment_id, author=request.user)
    comment.delete()
    return JsonResponse({'success': True})


@login_required
@require_POST
def edit_reel_comment(request, comment_id):
    comment = get_object_or_404(ReelComment, id=comment_id, author=request.user)
    data = json.loads(request.body)
    content = data.get('content', '').strip()
    if not content:
        return JsonResponse({'success': False}, status=400)
    comment.content = content
    comment.edited = True
    comment.save(update_fields=['content', 'edited'])
    return JsonResponse({'success': True, 'content': comment.content})


@login_required
@require_POST
def toggle_reel_comment_like(request, comment_id):
    comment = get_object_or_404(ReelComment, id=comment_id)
    like, created = ReelCommentLike.objects.get_or_create(user=request.user, comment=comment)
    if not created:
        like.delete()
        liked = False
    else:
        liked = True
        notify(comment.author, request.user, Notification.LIKE, reel=comment.reel)
    return JsonResponse({'liked': liked, 'count': comment.likes.count()})


@login_required
@require_POST
def reel_delete(request, reel_id):
    reel = get_object_or_404(Reel, id=reel_id, author=request.user)
    reel.delete()
    return redirect('reels_feed')


@login_required
@require_POST
def reel_archive_toggle(request, reel_id):
    reel = get_object_or_404(Reel, id=reel_id, author=request.user)
    reel.is_archived = not reel.is_archived
    reel.save(update_fields=['is_archived'])
    return redirect('reels_feed')


@login_required
@require_POST
def share_reel_to_dm(request, reel_id, username):
    reel = get_object_or_404(Reel, id=reel_id)
    target = get_object_or_404(User, username=username)
    if target == request.user:
        return JsonResponse({'error': 'Cannot share to yourself'}, status=400)
    Message.objects.create(sender=request.user, recipient=target, content='', shared_reel=reel)
    notify(target, request.user, Notification.MESSAGE)
    return JsonResponse({'success': True})
