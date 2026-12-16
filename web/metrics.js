function growth(v) {
    if (v.origin !== 'network' || v.views == null || !v.countAt || Date.now() - v.countAt > 24 * 36e5) return null;
    const prev = (v.samples || []).filter(([at, count])=>v.countAt - at >= 4 * 36e5 && v.countAt - at <= 48 * 36e5 && count <= v.views).sort((a, b)=>Math.abs(v.countAt - a[0] - 6 * 36e5) - Math.abs(v.countAt - b[0] - 6 * 36e5))[0];
    if (!prev) return null;
    let diff = v.views - prev[1], h = (v.countAt - prev[0]) / 36e5;
    return {
        text: '+' + nf(diff) + ' за ' + h.toLocaleString('ru-RU', {
            maximumFractionDigits: 1
        }) + ' ч',
        speed: diff / h
    };
}

function signal(v) {
    let base = {
        text: 'Сравнение с автором пока недоступно.',
        outlier: false
    };
    if (v.source === 'YouTube') return {
        ...base,
        text: 'Для YouTube показываем просмотры и их прирост отдельно от Reels.'
    };
    if (v.source === 'Instagram' && !v.url.includes('/reel/')) return {
        ...base,
        text: 'Для сравнения нужны ссылки на Reels.'
    };
    if (v.views == null || !v.date || !v.author || v.author === 'Автор не указан' || v.author === 'Ссылка из Bluesky') return base;
    function eligible(x) {
        let age = Math.floor(Date.now() / 864e5) - Math.floor(Date.parse(x.date) / 864e5);
        return x.views != null && age >= 7 && age <= 120 && (x.source !== 'Instagram' || x.url.includes('/reel/'));
    }
    if (!eligible(v)) return {
        ...base,
        text: 'Для сравнения из архива подходят публикации возрастом 7–120 дней.'
    };
    const others = p.videos.filter((x)=>x.url !== v.url && x.source === v.source && authorName(x) === authorName(v) && eligible(x)).sort((a, b)=>b.date.localeCompare(a.date)).slice(0, 20);
    if (others.length < 10) return {
        ...base,
        text: 'Для сравнения с автором есть ' + others.length + ' из 10 других роликов за 7–120 дней.'
    };
    const med = (xs)=>{
        let a = xs.slice().sort((a, b)=>a - b), mid = Math.floor(a.length / 2);
        return a.length % 2 ? a[mid] : (a[mid] + a[mid - 1]) / 2;
    };
    let normal = med(others.map((x)=>x.views));
    if (!normal) return {
        ...base,
        text: 'Обычное число просмотров равно нулю, сравнение пропущено.'
    };
    let X = v.views / normal, outlier = X >= (p.minRatio ?? 2) && v.views >= (p.minViews ?? 3000);
    let reaction = (x)=>x.views > 0 && x.likes != null && x.comments != null ? (x.likes + x.comments) / x.views : null;
    const rates = others.map(reaction).filter((x)=>x != null), M = rates.length >= 10 && med(rates), Y = M && reaction(v) != null ? reaction(v) / M : null;
    return {
        outlier,
        ratio: X,
        reactionRatio: Y,
        text: 'Примерно ×' + X.toLocaleString('ru-RU', {
            maximumFractionDigits: 2
        }) + ' к норме автора (' + nf(normal) + ' просмотров по ' + others.length + ' видео). ' + (Y == null ? 'Отклик неизвестен.' : Y >= 1.2 ? 'Отклик выше обычного.' : Y >= .8 ? 'Отклик обычный.' : 'Отклик ниже обычного. Проверьте продвижение.') + ' Возможны платные показы и просмотры из Facebook.'
    };
}

function summary(v) {
    let a = signal(v), g = growth(v);
    if (g) a.text = 'Просмотры ' + g.text + '. ' + a.text;
    if (!a.outlier || mechanic(v) === 'процесс') return a.text;
    let cohort = p.videos.filter((x)=>x.source === v.source && mechanic(x) === mechanic(v) && x.date && Date.parse(x.date) <= Date.now() && Date.now() - Date.parse(x.date) <= 30 * 864e5 && signal(x).outlier);
    let n = new Set(cohort.map((x)=>authorName(x))).size;
    return a.text + (n > 1 ? ' Похожий формат по заголовкам встречается у ' + n + ' авторов за 30 дней. Проверьте независимость и отсутствие копий.' : '');
}

function authorName(v) {
    return v.author.toLowerCase().trim().replace(/^@/, '');
}

function prioritize(rows) {
    const candidates = rows.map((v)=>{
        const key = signal(v);
        const custom = v.origin === 'manual' || v.shots || v.provider === 'graph';
        const text = (v.title + ' ' + v.author).toLowerCase();
        const phrase = [
            p.topic,
            p.query,
            p.effective
        ].join(' ').toLowerCase().split(/[^a-zа-яё0-9]+/i);
        const relevant = custom || phrase.some((x)=>x.length >= 3 && text.includes(x));
        const strength = key.outlier ? key.ratio : 0;
        return {
            v,
            relevant: !!relevant,
            strength,
            ready: !!v.shots,
            publication: Date.parse(v.date) || 0
        };
    });
    return candidates.sort((a, b)=>b.relevant - a.relevant || b.strength - a.strength || b.ready - a.ready || b.publication - a.publication || a.v.i - b.v.i).map((x)=>x.v);
}
