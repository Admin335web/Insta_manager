function options() {
    let names = [
        'Все',
        'Instagram',
        ...new Set(p.videos.map((x)=>x.source).filter((k)=>k !== 'Instagram'))
    ];
    return names.map((k, i)=>btn(k, 'setFilter(' + i + ')', k === filter ? 'chosen' : '')).join('');
}

function setFilter(i) {
    filter = [
        'Все',
        'Instagram',
        ...new Set(p.videos.map((x)=>x.source).filter((k)=>k !== 'Instagram'))
    ][i];
    limit = 15;
    $('.tags').innerHTML = options();
    cards();
}

let originFilter = "";
function originSwitch() {
    const groups = [["", "Все записи"], ["network", "Из сети"], ["manual", "Вручную"], ["archive", "Архив"]];
    return '<select aria-label="Происхождение" id="originFilter" onchange="originFilter=this.value;limit=15;cards()">' +
        groups.map(([key, name])=>{
            const total = p.videos.filter(v=>(!key || v.origin === key) && !p.hidden.includes(v.url)).length;
            return '<option value="' + key + '" ' + (key === originFilter ? 'selected' : '') + '>' +
                name + ' · ' + total + '</option>';
        }).join('') + '</select>';
}

function feed() {
    let msg = state.warning || (state.offline ? 'Автономный режим · поиск отключён' : busy() ? 'Ищем новые видео…' : !p.last ? p.auto ? 'Запускаем поиск…' : 'Автопоиск выключен' : p.log?.some((x)=>typeof x[1] === 'number') ? 'Поиск ' + time(p.last) + ' · новых ' + p.added : 'Источники не ответили · показаны сохранённые материалы');
    app.innerHTML = heading('Что снять сегодня?', p.topic + '  /  ' + p.market, btn('Добавить ссылку', 'add()', '', 'link') + (state.offline ? '' : btn(busy() ? 'Идёт поиск' : 'Найти сейчас', 'refresh()', 'primary', 'search'))) + '<div class="bar"><div class="tags">' + options() + '</div><div class="line"><div class="search">' + icon('search') + '<input type="search" aria-label="Поиск по ленте" placeholder="Поиск по ленте" value="' + esc(term) + '" oninput="term=this.value;cards()"></div>' + originSwitch() + '<select aria-label="Сортировка" id="sort" onchange="sort=this.value;cards()"><option value="default">Подборка</option><option value="recent">Сначала новые</option><option value="growth">По приросту в час</option><option value="top">По просмотрам</option><option value="reaction">По лайкам</option></select></div></div><div class="row status">' + btn('План на неделю', 'planWeek()', 'action', 'grid') + ' &nbsp; ' + esc(msg) + ' · ' + btn('Источники', "go(\'settings\')", 'ghost') + '</div><section id="cards"></section><div class="bottom">Архив содержит публичные примеры, найденные 13 декабря 2026 года. Цифры из поисковой выдачи могли измениться. Метки «Из сети» относятся к последнему получению данных. Сценарии — предложения для вашей съёмки.</div>';
    $('#sort').value = sort;
    cards();
}

async function refresh() {
    if (busy()) return toast('Поиск уже идёт');
    if (await api('refresh')) {
        toast('Обновляем источники');
        setTimeout(()=>api(), 500);
    }
}

function cover(i) {
    let colors = [
        [
            '#34584b',
            '#b0c499',
            '#e5c097'
        ],
        [
            '#906153',
            '#dda378',
            '#642e2d'
        ],
        [
            '#654b8a',
            '#c4a0db',
            '#292235'
        ],
        [
            '#324b61',
            '#98bdcf',
            '#ed8360'
        ]
    ][i % 4];
    let geom = p.cover === 'arches' ? '<path d="M56 300V138a60 70 0 0 1 120 0V300m42 0V138a60 70 0 0 1 120 0V300m42 0V138a60 70 0 0 1 120 0V300" fill="' + colors[1] + '"/><path d="M0 50Q270 184 560 50" fill="none" stroke="#f4e3bf" stroke-width="2"/>' + Array.from({
        length: 11
    }, (_, n)=>'<circle cx="' + (n * 50 + 28) + '" cy="' + (116 - Math.pow(n - 5, 2) * 2.1) + '" r="6" fill="#ffefbe"/>').join('') : p.cover === 'cup' ? '<ellipse fill="' + colors[1] + '" cx="300" cy="180" rx="229" ry="130"/><circle fill="#fcdeb5" cx="265" cy="158" r="114"/><circle fill="#854b32" cx="265" cy="158" r="97"/><path fill="#f3d9ac" d="M265 220Q144 131 218 112Q241 102 265 134Q302 84 331 131Q348 161 265 220"/>' : '<circle cx="406" cy="89" r="53" fill="' + colors[2] + '"/><path fill="' + colors[1] + '" d="M0 198L294 96L560 149V300H0Z"/>' + Array.from({
        length: 17
    }, (_, j)=>'<path d="M' + (j * 64 - 250) + ' 300 L' + (j * 32 + 55) + ' 125" stroke="#101c29" stroke-width="3" opacity=".29"/>').join('') + '<path d="M62 233V30L83 36V226M124 204V48L144 54V199M183 187V68L201 74V182M240 169V86L254 90V166M50 46L280 111V92L50 22" fill="#172f31"/>';
    return '<svg viewBox="0 0 560 300" preserveAspectRatio="xMidYMid slice"><rect width="560" height="300" fill="' + colors[0] + '"/>' + geom + '</svg>';
}

function planWeek() {
    const visible = p.videos.map((v, i)=>({
            ...v,
            i
        })).filter((v)=>!p.hidden.includes(v.url) && !p.saved[v.url]);
    const chosen = [], authors = new Set, formats = new Set;
    for (const archive of [false, true]) {
        const ordered = prioritize(visible.filter(v=>(v.origin === "archive") === archive));
        for(let step = 0; step < 3; step++)for (let v of ordered){
            if (chosen.length >= 5 || chosen.includes(v) || step < 2 && authors.has(authorName(v)) || step === 0 && formats.has(mechanic(v))) continue;
            chosen.push(v);
            authors.add(authorName(v));
            formats.add(mechanic(v));
        }
    }
    show('План на неделю', '<p>До пяти идей для проекта «' + esc(p.name) + '». План охватывает весь проект. Сначала идут найденные и добавленные видео, затем примеры из архива. Сохранённые и скрытые ролики исключены.</p>' + (chosen.length ? chosen.map((v)=>'<div class="listrow"><div><h3>' + esc(ideaFor(v, 0).title) + '</h3><p>' + esc(ideaFor(v, 0).hook) + '</p><small>' + esc(v.source + ' · ' + v.author + ' · ' + (v.origin === 'archive' ? 'Архив' : date(v.date))) + '</small></div>' + btn('Сценарий', 'openIdea(' + v.i + ')', 'action') + '</div>').join('') : '<p class="notice">Пока нет новых примеров. Можно начать со своей темы.</p>') + '<div class="space"></div>' + btn('Сценарий по теме', 'draft()', '', 'pen'));
}

function cards() {
    let rows = p.videos.map((v, i)=>({
            ...v,
            i
        })).filter((v)=>!p.hidden.includes(v.url) && (!originFilter || v.origin === originFilter) && (filter === 'Все' || v.source === filter) && [
            v.title,
            v.author,
            v.format,
            v.idea
        ].join(' ').toLowerCase().includes(term.toLowerCase().trim()));
    if (sort === 'growth') {
        for (let v of rows)v.speed = growth(v)?.speed ?? -1;
        rows.sort((a, b)=>b.speed - a.speed);
    } else if (sort === 'recent') rows.sort((a, b)=>(b.date || '').localeCompare(a.date || ''));
    else if (sort === 'top' || sort === 'reaction') {
        let k = sort === 'top' ? 'views' : 'likes';
        rows.sort((a, b)=>(b[k] ?? -1) - (a[k] ?? -1));
    } else rows = prioritize(rows);
    let out = rows.slice(0, limit).map((v)=>{
        let id = v.url.match(/youtube\.com\/watch\?v=([\w-]{11})/), save = p.saved[v.url], m = mechanic(v);
        let bg = id && !state.offline ? '<img referrerpolicy="no-referrer" loading="lazy" alt="" src="https://i.ytimg.com/vi/' + id[1] + '/hqdefault.jpg" onload="if(this.naturalWidth>150)this.style.opacity=1">' : '';
        let info = v.views != null ? icon('eye') + nf(v.views) : 'Нет данных о просмотрах';
        if (v.likes != null) info += ' &nbsp; ' + icon('heart') + nf(v.likes);
        return '<article class="card"><a target="_blank" rel="noopener noreferrer" aria-label="Открыть оригинал" href="' + esc(v.url) + '" class="poster">' + cover(v.i) + bg + '<span class="badge"><i style="background:' + (({
            Instagram: '#ff74c5',
            YouTube: '#fa534c'
        })[v.source] || '#b9ddfb') + '"></i>' + esc(v.source) + '</span><span class="play">' + icon('play') + '</span><span class="fig">' + info + '</span></a>' + btn('', 'pin(' + v.i + ')', 'bookmark ' + (save ? 'pinned' : ''), 'save', save ? 'Открыть сохранённое' : 'Сохранить идею') + '<div class="content"><div class="meta"><span>' + esc(v.author) + '</span><span>' + date(v.date) + '</span></div><h3>' + esc(v.idea || ideaFor(v, 0).title) + '</h3><p>' + esc(v.title) + '</p><div class="foot"><span class="tag">' + esc((signal(v).outlier ? 'Выше нормы' : growth(v)?.text || (v.origin === 'archive' ? 'Архив' : v.origin === 'manual' ? 'Вручную' : 'Из сети')) + ' · ' + m) + '</span>' + btn('Сценарий', 'openIdea(' + v.i + ')', 'action', 'pen') + '</div></div></article>';
    }).join('');
    $('#cards').innerHTML = (sort === 'growth' ? '<p class="note">Сравниваем два замера одного ролика с интервалом 4–48 часов. Ближайший к 6 часам интервал в приоритете. Вверху — наибольшая прибавка просмотров в час. Ниже — видео без пары свежих замеров.</p>' : '') + (out ? '<div class="grid">' + out + '</div>' : '<div class="empty"><h2>' + (busy() ? 'Ищем подходящие примеры…' : 'По этим условиям роликов пока нет') + '</h2><p>' + (filter === 'Instagram' ? 'Без подключения Meta доступны только открытые ссылки и ваши примеры. Другие площадки не учитываются в статистике Reels.' : 'Можно сменить запрос, добавить ссылку или начать со сценария по теме. Идеи без источников помечаются отдельно.') + '</p><div class="row">' + btn('Сценарий по теме', 'draft()', 'primary', 'pen') + btn('Добавить ссылку', 'add()', '', 'link') + '</div><div class="space"></div><div class="row"><a class="source" target="_blank" rel="noopener noreferrer" href="https://www.google.com/search?q=' + encodeURIComponent('site:instagram.com/reel/ ' + (p.effective || p.query)) + '">Искать Reels в Google ↗</a><a class="source" target="_blank" rel="noopener noreferrer" href="https://www.youtube.com/results?search_query=' + encodeURIComponent((p.effective || p.query) + ' shorts') + '">Искать в YouTube ↗</a></div></div>') + (rows.length > limit ? '<div class="space"></div>' + btn('Показать ещё', 'limit+=15;cards()') : '') + '<div class="space"></div><div class="row">' + btn('Идея без референса', 'draft()', 'ghost', 'plus') + (p.hidden.length ? btn('Вернуть скрытые (' + p.hidden.length + ')', "api(\'restore\')", 'ghost') : '') + '</div>';
}
