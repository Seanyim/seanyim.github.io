(() => {
    const contents = document.querySelector('[data-report-contents]');
    if (!contents) return;

    const wide = window.matchMedia('(min-width: 58rem)');
    const setMenu = () => { contents.open = wide.matches; };
    setMenu();
    wide.addEventListener('change', setMenu);

    const sections = [...contents.querySelectorAll('a[href^="#"]')].map(link => ({
        link,
        heading: document.getElementById(link.getAttribute('href').slice(1))
    })).filter(section => section.heading);
    contents.addEventListener('click', event => {
        if (!wide.matches && event.target.closest('a[href^="#"]')) contents.open = false;
    });

    let pending = false;
    const markCurrent = () => {
        pending = false;
        let current = sections[0];
        for (const section of sections) {
            if (section.heading.getBoundingClientRect().top > 115) break;
            current = section;
        }
        for (const section of sections) {
            if (section === current) section.link.setAttribute('aria-current', 'location');
            else section.link.removeAttribute('aria-current');
        }
    };
    window.addEventListener('scroll', () => {
        if (!pending) {
            pending = true;
            window.requestAnimationFrame(markCurrent);
        }
    }, { passive: true });
    window.addEventListener('load', markCurrent, { once: true });
    markCurrent();

    const print = document.querySelector('[data-print-report]');
    print.hidden = false;
    print.addEventListener('click', () => window.print());
})();
