function loadXPost(post) {
    const button = post.querySelector('.x-load');
    if (!button) return;
    const link = post.querySelector('a').cloneNode(true);
    const frame = document.createElement('iframe');
    const quote = document.createElement('blockquote');
    quote.className = 'twitter-tweet';
    quote.dataset.dnt = 'true';
    const root = document.documentElement;
    quote.dataset.theme = root.dataset.theme === 'dark' || root.classList.contains('system-dark')
        ? 'dark' : 'light';
    quote.append(link);
    frame.title = 'Embedded tweet from X';
    frame.setAttribute('sandbox', 'allow-scripts allow-popups allow-popups-to-escape-sandbox');
    frame.srcdoc = '<meta name="viewport" content="width=device-width, initial-scale=1">' +
        '<style>body{margin:0}a{color:#4886a8}</style>' +
        quote.outerHTML + '<script async src="https://platform.twitter.com/widgets.js"></script>';
    post.append(frame);
    button.remove();
}

document.addEventListener('click', event => {
    const button = event.target.closest('.x-load');
    if (button) loadXPost(button.closest('.x-post'));
});

if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver(entries => {
        for (const entry of entries) {
            if (!entry.isIntersecting) continue;
            observer.unobserve(entry.target);
            loadXPost(entry.target);
        }
    }, { rootMargin: '120px' });
    document.querySelectorAll('.x-post').forEach(post => observer.observe(post));
}
