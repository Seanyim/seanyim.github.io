(() => {
    const options = [...document.querySelectorAll('[data-site-language]')];
    const translated = [...document.querySelectorAll('[data-zh]')]
        .map(node => [node, node.textContent]);
    const labels = [...document.querySelectorAll('[data-zh-label]')]
        .map(node => [node, node.getAttribute('aria-label')]);
    const placeholders = [...document.querySelectorAll('[data-zh-placeholder]')]
        .map(node => [node, node.getAttribute('placeholder')]);

    let preferred = 'en';
    try {
        preferred = localStorage.getItem('site-language') || 'en';
    } catch (error) {
        // The current visit can still be translated when storage is unavailable.
    }

    function setLanguage(language) {
        const chinese = language === 'zh-CN';
        document.documentElement.lang = chinese ? 'zh-CN' : 'en';
        for (const [node, english] of translated) node.textContent = chinese ? node.dataset.zh : english;
        for (const [node, english] of labels) node.setAttribute('aria-label', chinese ? node.dataset.zhLabel : english);
        for (const [node, english] of placeholders) node.setAttribute('placeholder', chinese ? node.dataset.zhPlaceholder : english);
        for (const option of options) {
            const selected = option.dataset.siteLanguage === document.documentElement.lang;
            option.setAttribute('aria-pressed', String(selected));
        }
    }

    for (const option of options) {
        option.addEventListener('click', () => {
            const language = option.dataset.siteLanguage;
            setLanguage(language);
            try {
                localStorage.setItem('site-language', language);
            } catch (error) {
                // Keep the selection for this page even without persistent storage.
            }
            closeThemeDropdown();
            document.getElementById('theme-toggle').focus();
        });
    }
    setLanguage(preferred);
})();
