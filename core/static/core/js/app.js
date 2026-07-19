// ── Theme Toggle ─────────────────────────────────────────────────────────────
document.addEventListener('click', (e) => {
  const btn = e.target.closest('.theme-toggle-btn');
  if (!btn) return;
  const html = document.documentElement;
  const next = html.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
  html.setAttribute('data-theme', next);
  localStorage.setItem('theme', next);
});

// ── Like Toggle ──────────────────────────────────────────────────────────────
document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.like-btn');
  if (!btn) return;

  const postId = btn.dataset.postId;
  const csrf = btn.dataset.csrf;

  btn.disabled = true;
  try {
    const res = await fetch(`/post/${postId}/like/`, {
      method: 'POST',
      headers: { 'X-CSRFToken': csrf, 'Content-Type': 'application/json' },
    });
    const data = await res.json();
    const icon = btn.querySelector('.like-icon');
    const count = btn.querySelector('.like-count');
    icon.textContent = data.liked ? '♥' : '♡';
    count.textContent = data.count;
    btn.classList.toggle('liked', data.liked);
  } catch (err) {
    console.error('Like failed:', err);
  } finally {
    btn.disabled = false;
  }
});

// ── Save Toggle ──────────────────────────────────────────────────────────────
document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.save-btn');
  if (!btn) return;
  const postId = btn.dataset.postId;
  const csrf = btn.dataset.csrf;
  btn.disabled = true;
  try {
    const res = await fetch(`/post/${postId}/save/`, {
      method: 'POST',
      headers: { 'X-CSRFToken': csrf, 'Content-Type': 'application/json' },
    });
    const data = await res.json();
    btn.classList.toggle('saved', data.saved);
    const icon = btn.querySelector('.save-icon');
    if (icon) icon.textContent = data.saved ? '🔖' : '📑';
  } catch (err) {
    console.error('Save failed:', err);
  } finally {
    btn.disabled = false;
  }
});

// ── Follow Toggle (also handles private-account follow requests) ────────────
document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.follow-btn');
  if (!btn) return;

  const username = btn.dataset.username;

  const csrf = document.querySelector('[name=csrfmiddlewaretoken]')?.value
    || getCookie('csrftoken');

  btn.disabled = true;
  try {
    const res = await fetch(`/follow/${username}/`, {
      method: 'POST',
      headers: { 'X-CSRFToken': csrf, 'Content-Type': 'application/json' },
    });
    const data = await res.json();
    btn.dataset.following = data.following;
    btn.dataset.requested = data.requested;
    btn.className = btn.className.replace(/btn-primary|btn-outline|btn-following/g, '').trim();
    if (data.following) {
      btn.textContent = 'Following';
      btn.classList.add('btn-following');
    } else if (data.requested) {
      btn.textContent = 'Requested';
      btn.classList.add('btn-following');
    } else {
      btn.textContent = 'Follow';
      btn.classList.add('btn-primary');
    }

    const fc = document.querySelector('#followers-count strong');
    if (fc && data.followers_count !== undefined) {
      fc.textContent = data.followers_count;
    }
  } catch (err) {
    console.error('Follow failed:', err);
  } finally {
    btn.disabled = false;
  }
});

// ── Comment Submit (supports optional parent_id for replies) ────────────────
document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.comment-submit');
  if (!btn) return;

  const postId = btn.dataset.postId;
  const input = document.querySelector(`.comment-input[data-post-id="${postId}"]`);
  const csrf = input.dataset.csrf;
  const content = input.value.trim();
  const parentId = input.dataset.parentId || null;

  if (!content) return;

  btn.disabled = true;
  try {
    const res = await fetch(`/post/${postId}/comment/`, {
      method: 'POST',
      headers: { 'X-CSRFToken': csrf, 'Content-Type': 'application/json' },
      body: JSON.stringify({ content, parent_id: parentId }),
    });
    const data = await res.json();
    if (data.success) {
      input.value = '';
      input.dataset.parentId = '';
      input.placeholder = 'Add a comment…';
      appendComment(postId, data);
      const countEl = document.querySelector(`.comment-count-${postId}`);
      if (countEl) countEl.textContent = data.count;
    }
  } catch (err) {
    console.error('Comment failed:', err);
  } finally {
    btn.disabled = false;
  }
});

// Submit comment on Enter
document.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && e.target.matches('.comment-input')) {
    const postId = e.target.dataset.postId;
    document.querySelector(`.comment-submit[data-post-id="${postId}"]`)?.click();
  }
  if (e.key === 'Enter' && e.target.matches('.reel-comment-input')) {
    const reelId = e.target.dataset.reelId;
    document.querySelector(`.reel-comment-submit[data-reel-id="${reelId}"]`)?.click();
  }
});

function appendComment(postId, data) {
  const list = document.getElementById(`comment-list-${postId}`);
  if (!list) return;
  const div = document.createElement('div');
  div.className = 'comment-item' + (data.parent_id ? ' comment-reply' : '');
  div.id = `comment-${data.id}`;
  const badge = data.is_premium ? ' <span class="premium-badge" title="Premium">👑</span>' : '';
  div.innerHTML = `
    <div class="avatar-xs${data.is_premium ? ' avatar-premium' : ''}" style="background:${data.avatar_color}">${data.author[0].toUpperCase()}</div>
    <div class="comment-body">
      <a href="/profile/${data.author}/"><strong>${data.author}${badge}</strong></a>
      <span class="comment-content">${escHtml(data.content)}</span>
    </div>
    <button class="btn-ghost delete-comment-btn"
            data-comment-id="${data.id}"
            data-csrf="${document.querySelector('.comment-input[data-post-id="'+postId+'"]').dataset.csrf}">✕</button>
  `;
  list.appendChild(div);
}

// ── Comment Reply (sets parent id on the shared comment input) ──────────────
document.addEventListener('click', (e) => {
  const btn = e.target.closest('.comment-reply-btn');
  if (!btn) return;
  const input = document.querySelector(`.comment-input[data-post-id="${btn.dataset.postId}"]`);
  if (!input) return;
  input.dataset.parentId = btn.dataset.commentId;
  input.placeholder = `Replying to @${btn.dataset.username}…`;
  input.focus();
});

// ── Comment Like ──────────────────────────────────────────────────────────────
document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.comment-like-btn');
  if (!btn) return;
  const commentId = btn.dataset.commentId;
  const csrf = btn.dataset.csrf;
  btn.disabled = true;
  try {
    const res = await fetch(`/comment/${commentId}/like/`, {
      method: 'POST',
      headers: { 'X-CSRFToken': csrf, 'Content-Type': 'application/json' },
    });
    const data = await res.json();
    btn.classList.toggle('liked', data.liked);
    const countEl = btn.querySelector('.comment-like-count');
    if (countEl) countEl.textContent = data.count;
    btn.firstChild.textContent = data.liked ? '♥ ' : '♡ ';
  } catch (err) {
    console.error('Comment like failed:', err);
  } finally {
    btn.disabled = false;
  }
});

// ── Comment Edit (inline) ─────────────────────────────────────────────────────
document.addEventListener('click', (e) => {
  const btn = e.target.closest('.comment-edit-btn');
  if (!btn) return;
  const item = document.getElementById(`comment-${btn.dataset.commentId}`);
  const contentSpan = item.querySelector('.comment-content');
  if (!contentSpan || item.querySelector('.comment-edit-input')) return;

  const input = document.createElement('input');
  input.type = 'text';
  input.className = 'comment-edit-input';
  input.value = contentSpan.textContent;
  input.maxLength = 300;
  contentSpan.replaceWith(input);
  input.focus();

  async function save() {
    const content = input.value.trim();
    if (!content) return;
    try {
      const res = await fetch(`/comment/${btn.dataset.commentId}/edit/`, {
        method: 'POST',
        headers: { 'X-CSRFToken': btn.dataset.csrf, 'Content-Type': 'application/json' },
        body: JSON.stringify({ content }),
      });
      const data = await res.json();
      if (data.success) {
        const span = document.createElement('span');
        span.className = 'comment-content';
        span.textContent = data.content;
        input.replaceWith(span);
      }
    } catch (err) {
      console.error('Comment edit failed:', err);
    }
  }

  input.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') save(); });
  input.addEventListener('blur', save);
});

// ── Delete Comment ────────────────────────────────────────────────────────────
document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.delete-comment-btn');
  if (!btn) return;

  const commentId = btn.dataset.commentId;
  const csrf = btn.dataset.csrf;

  if (!confirm('Delete this comment?')) return;

  try {
    const res = await fetch(`/comment/${commentId}/delete/`, {
      method: 'POST',
      headers: { 'X-CSRFToken': csrf },
    });
    const data = await res.json();
    if (data.success) {
      document.getElementById(`comment-${commentId}`)?.remove();
    }
  } catch (err) {
    console.error('Delete comment failed:', err);
  }
});

// ── Delete Post confirmation ──────────────────────────────────────────────────
document.addEventListener('submit', (e) => {
  if (e.target.matches('.delete-form')) {
    if (!confirm('Delete this?')) e.preventDefault();
  }
});

// ── Share popover (posts & reels) ─────────────────────────────────────────────
document.addEventListener('click', (e) => {
  const btn = e.target.closest('.share-btn, .reel-share-btn');
  document.querySelectorAll('.share-popover').forEach(p => { if (!btn || !p.contains(e.target)) p.remove(); });
  if (!btn || btn.dataset.popoverOpen) { if (btn) delete btn.dataset.popoverOpen; return; }

  const isReel = btn.classList.contains('reel-share-btn');
  const id = isReel ? btn.dataset.reelId : btn.dataset.postId;
  const csrf = btn.dataset.csrf;
  const shareUrl = btn.dataset.shareUrl || window.location.href;

  const popover = document.createElement('div');
  popover.className = 'share-popover';
  popover.innerHTML = `
    <button data-action="copy">🔗 Copy link</button>
    ${isReel ? '' : '<button data-action="story">📷 Share to your story</button>'}
    <button data-action="dm">✉️ Send in a message</button>
    ${navigator.share ? '<button data-action="native">↗ More options</button>' : ''}
  `;
  document.body.appendChild(popover);
  const rect = btn.getBoundingClientRect();
  popover.style.top = `${window.scrollY + rect.bottom + 6}px`;
  popover.style.left = `${window.scrollX + rect.left}px`;
  btn.dataset.popoverOpen = 'true';

  popover.addEventListener('click', async (ev) => {
    const action = ev.target.dataset.action;
    if (!action) return;
    if (action === 'copy') {
      await navigator.clipboard.writeText(shareUrl);
      ev.target.textContent = '✓ Copied!';
      setTimeout(() => popover.remove(), 800);
    } else if (action === 'story') {
      const form = document.createElement('form');
      form.method = 'post';
      form.action = `/post/${id}/share/story/`;
      form.innerHTML = `<input type="hidden" name="csrfmiddlewaretoken" value="${csrf}">`;
      document.body.appendChild(form);
      form.submit();
    } else if (action === 'dm') {
      const username = prompt('Send to username:');
      if (username) {
        const endpoint = isReel ? `/reels/${id}/share/dm/${username}/` : `/post/${id}/share/dm/${username}/`;
        try {
          const res = await fetch(endpoint, { method: 'POST', headers: { 'X-CSRFToken': csrf } });
          const data = await res.json();
          alert(data.success ? 'Sent!' : (data.error || 'Could not send.'));
        } catch (err) { console.error('Share to DM failed:', err); }
      }
      popover.remove();
    } else if (action === 'native') {
      navigator.share({ url: shareUrl }).catch(() => {});
      popover.remove();
    }
  });
});

// ── Post carousel (arrows + dot indicator) ────────────────────────────────────
document.addEventListener('click', (e) => {
  const arrow = e.target.closest('.carousel-arrow');
  if (!arrow) return;
  const track = arrow.closest('.post-carousel').querySelector('.post-images');
  const step = track.querySelector('img')?.clientWidth || track.clientWidth;
  track.scrollBy({ left: arrow.classList.contains('next') ? step : -step, behavior: 'smooth' });
});

function initCarouselDots() {
  document.querySelectorAll('[data-carousel]:not([data-dots-observed])').forEach(carousel => {
    carousel.dataset.dotsObserved = 'true';
    const track = carousel.querySelector('.post-images');
    const dots = carousel.querySelectorAll('.carousel-dot');
    if (!track || !dots.length) return;
    const observer = new IntersectionObserver((entries) => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          const idx = Array.from(track.children).indexOf(entry.target);
          dots.forEach((d, i) => d.classList.toggle('active', i === idx));
        }
      });
    }, { root: track, threshold: 0.6 });
    Array.from(track.children).forEach(img => observer.observe(img));
  });
}
initCarouselDots();

// ── Infinite scroll (feed / explore / hashtag / reels) ────────────────────────
function initInfiniteScroll(containerId, onAppended) {
  const container = document.getElementById(containerId);
  if (!container) return;
  const observer = new IntersectionObserver(async (entries) => {
    const entry = entries[0];
    if (!entry.isIntersecting) return;
    const sentinel = entry.target;
    const nextUrl = sentinel.dataset.nextUrl;
    if (!nextUrl || sentinel.dataset.loading) return;
    sentinel.dataset.loading = 'true';
    observer.unobserve(sentinel);
    try {
      const res = await fetch(nextUrl);
      const html = await res.text();
      const wrapper = document.createElement('div');
      wrapper.innerHTML = html;
      sentinel.remove();
      const added = Array.from(wrapper.children);
      added.forEach(child => container.appendChild(child));
      const newSentinel = container.querySelector('.scroll-sentinel');
      if (newSentinel) observer.observe(newSentinel);
      if (onAppended) onAppended(added);
    } catch (err) {
      console.error('Infinite scroll load failed:', err);
    }
  }, { rootMargin: '400px' });
  const sentinel = container.querySelector('.scroll-sentinel');
  if (sentinel) observer.observe(sentinel);
}
initInfiniteScroll('post-list', () => { initCarouselDots(); observeReelVideos(); });
initInfiniteScroll('reel-list', () => observeReelVideos());

// ── Reels: like / save / comment / delete ─────────────────────────────────────
document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.reel-like-btn');
  if (!btn) return;
  const reelId = btn.dataset.reelId;
  try {
    const res = await fetch(`/reels/${reelId}/like/`, { method: 'POST', headers: { 'X-CSRFToken': btn.dataset.csrf } });
    const data = await res.json();
    btn.classList.toggle('liked', data.liked);
    const icon = btn.querySelector('.reel-like-icon');
    if (icon) icon.textContent = data.liked ? '♥' : '♡';
    const count = btn.querySelector('.reel-like-count');
    if (count) count.textContent = data.count;
  } catch (err) { console.error('Reel like failed:', err); }
});

document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.reel-save-btn');
  if (!btn) return;
  const reelId = btn.dataset.reelId;
  try {
    const res = await fetch(`/reels/${reelId}/save/`, { method: 'POST', headers: { 'X-CSRFToken': btn.dataset.csrf } });
    const data = await res.json();
    btn.classList.toggle('saved', data.saved);
    btn.textContent = data.saved ? '🔖' : '📑';
  } catch (err) { console.error('Reel save failed:', err); }
});

document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.reel-comment-submit');
  if (!btn) return;
  const reelId = btn.dataset.reelId;
  const input = document.querySelector('.reel-comment-input');
  const content = input.value.trim();
  const parentId = input.dataset.parentId || null;
  if (!content) return;
  try {
    const res = await fetch(`/reels/${reelId}/comment/`, {
      method: 'POST',
      headers: { 'X-CSRFToken': input.dataset.csrf, 'Content-Type': 'application/json' },
      body: JSON.stringify({ content, parent_id: parentId }),
    });
    const data = await res.json();
    if (data.success) {
      input.value = '';
      input.dataset.parentId = '';
      input.placeholder = 'Write a comment…';
      const list = document.getElementById(`reel-comment-list-${reelId}`);
      const div = document.createElement('div');
      div.className = 'comment-item' + (data.parent_id ? ' comment-reply' : '');
      div.id = `reel-comment-${data.id}`;
      div.innerHTML = `
        <div class="avatar-xs" style="background:${data.avatar_color}">${data.author[0].toUpperCase()}</div>
        <div class="comment-body">
          <a href="/profile/${data.author}/"><strong>${data.author}</strong></a>
          <span class="comment-content">${escHtml(data.content)}</span>
        </div>
        <button class="btn-ghost delete-reel-comment-btn" data-comment-id="${data.id}" data-csrf="${input.dataset.csrf}">✕</button>
      `;
      list.appendChild(div);
    }
  } catch (err) { console.error('Reel comment failed:', err); }
});

// ── Reel comment reply (sets parent id on the reel comment input) ───────────
document.addEventListener('click', (e) => {
  const btn = e.target.closest('.reel-comment-reply-btn');
  if (!btn) return;
  const input = document.querySelector('.reel-comment-input');
  if (!input) return;
  input.dataset.parentId = btn.dataset.commentId;
  input.placeholder = `Replying to @${btn.dataset.username}…`;
  input.focus();
});

// ── Reel comment like ─────────────────────────────────────────────────────────
document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.reel-comment-like-btn');
  if (!btn) return;
  btn.disabled = true;
  try {
    const res = await fetch(`/reel-comment/${btn.dataset.commentId}/like/`, {
      method: 'POST',
      headers: { 'X-CSRFToken': btn.dataset.csrf, 'Content-Type': 'application/json' },
    });
    const data = await res.json();
    btn.classList.toggle('liked', data.liked);
    const countEl = btn.querySelector('.comment-like-count');
    if (countEl) countEl.textContent = data.count;
    btn.firstChild.textContent = data.liked ? '♥ ' : '♡ ';
  } catch (err) {
    console.error('Reel comment like failed:', err);
  } finally {
    btn.disabled = false;
  }
});

// ── Reel comment edit (inline) ────────────────────────────────────────────────
document.addEventListener('click', (e) => {
  const btn = e.target.closest('.reel-comment-edit-btn');
  if (!btn) return;
  const item = document.getElementById(`reel-comment-${btn.dataset.commentId}`);
  const contentSpan = item.querySelector('.comment-content');
  if (!contentSpan || item.querySelector('.comment-edit-input')) return;

  const input = document.createElement('input');
  input.type = 'text';
  input.className = 'comment-edit-input';
  input.value = contentSpan.textContent;
  input.maxLength = 300;
  contentSpan.replaceWith(input);
  input.focus();

  async function save() {
    const content = input.value.trim();
    if (!content) return;
    try {
      const res = await fetch(`/reel-comment/${btn.dataset.commentId}/edit/`, {
        method: 'POST',
        headers: { 'X-CSRFToken': btn.dataset.csrf, 'Content-Type': 'application/json' },
        body: JSON.stringify({ content }),
      });
      const data = await res.json();
      if (data.success) {
        const span = document.createElement('span');
        span.className = 'comment-content';
        span.textContent = data.content;
        input.replaceWith(span);
      }
    } catch (err) {
      console.error('Reel comment edit failed:', err);
    }
  }

  input.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') save(); });
  input.addEventListener('blur', save);
});

document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.delete-reel-comment-btn');
  if (!btn) return;
  if (!confirm('Delete this comment?')) return;
  try {
    const res = await fetch(`/reel-comment/${btn.dataset.commentId}/delete/`, { method: 'POST', headers: { 'X-CSRFToken': btn.dataset.csrf } });
    const data = await res.json();
    if (data.success) document.getElementById(`reel-comment-${btn.dataset.commentId}`)?.remove();
  } catch (err) { console.error('Delete reel comment failed:', err); }
});

// Autoplay reels as they scroll into view, pause the rest (also covers reels appended via infinite scroll)
const reelVideoObserver = new IntersectionObserver((entries) => {
  entries.forEach(entry => {
    const video = entry.target;
    if (entry.isIntersecting) video.play().catch(() => {});
    else video.pause();
  });
}, { threshold: 0.6 });

function observeReelVideos() {
  document.querySelectorAll('.reel-video:not([data-observed])').forEach(v => {
    v.dataset.observed = 'true';
    reelVideoObserver.observe(v);
    v.addEventListener('click', () => v.muted = !v.muted);
  });
  // Feed cards use native <video controls> instead of the custom tap-to-mute overlay,
  // so only wire up autoplay-on-scroll here — a click listener would double-fire
  // alongside the browser's own play/pause button (shadow-DOM clicks bubble to the host).
  document.querySelectorAll('.feed-reel-video:not([data-observed])').forEach(v => {
    v.dataset.observed = 'true';
    reelVideoObserver.observe(v);
  });
}
observeReelVideos();

// ── Debounced nav search dropdown ─────────────────────────────────────────────
(() => {
  const input = document.getElementById('nav-search-input');
  const dropdown = document.getElementById('nav-search-dropdown');
  if (!input || !dropdown) return;
  let timer = null;

  input.addEventListener('input', () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (!q) { dropdown.classList.add('hidden'); return; }
    timer = setTimeout(async () => {
      try {
        const res = await fetch(`/search/?q=${encodeURIComponent(q)}&ajax=1`);
        const data = await res.json();
        let html = '';
        if (data.users?.length) {
          html += '<div class="nav-search-section">People</div>';
          data.users.forEach(u => html += `<a href="/profile/${u.username}/">${u.full_name || u.username} <span class="muted">@${u.username}</span></a>`);
        }
        if (data.posts?.length) {
          html += '<div class="nav-search-section">Posts</div>';
          data.posts.forEach(p => html += `<a href="/post/${p.id}/">@${p.author}: ${escHtml(p.content)}</a>`);
        }
        dropdown.innerHTML = html || '<div class="nav-search-section">No results</div>';
        dropdown.classList.remove('hidden');
      } catch (err) { console.error('Search failed:', err); }
    }, 300);
  });

  document.addEventListener('click', (e) => {
    if (!dropdown.contains(e.target) && e.target !== input) dropdown.classList.add('hidden');
  });
})();

// ── Helpers ──────────────────────────────────────────────────────────────────
function getCookie(name) {
  const v = document.cookie.match('(^|;)\\s*' + name + '\\s*=\\s*([^;]+)');
  return v ? v.pop() : '';
}

function escHtml(str) {
  return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

// Auto-dismiss toasts
document.querySelectorAll('.toast').forEach(t => {
  setTimeout(() => t.remove(), 3500);
});
