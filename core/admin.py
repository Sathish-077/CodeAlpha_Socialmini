from django.contrib import admin
from .models import (
    Profile, Post, PostImage, Comment, CommentLike, Like, Follow, FollowRequest,
    Message, Notification, Story, StoryView, StoryReaction, Hashtag,
    SavedPost, Collection, CollectionItem, Reel, ReelLike, ReelComment, ReelCommentLike, ReelSave,
)


class PostImageInline(admin.TabularInline):
    model = PostImage
    extra = 0


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'bio', 'is_premium', 'is_private', 'premium_since', 'created_at')
    list_filter = ('is_premium', 'is_private')
    search_fields = ('user__username',)
    actions = ('grant_premium', 'revoke_premium')

    @admin.action(description='Grant Premium to selected profiles')
    def grant_premium(self, request, queryset):
        for profile in queryset:
            profile.activate_premium()

    @admin.action(description='Revoke Premium from selected profiles')
    def revoke_premium(self, request, queryset):
        for profile in queryset:
            profile.cancel_premium()


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ('author', 'content', 'is_sponsored', 'is_archived', 'created_at')
    search_fields = ('author__username', 'content')
    list_filter = ('created_at', 'is_sponsored', 'is_archived')
    inlines = (PostImageInline,)
    actions = ('mark_sponsored', 'unmark_sponsored')

    @admin.action(description='Mark selected posts as sponsored')
    def mark_sponsored(self, request, queryset):
        queryset.update(is_sponsored=True)

    @admin.action(description='Unmark selected posts as sponsored')
    def unmark_sponsored(self, request, queryset):
        queryset.update(is_sponsored=False)


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ('author', 'post', 'content', 'parent', 'created_at')
    search_fields = ('author__username', 'content')


@admin.register(CommentLike)
class CommentLikeAdmin(admin.ModelAdmin):
    list_display = ('user', 'comment', 'created_at')


@admin.register(Like)
class LikeAdmin(admin.ModelAdmin):
    list_display = ('user', 'post', 'created_at')


@admin.register(Follow)
class FollowAdmin(admin.ModelAdmin):
    list_display = ('follower', 'following', 'created_at')


@admin.register(FollowRequest)
class FollowRequestAdmin(admin.ModelAdmin):
    list_display = ('from_user', 'to_user', 'created_at')


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ('sender', 'recipient', 'content', 'created_at', 'read_at')
    search_fields = ('sender__username', 'recipient__username', 'content')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('recipient', 'actor', 'verb', 'post', 'is_read', 'created_at')
    list_filter = ('verb', 'is_read')


@admin.register(Story)
class StoryAdmin(admin.ModelAdmin):
    list_display = ('author', 'caption', 'created_at', 'expires_at')
    search_fields = ('author__username',)


@admin.register(StoryView)
class StoryViewAdmin(admin.ModelAdmin):
    list_display = ('story', 'viewer', 'viewed_at')


@admin.register(StoryReaction)
class StoryReactionAdmin(admin.ModelAdmin):
    list_display = ('story', 'user', 'emoji', 'created_at')


@admin.register(Hashtag)
class HashtagAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


@admin.register(SavedPost)
class SavedPostAdmin(admin.ModelAdmin):
    list_display = ('user', 'post', 'created_at')


@admin.register(Collection)
class CollectionAdmin(admin.ModelAdmin):
    list_display = ('owner', 'name', 'created_at')


@admin.register(CollectionItem)
class CollectionItemAdmin(admin.ModelAdmin):
    list_display = ('collection', 'saved_post', 'added_at')


@admin.register(Reel)
class ReelAdmin(admin.ModelAdmin):
    list_display = ('author', 'caption', 'is_archived', 'created_at')
    search_fields = ('author__username', 'caption')


@admin.register(ReelLike)
class ReelLikeAdmin(admin.ModelAdmin):
    list_display = ('user', 'reel', 'created_at')


@admin.register(ReelComment)
class ReelCommentAdmin(admin.ModelAdmin):
    list_display = ('author', 'reel', 'content', 'parent', 'created_at')


@admin.register(ReelCommentLike)
class ReelCommentLikeAdmin(admin.ModelAdmin):
    list_display = ('user', 'comment', 'created_at')


@admin.register(ReelSave)
class ReelSaveAdmin(admin.ModelAdmin):
    list_display = ('user', 'reel', 'created_at')
