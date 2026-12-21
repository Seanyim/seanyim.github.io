(() => {
    const links = [...document.querySelectorAll('.archive-entry')];
    const legacyId = new URLSearchParams(location.search).get('id');
    const legacy = legacyId && links.find(link => link.dataset.entryId === legacyId);
    if (legacy) {
        location.replace(legacy.href + location.hash);
        return;
    }

    const search = document.getElementById('archive-search');
    if (!search) return;
    const category = document.getElementById('archive-category');
    const empty = document.getElementById('archive-empty');

    function filter() {
        const needle = search.value.trim().toLowerCase();
        let visible = 0;
        for (const link of links) {
            const row = link.parentElement;
            const matchesCategory = !category.value || category.value === row.dataset.category;
            row.hidden = !matchesCategory || !link.textContent.toLowerCase().includes(needle);
            if (!row.hidden) visible += 1;
        }
        empty.hidden = visible > 0;
    }

    search.addEventListener('input', filter);
    category.addEventListener('change', filter);
    window.addEventListener('pageshow', filter);
    filter();
})();
