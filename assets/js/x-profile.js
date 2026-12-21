(async () => {
    const section = document.getElementById('synced-x-feed');
    const fixture = document.getElementById('synced-x-post-template');
    if (!section || !fixture || location.hostname !== 'seanyim.github.io') return;

    try {
        const response = await fetch(
            'https://raw.githubusercontent.com/Seanyim/seanyim.github.io/main/data/x-feed.json',
            { credentials: 'omit' }
        );
        if (!response.ok) return;
        const feed = await response.json();
        if (feed.handle !== 'SeanYahn_X' || !Array.isArray(feed.posts)) return;
        const list = section.querySelector('ul');
        for (const item of feed.posts.slice(0, 6)) {
            if (typeof item.id !== 'string' || !/^[0-9]{1,22}$/.test(item.id) ||
                !/^\d{4}-\d{2}-\d{2}$/.test(item.date) ||
                !['post', 'repost'].includes(item.kind)) continue;
            const row = fixture.content.cloneNode(true);
            const timestamp = row.querySelector('time');
            timestamp.dateTime = item.date;
            timestamp.textContent = item.date;
            row.querySelector('.x-repost-label').hidden = item.kind !== 'repost';
            const account = item.kind === 'repost' ? 'i/web' : 'SeanYahn_X';
            row.querySelector('a').href = 'https://x.com/' + account + '/status/' + item.id;
            list.append(row);
        }
        if (!list.childElementCount) return;
        section.hidden = false;
        document.getElementById('curated-x-posts').hidden = true;
        window.observeXPosts?.(section);
    } catch (error) {
        // Keep the profile link and curated posts when the public cache is unavailable.
    }
})();
