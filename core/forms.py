from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Profile, Post, Comment, Message
from .utils import extract_mentioned_users


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput())
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_clean = super().clean
        if isinstance(data, (list, tuple)):
            return [single_clean(d, initial) for d in data]
        return single_clean(data, initial)


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)
    first_name = forms.CharField(max_length=50, required=False)
    last_name = forms.CharField(max_length=50, required=False)

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'password1', 'password2')

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data.get('first_name', '')
        user.last_name = self.cleaned_data.get('last_name', '')
        if commit:
            user.save()
        return user


class LoginForm(forms.Form):
    username_or_email = forms.CharField(label='Username or Email', max_length=254)
    password = forms.CharField(label='Password', widget=forms.PasswordInput)


class PostForm(forms.ModelForm):
    MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5MB per image
    ALLOWED_VIDEO_TYPES = ('video/mp4', 'video/webm', 'video/quicktime')

    images = MultipleFileField(required=False)
    tagged_usernames = forms.CharField(required=False, help_text='@mention people to tag them')

    class Meta:
        model = Post
        fields = ('content', 'location', 'video')
        widgets = {
            'content': forms.Textarea(attrs={
                'placeholder': "What's on your mind?",
                'rows': 3,
                'maxlength': Post.CONTENT_LIMIT_FREE,
            }),
            'location': forms.TextInput(attrs={'placeholder': 'Add location'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        limit = user.profile.post_limit() if user and hasattr(user, 'profile') else Post.CONTENT_LIMIT_FREE
        self.char_limit = limit
        self.fields['content'].widget.attrs['maxlength'] = limit

    def clean_content(self):
        content = self.cleaned_data.get('content', '')
        if len(content) > self.char_limit:
            raise forms.ValidationError(f'Posts are limited to {self.char_limit} characters.')
        return content

    def clean_images(self):
        images = self.cleaned_data.get('images') or []
        if len(images) > Post.MAX_IMAGES:
            raise forms.ValidationError(f'You can attach up to {Post.MAX_IMAGES} images.')
        for image in images:
            if image.size > self.MAX_IMAGE_BYTES:
                raise forms.ValidationError(f'"{image.name}" is larger than 5MB.')
        return images

    def clean_video(self):
        video = self.cleaned_data.get('video')
        if video:
            if video.size > Post.MAX_VIDEO_BYTES:
                raise forms.ValidationError('Video must be smaller than 25MB.')
            if video.content_type not in self.ALLOWED_VIDEO_TYPES:
                raise forms.ValidationError('Unsupported video format. Use MP4, WebM, or MOV.')
        return video

    def clean_tagged_usernames(self):
        return extract_mentioned_users(self.cleaned_data.get('tagged_usernames', ''))

    def clean(self):
        cleaned_data = super().clean()
        has_existing_media = bool(self.instance.pk and (self.instance.images.exists() or self.instance.video))
        if not cleaned_data.get('content') and not cleaned_data.get('images') and not cleaned_data.get('video') and not has_existing_media:
            raise forms.ValidationError('Write something or attach at least one image or video.')
        if cleaned_data.get('video') and cleaned_data.get('images'):
            raise forms.ValidationError('A post can have images or a video, not both.')
        return cleaned_data


class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ('content',)
        widgets = {
            'content': forms.TextInput(attrs={
                'placeholder': 'Add a comment...',
                'maxlength': 300,
            })
        }


class ProfileEditForm(forms.ModelForm):
    MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5MB, matches PostForm/story_create convention

    first_name = forms.CharField(max_length=50, required=False)
    last_name = forms.CharField(max_length=50, required=False)

    class Meta:
        model = Profile
        fields = ('bio', 'avatar', 'cover_photo', 'avatar_color', 'avatar_color_secondary', 'website', 'is_private')
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 3, 'maxlength': Profile.BIO_LIMIT_FREE, 'placeholder': 'Tell people about yourself...'}),
            'avatar_color': forms.TextInput(attrs={'type': 'color'}),
            'avatar_color_secondary': forms.TextInput(attrs={'type': 'color'}),
            'website': forms.URLInput(attrs={'placeholder': 'https://yourwebsite.com'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        is_premium = bool(user and hasattr(user, 'profile') and user.profile.is_premium)
        self.bio_limit = Profile.BIO_LIMIT_PREMIUM if is_premium else Profile.BIO_LIMIT_FREE
        self.fields['bio'].widget.attrs['maxlength'] = self.bio_limit
        if not is_premium:
            # Gradient avatars are a premium perk — drop the field entirely
            # for free users so it can't be set via a crafted POST.
            del self.fields['avatar_color_secondary']

    def clean_bio(self):
        bio = self.cleaned_data.get('bio', '')
        if len(bio) > self.bio_limit:
            raise forms.ValidationError(f'Bio is limited to {self.bio_limit} characters.')
        return bio

    def _clean_image(self, field_name):
        image = self.cleaned_data.get(field_name)
        if image and hasattr(image, 'size') and image.size > self.MAX_IMAGE_BYTES:
            raise forms.ValidationError('Image must be smaller than 5MB.')
        return image

    def clean_avatar(self):
        return self._clean_image('avatar')

    def clean_cover_photo(self):
        return self._clean_image('cover_photo')


class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ('content',)
        widgets = {
            'content': forms.TextInput(attrs={
                'placeholder': 'Write a message…',
                'maxlength': Message.MAX_LENGTH,
                'autocomplete': 'off',
            })
        }
