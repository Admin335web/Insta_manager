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
    if (e.target === dialog) dialog.close();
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
        const selected = prev && ![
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
    originFilter = '';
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
    if (rendering) return;
    editing = '';
    tab = 'feed';
    term = '';
    filter = 'Все';
    sort = 'default';
    limit = 15;
    await api('select', {
        id
    });
}

function draw() {
    $('#head').innerHTML = '<div class="logo"><i>' + icon('logo') + '</i>Инстаграмолог</div><nav class="tabs">' + [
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
    if (tab === 'feed') feed();
    if (tab === 'ideas') savedView();
    if (tab === 'settings') settings();
    if (tab === 'studio') studio();
}

function heading(t, sub, buttons = '') {
    return '<div class="row title"><div><div class="cap">' + esc(p.name) + '</div><h1>' + t + '</h1><p>' + esc(sub) + '</p></div><div class="row">' + buttons + '</div></div>';
}

function project() {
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
    if (!dialog.open && tab === 'feed' && !rendering && ![
        'INPUT',
        'SELECT'
    ].includes(document.activeElement.tagName)) api();
}, 3500);
