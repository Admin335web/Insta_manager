const STANDALONE = document.documentElement.dataset.mode !== 'server';
const STORE = 'insta-studio:1';
let memory;

function initialData() {
    let projects = structuredClone(PROJECTS);
    return {
        selected: projects[0].id,
        projects,
        pending: []
    };
}

function persist() {
    try {
        localStorage.setItem(STORE, JSON.stringify({
            ...memory,
            pending: []
        }));
    } catch {
        toast('Браузер блокирует сохранение. Выгрузите данные проекта перед закрытием.');
    }
}

async function webdata(endpoint, params) {
    const control = new AbortController();
    let tm = setTimeout(()=>control.abort(), 11000);
    try {
        const r = await fetch(endpoint + '?' + new URLSearchParams(params), {
            signal: control.signal,
            referrerPolicy: 'no-referrer',
            credentials: 'omit'
        });
        if (!r.ok) throw Error('HTTP ' + r.status);
        return await r.json();
    } finally {
        clearTimeout(tm);
    }
}

function safeLink(x) {
    try {
        let u = new URL(x);
        return u.protocol === 'https:' && !u.username && !u.password && !u.port && u.hostname.includes('.') && u.href.length <= 1024 ? u.href : '';
    } catch {
        return '';
    }
}

function cleanNumber(v) {
    return v != null && v !== '' && Number.isFinite(+v) && +v >= 0 ? Math.floor(+v) : null;
}

function record(source, url, title, author, date, views, likes, comments) {
    if (!safeLink(url) || !title) return null;
    return {
        source,
        url: safeLink(url),
        title: String(title).slice(0, 170),
        author: String(author || 'Автор не указан').slice(0, 80),
        date: date && Number.isFinite(Date.parse(date)) ? new Date(date).toISOString().slice(0, 10) : null,
        views: cleanNumber(views),
        likes: cleanNumber(likes),
        comments: cleanNumber(comments),
        origin: 'network',
        updated: Date.now()
    };
}
const publicSources = {
    'Dailymotion': async (q)=>{
        let d, args = {
            search: q,
            limit: 25,
            sort: 'relevance',
            fields: 'id,title,owner.screenname,created_time,views_total,duration',
            family_filter: 'true'
        };
        try {
            d = await webdata('https://api.dailymotion.com/videos', args);
        } catch (e) {
            if (e.message !== 'HTTP 400') throw e;
            d = await webdata('https://api.dailymotion.com/videos', {
                ...args,
                fields: 'id,title,owner.screenname,created_time'
            });
        }
        return d.list.map((m)=>record('Dailymotion', 'https://www.dailymotion.com/video/' + encodeURIComponent(m.id), m.title, m['owner.screenname'], m.created_time ? new Date(m.created_time * 1000).toISOString() : null, m.views_total));
    },
    'PeerTube': async (q)=>{
        let r;
        try {
            r = await webdata('https://sepiasearch.org/api/v1/search/videos', {
                search: q,
                count: 20,
                nsfw: 'false'
            });
        } catch {
            r = await webdata('https://peertube.tv/api/v1/search/videos', {
                search: q,
                count: 20,
                nsfw: 'false'
            });
        }
        return r.data.filter((x)=>!x.nsfw && !x.isLive).map((x)=>record('PeerTube', x.url, x.name, x.channel?.displayName, x.publishedAt || x.originallyPublishedAt, x.views, x.likes, x.comments));
    },
    'Instagram · ссылки': async (q)=>{
        let r = await webdata('https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts', {
            q,
            domain: 'instagram.com',
            limit: 35,
            sort: 'latest'
        }), out = [];
        for (let x of r.posts){
            let links = [
                x.embed?.external?.uri,
                x.record?.text,
                ...(x.record?.facets || []).flatMap((f)=>(f.features || []).map((t)=>t.uri))
            ];
            for (let raw of links){
                let m = String(raw || '').match(/https?:\/\/(?:www\.)?instagram\.com\/(?:[A-Za-z0-9_.]+\/)?reel\/([\w-]{7,20})/);
                if (!m) continue;
                let v = record('Instagram', 'https://www.instagram.com/reel/' + m[1] + '/', x.record?.text?.replace(/https?:\/\/\S+/g, '').trim() || q, 'Ссылка из Bluesky');
                v.note = 'Подпись взята из открытого упоминания. Видео не проанализировано.';
                out.push(v);
                break;
            }
        }
        return out;
    }
};

async function publicRefresh(project) {
    if (memory.pending.includes(project.id)) return;
    memory.pending.push(project.id);
    let q = project.query, log = [];
    if (project.translate && /[а-яё]/i.test(q)) {
        try {
            let t = await webdata('https://api.mymemory.translated.net/get', {
                q,
                langpair: 'ru|en'
            });
            if (t.responseStatus == 200 && t.responseData.translatedText) q = t.responseData.translatedText.slice(0, 100);
        } catch {
            log.push([
                'Перевод',
                'Запрос на исходном языке'
            ]);
        }
    }
    const incoming = [];
    await Promise.all(Object.entries(publicSources).map(async ([name, fn])=>{
        try {
            let vs = (await fn(q)).filter(Boolean);
            log.push([
                name,
                vs.length
            ]);
            incoming.push(...vs);
        } catch (e) {
            log.push([
                name,
                e.message.startsWith('HTTP ') ? e.message : 'Нет ответа из браузера'
            ]);
        }
    }));
    const seen = new Map(project.videos.map((x)=>[
            x.url,
            x
        ])), before = seen.size;
    for (const v of incoming){
        const old = seen.get(v.url);
        if (old && old.origin !== 'network') continue;
        const dest = old || v;
        if (v.views != null) {
            let seq = (dest.samples || []).filter(([at])=>v.updated - at >= 0 && v.updated - at <= 48 * 36e5);
            if (seq.length && v.views < seq.at(-1)[1]) seq = [];
            if (!seq.length || v.updated - seq.at(-1)[0] >= 36e5) seq.push([
                v.updated,
                v.views
            ]);
            dest.samples = seq.slice(-49);
            dest.countAt = v.updated;
        }
        if (!old) seen.set(v.url, v);
        else for (const [key, val] of Object.entries(v))old[key] = val;
    }
    const rows = [
        ...seen.values()
    ], keep = (x)=>x.shots || x.origin === 'manual' || project.saved[x.url];
    project.videos = rows.filter(keep).concat(rows.filter((x)=>!keep(x)).sort((a, b)=>b.updated - a.updated).slice(0, 350));
    Object.assign(project, {
        last: Date.now(),
        effective: q,
        log,
        added: seen.size - before
    });
    memory.pending = memory.pending.filter((x)=>x !== project.id);
    persist();
    if (tab === 'feed' && p?.id === project.id && !dialog.open && ![
        'INPUT',
        'SELECT'
    ].includes(document.activeElement.tagName)) await api();
}

function localOperation(op, body) {
    if (!memory) {
        try {
            memory = JSON.parse(localStorage.getItem(STORE));
        } catch {}
        if (!Array.isArray(memory?.projects) || !memory.projects.length) memory = initialData();
        memory.pending = [];
    }
    const id = body.id || memory.selected, pr = memory.projects.find((x)=>x.id === id);
    if (!pr) throw Error('Проект не найден');
    if (op === 'create') {
        const k = 'p' + Date.now(), n = {
            id: k,
            name: body.name || body.topic,
            topic: body.topic,
            query: body.query || body.topic,
            market: body.market || 'Любой рынок',
            translate: body.translate,
            feeds: [],
            handles: [],
            interval: 6,
            minViews: 3000,
            minRatio: 2,
            auto: true,
            videos: [],
            hidden: [],
            saved: {}
        };
        memory.projects.push(n);
        memory.selected = k;
        publicRefresh(n);
    } else if (op === 'select') memory.selected = id;
    else if (op === 'add' || op === 'import') appendManual(pr, op === 'add' ? [
        body
    ] : body.records);
    else if (op === 'save') {
        pr.saved[body.url] = {
            ...body.script,
            time: Date.now()
        };
        pr.hidden = pr.hidden.filter((x)=>x !== body.url);
    } else if (op === 'remove') delete pr.saved[body.url];
    else if (op === 'hide') {
        if (!pr.hidden.includes(body.url)) pr.hidden.push(body.url);
        (pr.reasons ??= {})[body.url] = body.reason || '';
    } else if (op === 'restore') {
        pr.hidden = [];
        pr.reasons = {};
    } else if (op === 'refresh') {
        if (Date.now() - (pr.last || 0) < 15000) throw Error('Подождите несколько секунд');
        publicRefresh(pr);
    } else if (op === 'update') {
        if (memory.pending.includes(id)) throw Error('Дождитесь завершения поиска');
        for (let k of [
            'name',
            'topic',
            'market',
            'query'
        ])pr[k] = body[k] || pr[k];
        for (const k of [
            'translate',
            'auto',
            'minViews',
            'minRatio',
            'interval',
            'filming'
        ])pr[k] = body[k];
        if (pr.auto) publicRefresh(pr);
    }
    if (op !== 'data') persist();
    return structuredClone(memory);
}

async function localAuto() {
    if (!memory) return;
    for (let a of memory.projects)if (a.auto && Date.now() - (a.last || 0) >= (a.interval || 6) * 3600000 && !memory.pending.includes(a.id)) publicRefresh(a);
    if (tab === 'feed' && !dialog.open && ![
        'INPUT',
        'SELECT'
    ].includes(document.activeElement.tagName)) await api();
}
