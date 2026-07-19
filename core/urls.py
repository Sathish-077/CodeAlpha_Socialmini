from django.urls import path
from . import views

urlpatterns = [
    # Auth
    path('', views.feed_view, name='feed'),
    path('register/', views.register_view, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    # Posts
    path('post/create/', views.create_post, name='create_post'),
    path('post/<int:post_id>/', views.post_detail, name='post_detail'),
    path('post/<int:post_id>/edit/', views.edit_post, name='edit_post'),
    path('post/<int:post_id>/delete/', views.delete_post, name='delete_post'),
    path('post/<int:post_id>/archive/', views.archive_post, name='archive_post'),
    path('post/<int:post_id>/like/', views.toggle_like, name='toggle_like'),
    path('post/<int:post_id>/save/', views.toggle_save, name='toggle_save'),
    path('post/<int:post_id>/save/<int:collection_id>/', views.add_to_collection, name='add_to_collection'),
    path('post/<int:post_id>/comment/', views.add_comment, name='add_comment'),
    path('post/<int:post_id>/share/story/', views.share_to_story, name='share_to_story'),
    path('post/<int:post_id>/share/dm/<str:username>/', views.share_post_to_dm, name='share_post_to_dm'),
    path('posts/archived/', views.archived_posts_view, name='archived_posts'),
    path('saved/', views.saved_posts_view, name='saved_posts'),
    path('saved/collections/create/', views.collection_create, name='collection_create'),

    # Comments
    path('comment/<int:comment_id>/delete/', views.delete_comment, name='delete_comment'),
    path('comment/<int:comment_id>/edit/', views.edit_comment, name='edit_comment'),
    path('comment/<int:comment_id>/like/', views.toggle_comment_like, name='toggle_comment_like'),

    # Follow
    path('follow/<str:username>/', views.toggle_follow, name='toggle_follow'),
    path('follow-requests/<int:request_id>/<str:action>/', views.respond_follow_request, name='respond_follow_request'),

    # Profiles
    path('profile/<str:username>/', views.profile_view, name='profile'),
    path('profile/edit/me/', views.edit_profile, name='edit_profile'),

    # Premium
    path('premium/', views.premium_page, name='premium'),
    path('premium/upgrade/', views.premium_upgrade, name='premium_upgrade'),
    path('premium/cancel/', views.premium_cancel, name='premium_cancel'),

    # Messages
    path('messages/', views.inbox_view, name='inbox'),
    path('messages/<str:username>/', views.conversation_view, name='conversation'),
    path('messages/<str:username>/send/', views.send_message, name='send_message'),
    path('messages/<str:username>/poll/', views.poll_messages, name='poll_messages'),

    # Notifications
    path('notifications/', views.notifications_view, name='notifications'),

    # Stories
    path('stories/create/', views.story_create, name='story_create'),
    path('stories/<str:username>/', views.story_view, name='story_view'),
    path('stories/delete/<int:story_id>/', views.story_delete, name='story_delete'),
    path('stories/<int:story_id>/react/', views.story_react, name='story_react'),
    path('stories/<int:story_id>/reply/', views.story_reply, name='story_reply'),

    # Search & Explore
    path('search/', views.search_view, name='search'),
    path('explore/', views.explore_view, name='explore'),
    path('tags/<str:tag_name>/', views.hashtag_view, name='hashtag'),

    # Reels
    path('reels/', views.reels_feed_view, name='reels_feed'),
    path('reels/create/', views.reel_create, name='reel_create'),
    path('reels/<int:reel_id>/', views.reel_detail, name='reel_detail'),
    path('reels/<int:reel_id>/delete/', views.reel_delete, name='reel_delete'),
    path('reels/<int:reel_id>/archive/', views.reel_archive_toggle, name='reel_archive_toggle'),
    path('reels/<int:reel_id>/like/', views.toggle_reel_like, name='toggle_reel_like'),
    path('reels/<int:reel_id>/save/', views.toggle_reel_save, name='toggle_reel_save'),
    path('reels/<int:reel_id>/comment/', views.add_reel_comment, name='add_reel_comment'),
    path('reels/<int:reel_id>/share/dm/<str:username>/', views.share_reel_to_dm, name='share_reel_to_dm'),
    path('reel-comment/<int:comment_id>/delete/', views.delete_reel_comment, name='delete_reel_comment'),
    path('reel-comment/<int:comment_id>/edit/', views.edit_reel_comment, name='edit_reel_comment'),
    path('reel-comment/<int:comment_id>/like/', views.toggle_reel_comment_like, name='toggle_reel_comment_like'),
]
