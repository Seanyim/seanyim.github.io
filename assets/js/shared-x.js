(() => {
    const feed = document.querySelector('[data-shared-x]');
    if (!feed) return;

    const list = feed.querySelector('[data-feed-items]');
    const template = feed.querySelector('[data-native-x]');
    const form = feed.querySelector('.feed-controls');
    const status = feed.querySelector('[data-feed-status]');
    const more = feed.querySelector('[data-feed-more]');
    const compact = Number(feed.dataset.sharedLimit);
    const pageSize = compact || 12;
    const owner = 'SeanYim_X';
    const home = location.hostname === 'seanyim.github.io';
    const source = home
        ? 'https://raw.githubusercontent.com/Seanyim/seanyim.github.io/main/data/shared-x-posts.json'
        : '/data/shared-x-posts.json';
    const cache = new Map();
    const pending = new WeakMap();
    const statusId = url => /^https:\/\/x\.com\/(?:[a-z0-9_]{1,15}|i\/web)\/status\/(\d{1,22})$/i.exec(url)?.[1];
    const chinese = () => document.documentElement.lang === 'zh-CN';
    const label = (english, zh) => chinese() ? zh : english;

    function safeUrl(value) {
        try {
            const url = new URL(value);
            return url.protocol === 'https:' && !url.username && !url.password ? url : null;
        } catch {
            return null;
        }
    }

    function profileHandle(value) {
        const url = safeUrl(value);
        if (!url || !['x.com', 'twitter.com', 'www.x.com', 'www.twitter.com'].includes(url.hostname)) return '';
        return /^\/([a-z0-9_]{1,15})\/?$/i.exec(url.pathname)?.[1] || '';
    }

    function makeEntry(value) {
        if (typeof value?.url !== 'string' || typeof value.date !== 'string') return null;
        const id = statusId(value.url);
        if (!id || Number.isNaN(Date.parse(value.date))) return null;
        const handle = /^[/]([a-z0-9_]{1,15})[/]status[/]/i.exec(new URL(value.url).pathname)?.[1] || '';
        const kind = value.repost === true ? 'repost' : handle.toLowerCase() === owner.toLowerCase() ? 'post' : 'shared';
        return {
            id, url: value.url, date: value.date, kind, handle,
            note: typeof value.note === 'string' ? value.note : '',
            media: Array.isArray(value.media) ? value.media : [],
            avatar: value.avatar,
            manual: value.manual === true,
            searchText: ''
        };
    }

    const staticEntries = [...list.querySelectorAll('[data-feed-note]')].map(node => {
        const note = node.querySelector('[data-note-copy]')?.textContent.trim() || '';
        return makeEntry({url: node.dataset.xUrl, date: node.dataset.date, note, repost: node.dataset.repost === 'true',
            manual: true})
            || {date: node.dataset.date, kind: 'note', note, node, searchText: node.textContent.trim()};
    });

    function getPost(entry) {
        if (cache.has(entry.id)) return cache.get(entry.id);
        const params = new URLSearchParams({url: entry.url, omit_script: 'true', dnt: 'true', lang: 'en'});
        const request = fetch('https://publish.x.com/oembed?' + params, {
            credentials: 'omit', signal: AbortSignal.timeout?.(9000)
        }).then(async response => {
            if (!response.ok) return null;
            const data = await response.json();
            if (typeof data.html !== 'string' || !data.html.includes(entry.id)) return null;
            const handle = profileHandle(data.author_url);
            const parsed = new DOMParser().parseFromString(data.html, 'text/html');
            const quote = parsed.querySelector('blockquote.twitter-tweet');
            const paragraph = quote?.querySelector(':scope > p');
            if (!paragraph || !handle) return null;
            const parts = [...paragraph.childNodes].map(node => ({
                text: node.nodeName === 'BR' ? '\n' : node.textContent,
                url: node.nodeName === 'A' ? safeUrl(node.getAttribute('href')) : null
            }));
            const link = [...quote.querySelectorAll(':scope > a')].find(a => a.getAttribute('href')?.includes('/status/' + entry.id));
            return {
                handle, parts,
                name: typeof data.author_name === 'string' ? data.author_name : handle,
                date: link?.textContent.trim()
            };
        }).catch(() => null);
        cache.set(entry.id, request);
        return request;
    }

    function cdnImage(value) {
        const url = typeof value === 'string' && safeUrl(value);
        if (!url || url.hostname !== 'pbs.twimg.com') return '';
        return url.href;
    }

    function identify(card, entry, post) {
        const handle = post?.handle || entry.handle;
        const name = post?.name || (handle === owner ? 'Sean Yim' : handle) || 'X';
        card.querySelector('[data-x-name]').textContent = name;
        card.querySelector('[data-x-handle]').textContent = handle ? '@' + handle : '';
        card.querySelector('[data-x-account]').href = handle ? 'https://x.com/' + handle : entry.url;
        const avatar = cdnImage(entry.avatar) || (handle.toLowerCase() === owner.toLowerCase() ? feed.dataset.ownerAvatar : '');
        if (avatar) {
            const image = card.querySelector('[data-x-avatar]');
            image.src = avatar;
            image.hidden = false;
        }
    }

    function localizeCard(card, entry, displayDate = entry.displayDate || entry.date) {
        const time = card.querySelector('[data-x-date]');
        time.dateTime = displayDate;
        time.textContent = new Intl.DateTimeFormat(chinese() ? 'zh-CN' : 'en', {
            dateStyle: 'medium', timeZone: 'UTC'
        }).format(new Date(displayDate));
        const sourceLink = card.querySelector('[data-x-view]');
        sourceLink.textContent = label('Open on X ↗', '在 X 上查看 ↗');
        const repost = card.querySelector('[data-x-repost]');
        repost.hidden = !['repost', 'shared'].includes(entry.kind);
        repost.textContent = entry.manual || entry.kind === 'shared'
            ? label('Shared by @' + owner, '@' + owner + ' 分享')
            : label('Reposted by @' + owner, '@' + owner + ' 转发');
        if (card.dataset.copyState) {
            card.querySelector('[data-x-copy]').textContent = card.dataset.copyState === 'loading'
                ? label('Loading post…', '正在加载帖子…')
                : label('Post text is available on X.', '请在 X 查看帖子内容。');
        }
    }

    let xWidgets;
    function loadXWidgets() {
        if (window.twttr?.widgets) return Promise.resolve(window.twttr.widgets);
        if (!xWidgets) {
            xWidgets = new Promise(resolve => {
                const script = document.createElement('script');
                script.src = 'https://platform.twitter.com/widgets.js';
                script.async = true;
                script.addEventListener('load', () => resolve(window.twttr?.widgets || null), {once: true});
                script.addEventListener('error', () => resolve(null), {once: true});
                document.head.append(script);
            });
        }
        return xWidgets;
    }

    async function openVideo(entry) {
        const dialog = document.createElement('dialog');
        dialog.className = 'feed-video-dialog';
        dialog.setAttribute('aria-label', label('X video', 'X 视频'));
        const header = document.createElement('header');
        const title = document.createElement('h2');
        title.textContent = label('X video', 'X 视频');
        const close = document.createElement('button');
        close.type = 'button';
        close.autofocus = true;
        close.textContent = label('Close', '关闭');
        close.addEventListener('click', () => dialog.close());
        header.append(title, close);

        const player = document.createElement('div');
        player.className = 'feed-video-player';
        const embed = document.createElement('blockquote');
        embed.className = 'twitter-video';
        embed.dataset.dnt = 'true';
        const root = document.documentElement;
        embed.dataset.theme = root.dataset.theme === 'dark' || root.classList.contains('system-dark') ? 'dark' : 'light';
        const view = document.createElement('a');
        view.href = entry.url;
        view.target = '_blank';
        view.rel = 'noopener noreferrer';
        view.textContent = label('Open on X ↗', '在 X 上查看 ↗');
        embed.append(view.cloneNode(true));
        player.append(embed);
        dialog.append(header, player, view);
        dialog.addEventListener('close', () => dialog.remove(), {once: true});
        document.body.append(dialog);
        dialog.showModal();
        embed.dataset.width = String(Math.min(550, Math.round(player.getBoundingClientRect().width)));

        try {
            const widgets = await loadXWidgets();
            if (!dialog.open) return;
            if (widgets) await widgets.load(player);
            else embed.remove();
        } catch {
            embed.remove();
        }
    }

    function imageLink(src, url) {
        const link = document.createElement('a');
        link.href = url;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        const image = document.createElement('img');
        image.src = src;
        image.alt = label('Photo from the X post', '帖子照片');
        image.loading = 'lazy';
        link.append(image);
        return link;
    }

    function videoPreview(src, entry) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'feed-video-trigger';
        if (src) {
            const image = document.createElement('img');
            image.src = src;
            image.alt = '';
            image.loading = 'lazy';
            button.append(image);
        }
        const caption = document.createElement('span');
        caption.textContent = label('▶ Play video', '▶ 播放视频');
        button.append(caption);
        button.addEventListener('click', () => openVideo(entry));
        return button;
    }

    function renderMedia(card, entry) {
        const media = card.querySelector('[data-x-media]');
        for (const item of entry.media.slice(0, compact ? 1 : 4)) {
            const imageUrl = cdnImage(item?.src);
            if (item?.kind === 'photo' && imageUrl) media.append(imageLink(imageUrl, entry.url));
            if (['video', 'animated_gif'].includes(item?.kind) && (imageUrl || item.video)) {
                media.append(videoPreview(imageUrl, entry));
            }
        }
        media.hidden = !media.childElementCount;
    }

    async function loadCard(card) {
        const entry = pending.get(card);
        if (!entry) return;
        renderMedia(card, entry);
        const post = await getPost(entry);
        if (!card.isConnected) return;
        const copy = card.querySelector('[data-x-copy]');
        if (!post) {
            card.dataset.copyState = 'unavailable';
            localizeCard(card, entry);
            return;
        }
        identify(card, entry, post);
        const actualDate = new Date(post.date ? post.date + ' UTC' : NaN);
        if (entry.kind === 'post' && !Number.isNaN(actualDate.getTime())) {
            entry.displayDate = actualDate.toISOString();
        }
        entry.searchText = [post.name, post.handle, ...post.parts.map(part => part.text)].join(' ');
        delete card.dataset.copyState;
        copy.replaceChildren();
        for (const part of post.parts) {
            if (!card.querySelector('[data-x-media]').hidden && /^pic[.]twitter[.]com\//i.test(part.text.trim())) continue;
            if (!part.url || compact) {
                copy.append(part.text);
                continue;
            }
            const link = document.createElement('a');
            link.href = part.url.href;
            link.target = '_blank';
            link.rel = 'noopener noreferrer';
            link.textContent = part.text;
            copy.append(link);
        }
        if (!entry.searchText.trim()) card.dataset.copyState = 'unavailable';
        localizeCard(card, entry);
        copy.hidden = !copy.textContent.trim();
    }

    const observer = 'IntersectionObserver' in window ? new IntersectionObserver(changes => {
        for (const {target, isIntersecting} of changes) {
            if (!isIntersecting) continue;
            observer.unobserve(target);
            loadCard(target);
        }
    }, {rootMargin: '260px 0px'}) : null;

    function createCard(entry) {
        if (entry.node) return entry.node;
        const card = template.content.firstElementChild.cloneNode(true);
        pending.set(card, entry);
        card.dataset.copyState = 'loading';
        card.querySelector('[data-x-view]').href = entry.url;
        const note = card.querySelector('[data-x-note]');
        note.hidden = !entry.note;
        note.textContent = entry.note;
        identify(card, entry);
        localizeCard(card, entry);
        return card;
    }

    let entries = staticEntries;
    let matches = [];
    let shown = 0;
    let failed = false;

    function updateStatus() {
        if (!status) return;
        status.textContent = !matches.length
            ? label('No posts match these filters.', '没有符合条件的帖子。')
            : label('Showing ' + shown + ' of ' + matches.length, '已显示 ' + shown + ' 条，共 ' + matches.length + ' 条');
        if (failed) status.textContent += label(' · X archive temporarily unavailable', ' · X 归档暂时不可用');
    }

    function appendBatch(advance = false) {
        const cards = matches.slice(shown, shown + pageSize).map(createCard);
        list.append(...cards);
        shown += cards.length;
        for (const card of cards) {
            if (!pending.has(card)) continue;
            if (observer) observer.observe(card);
            else loadCard(card);
        }
        if (more) more.hidden = shown >= matches.length;
        updateStatus();
        if (advance && cards[0]) {
            cards[0].tabIndex = -1;
            cards[0].focus();
        }
    }

    function applyFilters() {
        const values = form && new FormData(form);
        const year = values?.get('year');
        const kind = values?.get('kind');
        const query = (values?.get('query') || '').trim().toLowerCase();
        matches = entries.filter(entry =>
            (!year || entry.date.slice(0, 4) === year)
            && (!kind || entry.kind === kind)
            && (!query || [entry.handle, entry.note, entry.searchText].join(' ').toLowerCase().includes(query)));
        observer?.disconnect();
        list.replaceChildren();
        shown = 0;
        appendBatch();
    }

    async function refresh() {
        try {
            const response = await fetch(source, {credentials: 'omit', cache: 'no-cache'});
            if (!response.ok) throw new Error('Archive unavailable');
            const data = await response.json();
            if (!Array.isArray(data)) throw new Error('Archive unavailable');
            const received = data.map(makeEntry).filter(Boolean);
            const nativeIds = new Set(received.map(entry => entry.id));
            entries = received.concat(staticEntries.filter(entry => !nativeIds.has(entry.id)));
        } catch {
            failed = true;
        }
        entries.sort((a, b) => Date.parse(b.date) - Date.parse(a.date));
        if (form) {
            const year = form.elements.year;
            const years = [...new Set(entries.map(entry => entry.date.slice(0, 4)).filter(y => /^\d{4}$/.test(y)))].sort().reverse();
            for (const value of years) year.add(new Option(value, value));
            form.hidden = false;
        }
        applyFilters();
    }

    form?.addEventListener('submit', event => event.preventDefault());
    form?.addEventListener('input', applyFilters);
    more?.addEventListener('click', () => appendBatch(true));
    new MutationObserver(() => {
        for (const card of list.children) {
            const entry = pending.get(card);
            if (entry) localizeCard(card, entry);
        }
        updateStatus();
    }).observe(document.documentElement, {attributeFilter: ['lang']});
    refresh();
})();
