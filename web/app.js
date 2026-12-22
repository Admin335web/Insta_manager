const $ = (s)=>document.querySelector(s), $$ = (s)=>[
        ...document.querySelectorAll(s)
    ], dialog = $('#modal'), app = $('#app');
const esc = (x)=>String(x ?? '').replace(/[<>"'&]/g, (z)=>({
            '<': '&lt;',
            '>': '&gt;',
            '"': '&quot;',
            "'": '&#39;',
            '&': '&amp;'
        })[z]);
const paths = {
    rise: 'M3 17l6-6 4 4 8-9m-6 0h6v6',
    list: 'M8 6h13M8 12h13M8 18h13M3 6h.25M3 12h.25M3 18h.25',
    layers: 'M3 7l9-5 9 5-9 5zM3 12l9 5 9-5M3 17l9 5 9-5',
    camera: 'M8 3H16Q21 3 21 8V16Q21 21 16 21H8Q3 21 3 16V8Q3 3 8 3M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0M17.2 6.8h.15',
    controls: 'M2 6h4m4 0h12M2 18h12m4 0h4M5 6a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0M14 18a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0',
    previous: 'M15 5l-7 7 7 7',
    next: 'M9 5l7 7-7 7',
    expand: 'M9 3H3v6M15 3h6v6M3 15v6h6m6 0h6v-6',
    pin: 'M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 0 1 16 0ZM15 10a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
    history: 'M3 5v5h5M3.4 10a9 9 0 1 1 .8 6M12 7v5l3 2',
    globe: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M2 12h20M12 2c5.5 5 5.5 15 0 20-5.5-5-5.5-15 0-20',
    people: 'M13 7.5a4 4 0 1 1-8 0 4 4 0 0 1 8 0M2 20v-1c0-3 2.8-5 7-5s7 2 7 5v1M16 4a3.6 3.6 0 0 1 0 7m2 4c2.3.5 4 2.1 4 4v1',
    reels: 'M7 3h10a4 4 0 0 1 4 4v10a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V7a4 4 0 0 1 4-4M3 9h18M8 3l3 6m3-6 3 6m-7 3 5 2.75-5 2.75Z',
    idea: 'M9 17c0-4-4-4-4-8a7 7 0 1 1 14 0c0 4-4 4-4 8zM10 21h4m-2-4v-6l-2-2m2 2 2-2',
    arrow: 'M4 12h16m-6-6 6 6-6 6',
    insert: 'M19 19 5 5M5 16V5h11',
    up: 'M12 20V4M6 10l6-6 6 6',
    order: 'M5 6h14M5 11h9M5 16h6',
    website: 'M11 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-6m-9 1L21 3m-7 0h7v7',

    out: 'M7 17L18 6M7 6H18V17',
    down: 'M12 3V16M6 10L12 16L18 10M4 17V21H20V17',
    logo: 'M4 20V12M10 20V6M16 20V10M22 20V3',
    grid: 'M3 3h7v7H3z M14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
    save: 'M6 3H18V21L12 17L6 21Z',
    play: 'M6 4L20 12L6 20Z',
    plus: 'M4 12H20M12 4V20',
    search: 'M18 10.5A7.5 7.5 0 1 1 3 10.5A7.5 7.5 0 1 1 18 10.5M16 16L21 21',
    close: 'M5 5L19 19M19 5L5 19',
    film: 'M3 5H21V19H3Z M7 5V19M17 5V19M3 10H7M3 14H7M17 10H21M17 14H21',
    tune: 'M4 7H9M13 7H20M4 17H13M17 17H20 M9 5H13V9H9Z M13 15H17V19H13Z',
    eye: 'M2 12Q12 -3 22 12Q12 27 2 12ZM15 12A3 3 0 1 1 9 12A3 3 0 1 1 15 12',
    check: 'M4 12L10 18L20 6',
    pen: 'M4 16L16 4L20 8L8 20H4Z M13 7L17 11',
    heart: 'M12 21L3 12C-2 5 7 0 12 7C17 0 26 5 21 12Z',
    link: 'M10 14L14 10 M8 10L6 10A5 5 0 0 0 6 20L10 20Q14 20 14 16 M10 8Q10 4 14 4H18A5 5 0 0 1 18 14H16'
};

function icon(k) {
    return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + paths[k] + '"/></svg>';
}

function btn(label, fn, cl = '', ic = '', tip = '') {
    return '<button type="button" class="' + cl + '" onclick="' + fn + '" ' + (tip ? 'title="' + tip + '" aria-label="' + tip + '"' : '') + '>' + (ic ? icon(ic) : '') + esc(label) + '</button>';
}
let requestId = 0;
let state, p, tab = 'feed', filter = 'Все', sort = 'default', term = '', toastTimer, limit = 15, rendering = false;

function toast(t) {
    clearTimeout(toastTimer);
    let a = $('#snack');
    if (dialog.open) dialog.appendChild(a);
    else document.body.appendChild(a);
    a.textContent = t;
    a.hidden = false;
    toastTimer = setTimeout(()=>a.hidden = true, 3400);
}

function show(t, b) {
    if (dialog.contains($('#snack'))) document.body.appendChild($('#snack'));
    dialog.innerHTML = '<div class="dlg"><div class="bar"><h2 id="dialogTitle">' + esc(t) + '</h2>' + btn('', 'dialog.close()', 'square ghost', 'close', 'Закрыть') + '</div>' + b + '</div>';
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
}
dialog.onclick = (e)=>{
    if (e.target === dialog && !dialog.querySelector('#story-editor fieldset:disabled')) dialog.close();
};
dialog.onkeydown = (e)=>{
    if (!dialog.open || !dialog.querySelector('.profile-detail') || e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.key==='ArrowLeft' || e.key==='ArrowRight') {
        e.preventDefault();
        stepProfile(e.key==='ArrowRight'?1:-1);
    }
};
dialog.onclose = ()=>{
    if (dialog.contains($('#snack'))) document.body.appendChild($('#snack'));
};
const nf = (x)=>x == null ? '—' : Number(x).toLocaleString('ru-RU'), date = (x)=>!x ? 'Дата неизвестна' : new Date(x).toLocaleDateString('ru-RU', {
        day: 'numeric',
        month: 'short',
        year: 'numeric'
    }), time = (x)=>!x ? 'Ещё не запускался' : new Date(x).toLocaleString('ru-RU', {
        day: 'numeric',
        month: 'short',
        hour: '2-digit',
        minute: '2-digit'
    });
const busy = ()=>state.pending.includes(p.id);

async function api(action = 'data', body = {}, redraw = true) {
    const current = ++requestId;
    try {
        let a;
        if (STANDALONE) {
            a = localOperation(action, body);
        } else {
            let r = await fetch('/' + action, action === 'data' ? {
                cache: 'no-store'
            } : {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-Local': 'studio'
                },
                body: JSON.stringify({
                    id: p?.id,
                    ...body
                })
            });
            a = await r.json();
            if (!r.ok) {
                toast(a.error || 'Ошибка запроса');
                return false;
            }
        }
        if (current !== requestId && action === 'data') return false;
        let prev = p?.id, was = p && busy(), last = p?.last;
        state = a;
        if (!prev && discoveryEnabled()) tab = 'discover';
        const selected = prev && ![
            'discover',
            'create',
            'select'
        ].includes(action) ? prev : a.selected;
        p = a.projects.find((x)=>x.id === selected) || a.projects[0];
        if (redraw && (!prev || action !== 'data' || (prev !== p.id || was !== busy() || p.last !== last) && tab === 'feed')) draw();
        return true;
    } catch (e) {
        if (!p) app.innerHTML = '<div class="empty"><h2>Не удалось открыть проекты</h2><p>Проверьте запуск локального приложения и обновите страницу.</p>' + btn('Повторить', 'location.reload()') + '</div>';
        toast(STANDALONE ? e.message : 'Запустите START.cmd ещё раз.');
        return false;
    }
}

function go(n) {
    if (discoveryEnabled() && n !== 'discover' && newLookup && !p.blank) {
        newLookup = false;
        resetLookup();
    }
    originFilter = '';
    evidenceFilter = 'cover';
    topClipsOnly = false;
    if (rendering) return toast('Сначала завершите сборку видео');
    tab = n;
    filter = 'Все';
    term = '';
    limit = 15;
    draw();
    scrollTo(0, 0);
}

async function selectProject(id) {
    originFilter = '';
    evidenceFilter = 'cover';
    topClipsOnly = false;
    if (rendering) return;
    editing = '';
    newLookup = false;
    if (discoveryEnabled()) resetLookup();
    tab = discoveryEnabled() ? 'discover' : 'feed';
    term = '';
    filter = 'Все';
    sort = 'default';
    limit = 15;
    await api('select', {
        id
    });
    if (discoveryEnabled()) scrollTo(0, 0);
}

function draw() {
    $('#head').innerHTML = discoveryEnabled() ? accountNav() : '<div class="logo"><i>' + icon('logo') + '</i>Инстаграмолог</div><nav class="tabs">' + [
        [
            'feed',
            'Обзор',
            'grid'
        ],
        [
            'ideas',
            'Идеи',
            'save'
        ],
        [
            'studio',
            'Монтаж',
            'film'
        ],
        [
            'settings',
            'Источники',
            'tune'
        ]
    ].map(([k, t, i])=>btn(t, "go(\'" + k + "\')", tab === k ? 'on' : '', i)).join('') + '</nav><div class="project"><select aria-label="Проект" onchange="selectProject(this.value)" ' + (rendering ? 'disabled' : '') + '>' + state.projects.map((x)=>'<option value="' + esc(x.id) + '" ' + (p.id === x.id ? 'selected' : '') + '>' + esc(x.name) + '</option>').join('') + '</select>' + btn('', 'project()', 'square', 'plus', 'Новый проект') + '</div>';
    if (tab !== 'studio') destroyStudio();
    document.body.classList?.toggle('finder-mode',!!discoveryEnabled());
    if (tab === 'discover') lookupPage();
    if (tab === 'feed') feed();
    if (tab === 'ideas') savedView();
    if (tab === 'settings') settings();
    if (discoveryEnabled() && state.searchJob) {
        displayPhase();
        pollLookup();
    }
    if (tab === 'studio') studio();
    if (STANDALONE && tab === 'feed' && app.insertAdjacentHTML) {
        app.insertAdjacentHTML('afterbegin','<p class="note" style="font-size:16px;margin-top:22px">Открыт автономный архив. Для поиска Instagram-аккаунтов по теме запустите <b>START.cmd</b> из папки приложения.</p>');
    }
}

function heading(t, sub, buttons = '') {
    if (discoveryEnabled()) {
        const context = p.blank ? '' : '<p>' + esc(p.name) + '</p>';
        return '<div class="row title"><div><h1>' + esc(t) + '</h1>' + context + '</div><div class="row">' + buttons + '</div></div>';
    }
    return '<div class="row title"><div><div class="cap">' + esc(p.name) + '</div><h1>' + t + '</h1><p>' + esc(sub) + '</p></div><div class="row">' + buttons + '</div></div>';
}

function project() {
    if (discoveryEnabled()) return newTopic();
    show('Новый проект', '<p>Для старта достаточно темы. Можно искать идеи без бренда и аккаунта.</p><label>Что вас интересует?<input id="newtopic" maxlength="90" placeholder="Например, керамика ручной работы"></label><label>Название проекта<input id="newname" maxlength="50" placeholder="Как тема, если оставить пустым"></label><label>Где искать примеры<input id="newquery" placeholder="Например, pottery studio Japan"></label><label>Рынок проекта<input id="newmarket" placeholder="Страна или аудитория"></label><label class="check"><input type="checkbox" id="newtr" checked>Переводить русский запрос на английский для поиска</label><p class="note">Открытым поисковым сервисам отправляется поисковая фраза или тема, если фраза не задана. Для перевода используется MyMemory. Личные данные не вводите.</p><div class="end">' + btn('Создать и найти', 'create()', 'primary', 'search') + '</div>');
    $('#newtopic').focus();
}
const field = (k)=>$('#' + k).value.trim();

async function create() {
    if (!field('newtopic')) return toast('Укажите тему поиска');
    let b = {};
    for (let k of [
        'name',
        'topic',
        'market',
        'query'
    ])b[k] = field("new" + k);
    b.translate = $('#newtr').checked;
    if (await api('create', b, false)) {
        dialog.close();
        go('feed');
        toast('Ищем открытые видео по вашей теме');
        setTimeout(()=>api(), 500);
    }
}

function add() {
    show('Добавить ролик', '<p class="note">Instagram, TikTok, YouTube, Vimeo, VK или Dailymotion. Все поля, кроме ссылки, можно пропустить.</p><label>Ссылка на публикацию<input id="url" type="url" placeholder="https://www.instagram.com/reel/…"></label><label>Что происходит в кадре<input id="title" placeholder="Например, смена света в лофте"></label><div class="split"><label>Автор<input id="author"></label><label>Дата<input type="date" id="date"></label></div><div class="row">' + [
        'views',
        'likes',
        'comments'
    ].map((k, i)=>'<label class="fill">' + [
            'Просмотры',
            'Лайки',
            'Комментарии'
        ][i] + '<input type="number" id="' + k + '" min="0"></label>').join('') + '</div><div class="end">' + btn('Импорт CSV', 'csvDialog()') + btn('К сценарию', 'insertVideo()', 'primary') + '</div>');
    $('#url').focus();
}

async function insertVideo() {
    let a = {};
    for (let k of [
        'url',
        'title',
        'author',
        'date',
        'views',
        'likes',
        'comments'
    ])a[k] = field(k);
    if (await api('add', a, false)) {
        dialog.close();
        go('feed');
        openIdea(0);
    }
}
api().then(()=>{
    if (STANDALONE) {
        localAuto();
        setInterval(localAuto, 60000);
    }
});
setInterval(()=>{
    if (!dialog.open && !state?.searchJob && tab === 'feed' && !rendering && ![
        'INPUT',
        'SELECT'
    ].includes(document.activeElement.tagName)) api();
}, 3500);
