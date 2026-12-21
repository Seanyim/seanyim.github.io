(() => {
    if (!('IntersectionObserver' in window) ||
        window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

    const observer = new IntersectionObserver(entries => {
        for (const entry of entries) {
            if (!entry.isIntersecting) continue;
            entry.target.classList.add('section-reveal');
            observer.unobserve(entry.target);
        }
    }, { threshold: 0.12 });
    document.querySelectorAll('[data-reveal]').forEach(section => observer.observe(section));
})();
