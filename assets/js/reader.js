(() => {
    const button = document.querySelector('[data-copy-entry]');
    if (!button) return;
    const status = document.querySelector('[data-copy-status]');
    button.addEventListener('click', async () => {
        const chinese = document.documentElement.lang === 'zh-CN';
        try {
            await navigator.clipboard.writeText(location.href);
            status.textContent = chinese ? '已复制链接。' : 'Link copied.';
        } catch {
            status.textContent = chinese ? '请从地址栏复制链接。' : 'Copy the link from your browser’s address bar.';
        }
    });
})();
