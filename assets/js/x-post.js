const xEmbedOrigin = 'https://platform.twitter.com';

window.addEventListener('message', event => {
    if (event.origin !== xEmbedOrigin) return;
    const resize = event.data?.['twttr.embed'];
    if (resize?.method !== 'twttr.private.resize') return;
    const height = resize.params?.[0]?.height;
    if (!Number.isFinite(height) || height < 1 || height > 10000) return;
    const frame = [...document.querySelectorAll('.x-post iframe')]
        .find(iframe => iframe.contentWindow === event.source);
    if (frame) frame.style.height = Math.ceil(height) + 'px';
});

function loadXPost(post) {
    const button = post.querySelector('.x-load');
    if (!button) return;
    const link = post.querySelector('a');
    const postId = new URL(link.href).pathname.split('/').pop();
    if (!/^\d+$/.test(postId)) return;
    const root = document.documentElement;
    const darkTheme = root.dataset.theme === 'dark' || root.classList.contains('system-dark');
    const url = new URL('/embed/Tweet.html', xEmbedOrigin);
    url.searchParams.set('id', postId);
    url.searchParams.set('theme', darkTheme ? 'dark' : 'light');
    url.searchParams.set('dnt', 'true');
    const frame = document.createElement('iframe');
    frame.title = 'Embedded tweet from X';
    frame.referrerPolicy = 'strict-origin';
    // X runs in its own origin, outside both the public site and the private editor.
    frame.src = url.href;
    post.append(frame);
    button.remove();
}

document.addEventListener('click', event => {
    const button = event.target.closest('.x-load');
    if (button) loadXPost(button.closest('.x-post'));
});

const xPostObserver = 'IntersectionObserver' in window ? new IntersectionObserver(entries => {
    for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        xPostObserver.unobserve(entry.target);
        loadXPost(entry.target);
    }
}, { rootMargin: '120px' }) : null;

function observeXPosts(container) {
    container.querySelectorAll('.x-post').forEach(post => xPostObserver?.observe(post));
}

observeXPosts(document);
