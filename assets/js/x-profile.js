(() => {
    const timeline = document.getElementById('public-x-timeline');
    if (!timeline || location.hostname !== 'seanyim.github.io') return;

    // Load the public widget only on the static site and after a reader opens it.
    timeline.hidden = false;
    timeline.addEventListener('toggle', () => {
        if (!timeline.open || timeline.dataset.requested) return;
        timeline.dataset.requested = 'true';
        const link = timeline.querySelector('.twitter-timeline');
        const root = document.documentElement;
        link.dataset.theme = root.dataset.theme === 'dark' || root.classList.contains('system-dark')
            ? 'dark' : 'light';
        const loader = document.createElement('script');
        loader.src = 'https://platform.twitter.com/widgets.js';
        loader.async = true;
        loader.addEventListener('load', () => window.twttr?.widgets?.load(timeline), { once: true });
        document.head.append(loader);
    });
})();
