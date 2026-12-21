(async () => {
    const container = document.querySelector('[data-shared-x]');
    if (!container || location.hostname !== 'seanyim.github.io') return;

    try {
        const response = await fetch(
            'https://raw.githubusercontent.com/Seanyim/seanyim.github.io/main/data/shared-x-posts.json',
            { credentials: 'omit', cache: 'no-cache' }
        );
        if (!response.ok) return;

        const entries = await response.json();
        if (!Array.isArray(entries) || !entries.length) return;

        const template = container.querySelector('template');
        const rows = document.createDocumentFragment();
        const existing = new Set(Array.from(document.querySelectorAll('.x-post a'),
            link => new URL(link.href).pathname.split('/').at(-1)));
        const limit = Number(container.dataset.sharedLimit) || Infinity;
        const language = document.documentElement.lang;
        for (const entry of entries) {
            if (rows.childElementCount >= limit) break;
            if (!entry || typeof entry.url !== 'string' || typeof entry.date !== 'string' ||
                typeof entry.note !== 'string') continue;
            const match = /^https:\/\/x\.com\/(?:[a-z0-9_]{1,15}|i\/web)\/status\/(\d{1,22})$/i.exec(entry.url);
            if (!match || existing.has(match[1]) || Number.isNaN(Date.parse(entry.date))) continue;
            existing.add(match[1]);

            const row = template.content.firstElementChild.cloneNode(true);
            const timestamp = row.querySelector('time');
            timestamp.dateTime = entry.date;
            timestamp.textContent = new Date(entry.date).toLocaleDateString(language);
            const note = row.querySelector('[data-shared-note]');
            note.textContent = entry.note;
            note.hidden = !entry.note;
            const repost = row.querySelector('[data-shared-repost]');
            repost.hidden = entry.repost !== true;
            if (entry.repost === true && row.classList.contains('tweet-card')) {
                row.dataset.category = 'Repost';
            }
            row.querySelector('.x-post a').href = entry.url;
            rows.append(row);
        }

        if (!rows.childElementCount) return;
        if (container.dataset.sharedLimit) {
            // The sidebar shows three entries. The full archive keeps older ones.
            const curated = [...container.querySelectorAll(':scope > li')];
            const recent = [...rows.children, ...curated].sort((a, b) => {
                const first = a.querySelector('time')?.dateTime ?? '';
                const second = b.querySelector('time')?.dateTime ?? '';
                return second.localeCompare(first);
            });
            container.replaceChildren(...recent.slice(0, limit));
        } else {
            container.append(rows);
        }
        window.observeXPosts?.(container);
    } catch {
        // The published static posts remain available if the GitHub feed cannot be loaded.
    }
})();
