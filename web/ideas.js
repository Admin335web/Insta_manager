function mechanic(v) {
    if (v.format) return v.format;
    let x = (v.title + ' ' + v.note).toLowerCase();
    return /timelapse|time.lapse|ускор/.test(x) ? 'таймлапс' : /makeover|transform|before|after|renovat|remodel|передел|до и после/.test(x) ? 'до и после' : /tips|mistake|error|ошиб|правил|совет/.test(x) ? 'разбор' : /comparison|test|versus|\bvs\b|сравн/.test(x) ? 'сравнение' : /tour|walk|экскурс/.test(x) ? 'маршрут' : 'процесс';
}

function ideaFor(v, n) {
    if (!n && discoveryEnabled() && videoPlan(v)) return planScript(videoPlan(v));
    if (!n && discoveryEnabled() && state.searchConnected && v.proof) {
        return {title:v.title, hook:'', shots:['','','',''], caption:'', stage:'Идея'};
    }
    let word = p.topic.split(/[,;·]/)[0].slice(0, 55), what = v.title || word, q = mechanic(v);
    let opts = [
        [
            'Из чего складывается результат',
            'Что вы замечаете первым?',
            'Покажите на секунду готовый результат и сразу вернитесь к началу',
            'Снимите руки в момент первого действия, оставив живой звук',
            'Повторите действие крупно, выделите одну деталь',
            'Покажите целиком то, с чего начинался ролик'
        ],
        [
            'Один кадр до и после',
            'Сколько изменений заметите?',
            'Зафиксируйте камеру и снимите исходный вид',
            'Закройте объектив рукой в момент изменения',
            'Повторите движение, открывая готовый результат',
            'Чередуйте два состояния с одной точки без смены масштаба'
        ],
        [
            'Два способа в одном кадре',
            'Какой из двух вариантов вы бы выбрали?',
            'Поставьте два варианта рядом и подпишите А и Б',
            'Снимите первый способ ровно три секунды',
            'С той же точки снимите второй способ, сохранив свет',
            'Покажите разницу на одном понятном примере'
        ],
        [
            'За 20 секунд до финала',
            'Что происходит за кадром?',
            'Покажите пустое рабочее место и время начала',
            'Снимите первый этап с неподвижной точки',
            'Ускорьте середину, оставив три заметных изменения',
            'Верните обычную скорость для последнего движения'
        ],
        [
            'Что проверить перед началом',
            'Угадаете, какую мелочь легко упустить?',
            'Покажите результат, в котором есть один заметный недочёт',
            'Крупным планом укажите на причину',
            'Исправьте её в кадре одним движением',
            'Покажите оба варианта и назовите конкретное отличие'
        ],
        [
            'Глазами гостя',
            'Что вы увидите в первые пять секунд?',
            'Открыть дверь и показать первое впечатление с уровня глаз',
            'Перевести взгляд на деталь, которую обычно не замечают',
            'Показать, как человек пользуется пространством',
            'Повторить первый кадр с другого конца помещения'
        ]
    ];
    let i = {
        'процесс': 0,
        'до и после': 1,
        'сравнение': 2,
        'тест': 2,
        'таймлапс': 3,
        'разбор': 4,
        'маршрут': 5
    }[q] || 0;
    let parts = opts[(i + n) % opts.length], original = !n && v.shots;
    let title = original ? v.idea : word + ' · ' + parts[0], hook = original ? v.hook : parts[1], shots = original ? [
        ...v.shots
    ] : parts.slice(2);
    if (!original) {
        if (!v.free && v.title && v.title !== word) shots[3] += '. Свяжите финал с темой «' + what.slice(0, 55) + '»';
        shots[0] = word + '. ' + shots[0];
        if (p.filming) shots[2] += '. ' + p.filming;
    }
    return {
        title,
        hook,
        shots,
        caption: title + '. ' + hook,
        stage: 'Идея'
    };
}
const explain = {
    'до и после': 'Одинаковый ракурс помогает сравнить результат без длинных пояснений.',
    'процесс': 'Крупное движение рук даёт зрителю повод дождаться готового предмета.',
    'тест': 'Один меняющийся параметр упрощает сравнение.',
    'сравнение': 'Вопрос с двумя вариантами даёт зрителю простой повод поделиться выбором.',
    'таймлапс': 'Когда долгий процесс сжат до нескольких секунд, зритель сразу замечает изменения.',
    'маршрут': 'Путь от первого лица помогает примерить ситуацию на себя.',
    'обратный отсчёт': 'Дедлайн в начале создаёт вопрос, успеют ли герои.',
    'разбор': 'Показ конкретной ошибки может побудить сохранить ролик перед своей попыткой.'
};
const timings = [
    '0–2 с',
    '2–7 с',
    '7–14 с',
    '14–20 с'
];

function draft() {
    openIdea(-1);
}
let cur, script, variant, hooks;

function openIdea(i) {
    let v = i < 0 ? {
        free: true,
        title: p.topic,
        url: 'idea:' + p.id + ':' + Date.now(),
        format: 'процесс'
    } : p.videos[i];
    editIdea(v);
}

function editIdea(v) {
    cur = v;
    variant = 0;
    script = structuredClone(p.saved[v.url] || ideaFor(v, 0));
    renderIdea();
}

function renderIdea() {
    if (discoveryEnabled() && (state.searchConnected || script.directions || script.board)) return renderStoryboard();
    let v = cur, k = mechanic(v);
    hooks = [
        script.hook,
        script.title + ' — с чего всё началось?',
        'Посмотрите, что изменится к последней секунде.'
    ];
    let body = v.free ? '<p>Самостоятельная идея по теме. Без исходного ролика и статистики.</p>' : '<div class="meta">' + esc(v.source) + ' · ' + esc(v.author) + ' · ' + date(v.date) + '</div><div class="note">' + esc(v.title) + '</div><a class="source" target="_blank" rel="noopener noreferrer" href="' + esc(v.url) + '">Открыть оригинал</a>' + (v.via ? ' &nbsp; <a class="source" target="_blank" rel="noopener noreferrer" href="' + esc(v.via) + '">Источник ссылки</a>' : '') + '<div class="stats">' + [
        [
            "Просмотры",
            v.views
        ],
        [
            "Лайки",
            v.likes
        ],
        [
            "Комментарии",
            v.comments
        ]
    ].map(([t, n])=>'<div><small>' + t + '</small><b>' + nf(n) + '</b></div>').join('') + '</div><p class="note">' + esc(v.note || 'Основа идеи — заголовок и тема. Кадры и звук оригинала не проверены.') + ' ' + (v.origin === 'archive' ? 'Архивная выдача от 13.12.2026.' : v.origin === 'network' ? 'Получено ' + time(v.updated) + '.' : 'Данные внесены вручную.') + ' Прочерк означает, что показатель неизвестен.</p>';
    body += '<div class="notice"><b>Гипотеза для проверки</b><br>' + esc(explain[k] || explain['процесс']) + ' ' + (v.free ? '' : esc(summary(v))) + '</div><label>Идея<input id="sTitle" maxlength="160" value="' + esc(script.title) + '"></label><h3>Начало ролика</h3>' + hooks.map((h, i)=>btn(h, 'setHook(' + i + ')', 'choice ' + (!i ? 'chosen' : ''))).join('') + '<label>Текст на экране<input id="sHook" maxlength="500" value="' + esc(script.hook) + '"></label><h3>План съёмки · 20 секунд</h3>' + script.shots.map((t, i)=>'<div class="step"><small>' + timings[i] + '</small><textarea maxlength="500" aria-label="Кадр ' + (i + 1) + '" id="shot' + i + '">' + esc(t) + '</textarea></div>').join('') + '<p class="note">Звук — запишите 5 секунд фона на месте. Сохраните естественный звук действия в середине, в финале сделайте короткую паузу.</p><label>Подпись<textarea id="sCaption" maxlength="2200">' + esc(script.caption) + '</textarea></label><div class="row">' + btn('Другой сюжет', 'redo()', '', 'pen') + btn('Скачать план', 'downloadPlan()') + (!v.free && !p.saved[v.url] ? btn('Пропустить', 'skip()', 'ghost') : '') + '</div><div class="cut"></div><div class="end">' + btn('К монтажу', 'commit(true)') + btn(p.saved[v.url] ? 'Сохранить правки' : 'Взять в работу', 'commit(false)', 'primary', 'save') + '</div>';
    show('Сценарий', body);
}

function setHook(i) {
    $('#sHook').value = hooks[i];
    $$('.choice').forEach((b, j)=>b.classList.toggle('chosen', i === j));
}

function readScript() {
    if ($('#story-editor') && discoveryEnabled() && dialog.querySelector('#story-editor')) return readStoryboard();
    return {
        title: field('sTitle'),
        hook: field('sHook'),
        shots: timings.map((_, i)=>field('shot' + i)),
        caption: field('sCaption'),
        stage: script.stage
    };
}

function redo() {
    variant = variant % 5 + 1;
    script = ideaFor(cur, variant);
    renderIdea();
}

function download(file, t, type = 'text/plain') {
    let a = document.createElement('a');
    let url = URL.createObjectURL(t instanceof Blob ? t : new Blob([
        t
    ], {
        type: type + ';charset=UTF-8'
    }));
    a.href = url;
    a.download = file;
    a.click();
    setTimeout(()=>URL.revokeObjectURL(url), 40000);
}

function downloadPlan() {
    let s = readScript();
    download('Сценарий.txt', [
        p.name,
        s.title,
        cur.free ? 'Идея по теме' : cur.url,
        s.hook,
        ...s.shots.map((v, i)=>timings[i] + '   ' + v),
        'Обложка — ' + s.title,
        'Подпись — ' + s.caption,
        'Звук — фон площадки, детали действия, короткая пауза в конце.'
    ].join('\r\n\r\n'));
}

async function skip() {
    let reason = prompt('Почему пропускаем? Можно оставить пустым.', '');
    if (reason === null) return;
    if (await api('hide', {
        url: cur.url,
        reason: reason.trim().slice(0, 140)
    })) {
        dialog.close();
        toast('Ролик скрыт в этом проекте');
    }
}

async function commit(edit) {
    let s = readScript();
    if (!s.title || !s.hook || s.shots.some((x)=>!x)) return toast('Заполните название, начало и четыре сцены');
    if (await api('save', {
        url: cur.url,
        script: s
    }, false)) {
        dialog.close();
        if (edit) {
            editing = cur.url;
            go('studio');
        } else {
            draw();
            toast('Сохранено в разделе «Идеи»');
        }
    }
}

async function pin(i) {
    let v = p.videos[i];
    if (p.saved[v.url] || (v.proof && state.searchConnected && !videoPlan(v))) return editIdea(v);
    if (await api('save', {
        url: v.url,
        script: ideaFor(v, 0)
    })) toast('Идея сохранена');
}
const saved = ()=>Object.entries(p.saved).sort((a, b)=>b[1].time - a[1].time);

function savedView() {
    let rows = saved();
    if (discoveryEnabled() && (state.searchConnected || p.research)) return proposalsView(rows);
    if (discoveryEnabled() && !rows.length) {
        const text=p.blank&&!p.videos.length?'Начните с поиска авторов по своей теме. В этой вкладке будут храниться заметки и сценарии.':
            'Сохраните ролик кнопкой с закладкой или напишите собственный сценарий по теме проекта.';
        const action=p.blank&&!p.videos.length?btn('Найти аккаунты','newTopic()','primary','search'):
            btn('Выбрать ролик',"go('feed')",'primary','reels')+btn('Новая идея','draft()','','plus');
        app.innerHTML=heading('Идеи','')+panelStart('Пока нет сохранённых идей',text,action);
        return;
    }
    app.innerHTML = heading('Идеи в работе', rows.length ? 'Сохранено сценариев · ' + rows.length : 'Здесь будут ваши сценарии', btn('Новая идея', 'draft()', 'primary', 'plus')) + (rows.length ? '<div class="panel">' + rows.map(([url, s], i)=>'<div class="listrow"><div><h3>' + esc(s.title) + '</h3><p>' + esc(s.hook) + '</p><small>' + time(s.time) + '</small></div><div class="row">' + btn('Изменить', 'manage(' + i + ',0)', '', 'pen') + btn('Монтаж', 'manage(' + i + ',1)', 'action', 'film') + btn('', 'manage(' + i + ',2)', 'ghost', 'close', 'Убрать из сохранённых') + '</div></div>').join('') + '</div>' : '<div class="empty"><h2>Выберите ролик в обзоре</h2><p>Нажмите на закладку в углу обложки или откройте сценарий и выберите «Взять в работу».</p>' + btn('Открыть обзор', "go(\'feed\')") + '</div>');
}

function manage(i, op) {
    let [url, s] = saved()[i];
    if (op === 0) return editIdea(p.videos.find((v)=>v.url === url) || {
        free: true,
        title: s.title,
        url
    });
    if (op === 1) {
        editing = url;
        go('studio');
        return;
    }
    if (confirm('Убрать сценарий из сохранённых?')) api('remove', {
        url
    });
}
