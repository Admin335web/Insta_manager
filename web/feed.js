function sourcesForList() {
    const sources=new Set(scopedClips().map(v=>v.source));
    const instagram=sources.has('Instagram') || !p.research?.time;
    sources.delete('Instagram');
    return ['Все',...(instagram?['Instagram']:[]),...sources];
}

function options() {
    let names = sourcesForList();
    return names.map((k, i)=>btn(k, 'setFilter(' + i + ')', k === filter ? 'chosen' : '')).join('');
}

function setFilter(i) {
    filter = sourcesForList()[i];
    limit = 15;
    $('.tags').innerHTML = options();
    cards();
}

let originFilter = "", topClipsOnly = false;
function originSwitch() {
    const groups = [["", "Все записи"], ["network", "Из сети"], ["manual", "Вручную"], ["archive", "Архив"]];
    return '<select aria-label="Происхождение" id="originFilter" onchange="originFilter=this.value;limit=15;cards()">' +
        groups.map(([key, name])=>{
            const total = scopedClips().filter(v=>(!key || v.origin === key) && !p.hidden.includes(v.url)).length;
            return '<option value="' + key + '" ' + (key === originFilter ? 'selected' : '') + '>' +
                name + ' · ' + total + '</option>';
        }).join('') + '</select>';
}

let evidenceFilter='cover';
function setEvidence(value) {
    evidenceFilter=value;
    filter='Все';
    originFilter=term='';
    topClipsOnly=false;
    limit=15;
    feed();
}

function scopedClips() {
    return discoveryEnabled() && p.discovery && p.research?.time ? topicRows(evidenceFilter) : p.videos;
}

function evidenceTabs() {
    if (!p.discovery || !p.research?.time) return '';
    const types=[['cover','Обложка и текст'],['caption','Только текст'],['other','Прочее']];
    const notes={
        cover:'Тема видна на обложке и подтверждается текстом публикации. Видео целиком не просматривалось.',
        caption:'Обложка недоступна. Эти ролики отобраны по описанию и не участвуют в рейтинге и сценариях.',
        other:'Здесь ручные ссылки, архив и записи без новой проверки. Они не участвуют в подборке по теме.'
    };
    return `<div class="evidence-selector" role="group" aria-label="Как подтверждена тема">
        ${types.map(([key,name])=>`<button type="button" aria-pressed="${evidenceFilter===key}" onclick="setEvidence('${key}')">${name} <span>${topicRows(key).length}</span></button>`).join('')}
    </div><p class="evidence-note">${notes[evidenceFilter]}</p>`;
}

async function offTopic(i) {
    const v=p.videos[i];
    if (v && await api('hide',{url:v.url,reason:'Не по теме'})) toast('Скрыли ролик. Вернуть его можно внизу списка.');
}

function proofLine(v) {
    if (!v.proof || evidenceFilter==='other') return '';
    return `<span class="proof-copy">${v.proof.visual?`<b>На обложке</b> ${esc(v.proof.visual)}`:esc(v.proof.subject)}</span>
        <span class="proof-text">«${esc(v.proof.quote)}»</span>`;
}

function feed() {
    let msg = state.warning || (state.offline ? 'Автономный режим · поиск отключён' : busy() ? 'Ищем новые видео…' : !p.last ? p.auto ? 'Запускаем поиск…' : 'Автопоиск выключен' : p.log?.some((x)=>typeof x[1] === 'number') ? 'Поиск ' + time(p.last) + ' · новых ' + p.added : 'Источники не ответили · показаны сохранённые материалы');
    if (discoveryEnabled()) return feedWorkspace(msg);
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
    const scope = new Set(scopedClips());
    const visible = p.videos.map((v, i)=>({
            ...v,
            i
        })).filter((v)=>scope.has(p.videos[v.i]) && !p.hidden.includes(v.url) && !p.saved[v.url]);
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
    show('План на неделю', '<p>До пяти идей для проекта «' + esc(p.name) + '». План учитывает выбранный список роликов. Сначала идут найденные и добавленные видео, затем примеры из архива. Сохранённые и скрытые ролики исключены.</p>' + (chosen.length ? chosen.map((v)=>'<div class="listrow"><div><h3>' + esc(ideaFor(v, 0).title) + '</h3><p>' + esc(ideaFor(v, 0).hook) + '</p><small>' + esc(v.source + ' · ' + v.author + ' · ' + (v.origin === 'archive' ? 'Архив' : date(v.date))) + '</small></div>' + btn('Сценарий', 'openIdea(' + v.i + ')', 'action') + '</div>').join('') : '<p class="notice">Пока нет новых примеров. Можно начать со своей темы.</p>') + '<div class="space"></div>' + btn('Сценарий по теме', 'draft()', '', 'pen'));
}

function cards() {
    const scope = new Set(scopedClips());
    let rows = p.videos.map((v, i)=>({
            ...v,
            i
        })).filter((v)=>scope.has(p.videos[v.i]) && !p.hidden.includes(v.url) && (!originFilter || v.origin === originFilter) && (filter === 'Все' || v.source === filter) && [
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
    if (discoveryEnabled()) {
        const excluded=new Set(p.discovery?.excluded||[]);
        rows=rows.filter(v=>v.source!=='Instagram'||v.origin==='manual'||!excluded.has(authorName(v)));
        if(sort==='default' && p.research?.urls) {
            const latest=new Set(p.research.urls);
            rows.sort((a,b)=>Number(latest.has(b.url))-Number(latest.has(a.url)));
        }
        return renderVideoList(rows);
    }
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

// Live results keep source and performance separate from the suggested script.
function feedWorkspace(msg) {
    if (p.blank && !p.videos.length && !p.handles?.length && !p.hidden.length) {
        app.innerHTML=heading('Ролики','',btn('Добавить ссылку','add()','','link')) +
           panelStart('О чём хотите снять ролик?','Введите тему, чтобы собрать подборку, или добавьте ссылку вручную.',
             btn('Найти аккаунты','newTopic()','primary','search')+btn('Импорт CSV','csvDialog()'));
        return;
    }
    const hasVideos = p.videos.some(v=>!p.hidden.includes(v.url));
    if (!sourcesForList().includes(filter)) filter='Все';
    const query = encodeURIComponent('site:instagram.com/reel/ '+(p.effective||p.query));
    const search = researchAction() || `<button type="button" class="primary" onclick="refresh()" ${busy()?'disabled':''}>
        ${icon('search')}${busy()?'Ищем ролики…':'Искать ролики'}</button>`;
    const header = heading('Ролики','',btn('Добавить ссылку','add()','','link')+search);
    const status = researchStatus() + (busy()||(!p.research && p.last)?`<p class="note feed-notice" role="status">${esc(msg)}</p>`:'') + (evidenceFilter==='cover'?performanceView():'');
    const helpers=`<div class="feed-tools">
        ${canResearch()&&!videoJob()?btn('Обновить источники','refresh()','ghost','history'):''}
        <a class="source" target="_blank" rel="noopener noreferrer" href="https://www.google.com/search?q=${query}">Reels в Google${icon('out')}</a>
        <a class="source" target="_blank" rel="noopener noreferrer" href="https://www.youtube.com/results?search_query=${encodeURIComponent((p.effective||p.query)+' shorts')}">Shorts в YouTube${icon('out')}</a>
        ${btn('Импорт CSV','csvDialog()','ghost','down')}
        ${p.hidden.length?btn('Вернуть скрытые ('+p.hidden.length+')',"api('restore')",'ghost'):''}
    </div>`;
    if (!hasVideos) {
        const accountList=p.handles||[];
        const text=canResearch()?'Поиск проверяет публичные ролики по теме и выбранным авторам. При закрытых счётчиках рейтинг может быть неполным.':state.instagram ?
          'При поиске проверим доступные публикации выбранных аккаунтов и открытые источники.' :
          'Поиск проверяет открытые источники. Для автоматического сбора Reels из профилей нужен доступ к Meta.';
        app.innerHTML = header + status + `<section class="feed-lead">
            ${videoJob()||p.research?.time?'':`
            <h2>${busy()?'Проверяем источники':p.last?'Новых роликов не найдено':'В подборке пока нет роликов'}</h2>
            <p>${text}</p>`}
            ${helpers}
          </section>
          ${accountList.length ? `<section class="reel-origins">
            <div class="origin-title"><h2>Reels в Instagram</h2>${btn('Изменить список',p.discovery?"go('discover')":"go('settings')",'ghost','pen')}</div>
            ${accountList.map(handle=>{
                const row=p.discovery?.profiles.find(r=>r.username===handle) || {name:handle,username:handle};
                return `<a class="reel-account" href="https://www.instagram.com/${encodeURIComponent(handle)}/reels/" target="_blank" rel="noreferrer noopener">
                    ${profileArt(row)}
                    <span><b>@${esc(handle)}</b>${row.name!==handle?`<small>${esc(row.name)}</small>`:''}</span>
                    <span class="visit-reels">Открыть Reels ${icon('out')}</span></a>`;
            }).join('')}</section>`:btn('Выбрать аккаунты',"go('discover')",'action','people')}
          <div class="feed-foot">${btn('Идея без ролика','draft()','ghost','pen')}${btn('Настроить источники',"go('settings')",'ghost','tune')}</div>`;
        return;
    }
    app.innerHTML = header + status + evidenceTabs() + `<div class="feed-filters">
        <div class="tags">${options()}</div>
        <div class="line">
          <div class="search">${icon('search')}<input type="search" aria-label="Поиск по ленте" placeholder="Поиск ролика" value="${esc(term)}" oninput="term=this.value;limit=15;cards()"></div>
          ${originSwitch()}
          <select aria-label="Сортировка" id="sort" onchange="sort=this.value;limit=15;cards()">
            <option value="default">Подборка</option><option value="recent">Сначала новые</option>
            <option value="growth">По приросту в час</option><option value="top">По просмотрам</option>
            <option value="reaction">По лайкам</option>
          </select>
        </div></div><section id="cards"></section>
        <div class="feed-foot">${btn('План на неделю','planWeek()','action','grid')}${btn('Идея без ролика','draft()','ghost','pen')}</div>
        ${helpers}
        <p class="note">${state.instagram?'Просмотры и реакции доступны не для всех публикаций.':'Открытый поиск показывает доступные публикации. Полный список роликов автора может быть недоступен.'}
         Сравнение с обычным уровнем автора доступно при наличии статистики ещё по 10 его роликам.</p>`;
    $('#sort').value=sort;
    cards();
}

function panelStart(title, description, buttons) {
    return `<div class="project-start"><h2>${esc(title)}</h2><p>${esc(description)}</p>
        <div class="row">${buttons}</div></div>`;
}

function renderVideoList(rows) {
    const strong = rows.map(v=>({v,perf:signal(v)})).filter(x=>x.perf.outlier)
        .sort((a,b)=>b.perf.ratio-a.perf.ratio);
    if (topClipsOnly && !strong.length) topClipsOnly=false;
    const switches=strong.length?`<div class="clip-tabs">
        <button type="button" aria-pressed="${!topClipsOnly}" onclick="topClipsOnly=false;limit=15;cards()">Все ролики <span>${rows.length}</span></button>
        <button type="button" aria-pressed="${topClipsOnly}" onclick="topClipsOnly=true;limit=15;cards()">${icon('rise')}Выше нормы <span>${strong.length}</span></button>
    </div>`:'';
    if (topClipsOnly) {
        // The default order highlights the greatest lift. Respect any explicit sort.
        rows=sort==='default'?strong.map(x=>x.v):rows.filter(v=>signal(v).outlier);
    }
    const lead=sort==='growth'?'<p class="note">Сравниваем два замера с интервалом от 4 до 48 часов. Ролики без пары замеров идут в конце списка.</p>':'';
    const content=rows.slice(0,limit).map(v=>{
        const id=v.url.match(/youtube\.com\/watch\?v=([\w-]{11})/);
        const saved=p.saved[v.url];
        const write=v.proof && state.searchConnected && !saved && !videoPlan(v);
        const picture=id?`<img loading="lazy" alt="" referrerpolicy="no-referrer" src="https://i.ytimg.com/vi/${id[1]}/hqdefault.jpg" onload="if(this.naturalWidth>150)this.style.opacity=1">`:'';
        const perf=signal(v);
        const higher=perf.outlier ? `<strong class="outperform" title="${esc(perf.text)}">${perf.ratio.toLocaleString('ru-RU',{maximumFractionDigits:1})}× к норме</strong>`:'';
        let metrics=`<span title="Просмотры">${icon('eye')}${nf(v.views)}</span>`;
        if (v.likes!=null) metrics+=`<span title="Лайки">${icon('heart')}${filmCount(v,'likes')}</span>`;
        if (v.comments!=null) metrics+=`<span title="Комментарии">Комм. ${filmCount(v,'comments')}</span>`;
        const provenance = v.origin==='manual'?'Вручную':v.origin==='archive'?'Архив':v.provider==='reel'?'Reel':v.provider==='shorts'?'Shorts':v.provider==='youtube'?'Видео':'Из сети';
        const caption=[v.source, v.author, v.date?date(v.date):'',provenance].filter(Boolean).join(' · ');
        return `<article class="clip-row">
            <a class="video-info" target="_blank" rel="noopener noreferrer" href="${esc(v.url)}">
                <span class="clip-thumb ${picture?'has-thumbnail':''}">${icon('reels')}${picture}</span>
                <span class="clip-title"><small>${esc(caption)}</small>
                <strong>${esc(v.title||v.url)} ${icon('out')}</strong>
                ${proofLine(v)}
                <span class="clip-metrics">${metrics}${higher}${esc(growth(v)?.text||'')}</span></span>
            </a><div class="clip-actions">${v.proof?btn('Не по теме','offTopic('+v.i+')','ghost reject'):''}
            ${btn(write?'Написать сценарий':'Сценарий','openIdea('+v.i+')','','pen')}
            ${write?'':btn('', 'pin('+v.i+')','ghost '+(saved?'pinned':''),'save',saved?'Открыть сохранённое':'Сохранить идею')}</div></article>`;
    }).join('');
    const none=p.research?.time && !scopedClips().length;
    const captionOnly=none && evidenceFilter==='cover' && topicRows('caption').length;
    const empty=none?panelStart('Здесь пока нет роликов',captionOnly?'Нашли описания по теме. Проверьте сами, что в кадре.':'Можно перейти к идеям или выбрать другой список.',
        captionOnly?btn('Показать по тексту',"setEvidence('caption')"):btn('К идеям',"go('ideas')")):
        panelStart('Совпадений нет','Попробуйте выбрать другую площадку или очистить фильтры.',btn('Сбросить фильтры','setEvidence(evidenceFilter)'));
    $('#cards').innerHTML=switches+lead+(content || empty) +
        (rows.length>limit?btn('Показать ещё','limit+=15;cards()','load-clips','plus'):'');
}
