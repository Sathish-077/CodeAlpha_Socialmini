from datetime import timedelta

from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


class Profile(models.Model):
    # Free vs. premium tier limits — enforced in forms, not the DB column
    # (the column max_length is set to the premium ceiling so premium users
    # can actually save longer content).
    BIO_LIMIT_FREE = 300
    BIO_LIMIT_PREMIUM = 1000

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    bio = models.TextField(blank=True, max_length=BIO_LIMIT_PREMIUM)
    avatar_color = models.CharField(max_length=7, default='#3b82f6')  # hex color for avatar
    avatar_color_secondary = models.CharField(
        max_length=7, blank=True,
        help_text='Premium only — set to render a gradient avatar.',
    )
    avatar = models.ImageField(upload_to='avatars/%Y/%m/', blank=True, null=True)
    cover_photo = models.ImageField(upload_to='covers/%Y/%m/', blank=True, null=True)
    website = models.URLField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    is_premium = models.BooleanField(default=False)
    premium_since = models.DateTimeField(null=True, blank=True)

    is_private = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.user.username}'s profile"

    def get_followers_count(self):
        return Follow.objects.filter(following=self.user).count()

    def get_following_count(self):
        return Follow.objects.filter(follower=self.user).count()

    def get_posts_count(self):
        return Post.objects.filter(author=self.user, is_archived=False).count()

    def bio_limit(self):
        return self.BIO_LIMIT_PREMIUM if self.is_premium else self.BIO_LIMIT_FREE

    def post_limit(self):
        return Post.CONTENT_LIMIT_PREMIUM if self.is_premium else Post.CONTENT_LIMIT_FREE

    def activate_premium(self):
        self.is_premium = True
        self.premium_since = timezone.now()
        self.save(update_fields=['is_premium', 'premium_since'])

    def cancel_premium(self):
        self.is_premium = False
        self.save(update_fields=['is_premium'])


class Post(models.Model):
    CONTENT_LIMIT_FREE = 500
    CONTENT_LIMIT_PREMIUM = 2000
    MAX_IMAGES = 5
    MAX_VIDEO_BYTES = 25 * 1024 * 1024  # 25MB — no transcoding, so raw upload must stay small

    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='posts')
    content = models.TextField(max_length=CONTENT_LIMIT_PREMIUM, blank=True)
    location = models.CharField(max_length=140, blank=True)
    video = models.FileField(upload_to='posts/videos/%Y/%m/', blank=True, null=True)
    tagged_users = models.ManyToManyField(User, related_name='tagged_in_posts', blank=True)
    hashtags = models.ManyToManyField('Hashtag', related_name='posts', blank=True)
    is_archived = models.BooleanField(default=False)
    is_sponsored = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.author.username}: {self.content[:50]}"

    def get_likes_count(self):
        return Like.objects.filter(post=self).count()

    def get_comments_count(self):
        return Comment.objects.filter(post=self).count()


class PostImage(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='posts/%Y/%m/')
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f"image {self.order} for post {self.post_id}"


class Comment(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='comments')
    content = models.TextField(max_length=300)
    parent = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='replies')
    edited = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['created_at']

    def get_likes_count(self):
        return self.likes.count()

    def __str__(self):
        return f"{self.author.username} on post {self.post.id}: {self.content[:30]}"


class CommentLike(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='comment_likes')
    comment = models.ForeignKey(Comment, on_delete=models.CASCADE, related_name='likes')
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('user', 'comment')

    def __str__(self):
        return f"{self.user.username} likes comment {self.comment_id}"


class Like(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='likes')
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='likes')
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('user', 'post')

    def __str__(self):
        return f"{self.user.username} likes post {self.post.id}"


class Follow(models.Model):
    follower = models.ForeignKey(User, on_delete=models.CASCADE, related_name='following')
    following = models.ForeignKey(User, on_delete=models.CASCADE, related_name='followers')
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('follower', 'following')

    def __str__(self):
        return f"{self.follower.username} follows {self.following.username}"


class FollowRequest(models.Model):
    from_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_follow_requests')
    to_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_follow_requests')
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('from_user', 'to_user')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.from_user.username} requested to follow {self.to_user.username}"


class Message(models.Model):
    MAX_LENGTH = 1000

    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_messages')
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_messages')
    content = models.TextField(max_length=MAX_LENGTH, blank=True)
    shared_post = models.ForeignKey(Post, on_delete=models.SET_NULL, null=True, blank=True, related_name='shared_in_messages')
    shared_reel = models.ForeignKey('Reel', on_delete=models.SET_NULL, null=True, blank=True, related_name='shared_in_messages')
    reply_to_story = models.ForeignKey('Story', on_delete=models.SET_NULL, null=True, blank=True, related_name='replies')
    created_at = models.DateTimeField(default=timezone.now)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"{self.sender.username} -> {self.recipient.username}: {self.content[:30]}"


class Notification(models.Model):
    LIKE = 'like'
    COMMENT = 'comment'
    FOLLOW = 'follow'
    MESSAGE = 'message'
    STORY_REACTION = 'story_reaction'
    FOLLOW_REQUEST = 'follow_request'
    TAGGED = 'tagged'
    MENTION = 'mention'
    STORY_REPLY = 'story_reply'
    VERB_CHOICES = [
        (LIKE, 'Like'),
        (COMMENT, 'Comment'),
        (FOLLOW, 'Follow'),
        (MESSAGE, 'Message'),
        (STORY_REACTION, 'Story reaction'),
        (FOLLOW_REQUEST, 'Follow request'),
        (TAGGED, 'Tagged'),
        (MENTION, 'Mention'),
        (STORY_REPLY, 'Story reply'),
    ]

    PROFILE_LINK_VERBS = (FOLLOW, STORY_REACTION, FOLLOW_REQUEST)
    POST_LINK_VERBS = (LIKE, COMMENT, TAGGED, MENTION)

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    actor = models.ForeignKey(User, on_delete=models.CASCADE, related_name='+')
    verb = models.CharField(max_length=14, choices=VERB_CHOICES)
    post = models.ForeignKey(Post, on_delete=models.CASCADE, null=True, blank=True, related_name='+')
    reel = models.ForeignKey('Reel', on_delete=models.CASCADE, null=True, blank=True, related_name='+')
    created_at = models.DateTimeField(default=timezone.now)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']

    def get_absolute_target_url(self):
        from django.urls import reverse
        if self.verb in self.PROFILE_LINK_VERBS:
            return reverse('profile', kwargs={'username': self.actor.username})
        if self.verb in (self.MESSAGE, self.STORY_REPLY):
            return reverse('conversation', kwargs={'username': self.actor.username})
        if self.post_id:
            return reverse('post_detail', kwargs={'post_id': self.post_id})
        if self.reel_id:
            return reverse('reel_detail', kwargs={'reel_id': self.reel_id})
        return reverse('profile', kwargs={'username': self.actor.username})

    def __str__(self):
        return f"{self.actor.username} {self.verb} -> {self.recipient.username}"


class Story(models.Model):
    EXPIRY_HOURS = 24
    CAPTION_MAX_LENGTH = 200

    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='stories')
    image = models.ImageField(upload_to='stories/%Y/%m/', blank=True)
    caption = models.CharField(max_length=CAPTION_MAX_LENGTH, blank=True)
    shared_post = models.ForeignKey(Post, on_delete=models.SET_NULL, null=True, blank=True, related_name='shared_in_stories')
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"{self.author.username}'s story from {self.created_at:%Y-%m-%d %H:%M}"

    @property
    def expires_at(self):
        return self.created_at + timedelta(hours=self.EXPIRY_HOURS)

    def is_expired(self):
        return timezone.now() >= self.expires_at

    @classmethod
    def active(cls):
        return cls.objects.filter(created_at__gte=timezone.now() - timedelta(hours=cls.EXPIRY_HOURS))


class StoryView(models.Model):
    story = models.ForeignKey(Story, on_delete=models.CASCADE, related_name='views')
    viewer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='+')
    viewed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('story', 'viewer')
        ordering = ['-viewed_at']

    def __str__(self):
        return f"{self.viewer.username} viewed story {self.story_id}"


class StoryReaction(models.Model):
    DEFAULT_EMOJIS = ['❤️', '😂', '😮', '😢', '🔥', '👏']

    story = models.ForeignKey(Story, on_delete=models.CASCADE, related_name='reactions')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='+')
    emoji = models.CharField(max_length=8)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('story', 'user')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} reacted {self.emoji} to story {self.story_id}"


class Hashtag(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return f"#{self.name}"


class SavedPost(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='saved_posts')
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='saves')
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('user', 'post')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} saved post {self.post_id}"


class Collection(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='collections')
    name = models.CharField(max_length=60)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('owner', 'name')
        ordering = ['name']

    def __str__(self):
        return f"{self.owner.username}'s collection: {self.name}"


class CollectionItem(models.Model):
    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name='items')
    saved_post = models.ForeignKey(SavedPost, on_delete=models.CASCADE, related_name='collection_items')
    added_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('collection', 'saved_post')
        ordering = ['-added_at']

    def __str__(self):
        return f"{self.saved_post} in {self.collection.name}"


class Reel(models.Model):
    MAX_VIDEO_BYTES = 25 * 1024 * 1024  # 25MB — no transcoding, so raw upload must stay small

    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reels')
    video = models.FileField(upload_to='reels/%Y/%m/')
    thumbnail = models.ImageField(upload_to='reels/thumbs/%Y/%m/', blank=True, null=True)
    caption = models.CharField(max_length=500, blank=True)
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.author.username}'s reel from {self.created_at:%Y-%m-%d %H:%M}"


class ReelLike(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reel_likes')
    reel = models.ForeignKey(Reel, on_delete=models.CASCADE, related_name='likes')
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('user', 'reel')

    def __str__(self):
        return f"{self.user.username} likes reel {self.reel_id}"


class ReelComment(models.Model):
    reel = models.ForeignKey(Reel, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reel_comments')
    content = models.TextField(max_length=300)
    parent = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='replies')
    edited = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['created_at']

    def get_likes_count(self):
        return self.likes.count()

    def __str__(self):
        return f"{self.author.username} on reel {self.reel_id}: {self.content[:30]}"


class ReelCommentLike(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reel_comment_likes')
    comment = models.ForeignKey(ReelComment, on_delete=models.CASCADE, related_name='likes')
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('user', 'comment')

    def __str__(self):
        return f"{self.user.username} likes reel comment {self.comment_id}"


class ReelSave(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reel_saves')
    reel = models.ForeignKey(Reel, on_delete=models.CASCADE, related_name='saves')
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('user', 'reel')

    def __str__(self):
        return f"{self.user.username} saved reel {self.reel_id}"
