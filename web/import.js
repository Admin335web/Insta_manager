const columns = ["url", "title", "author", "date", "views", "likes", "comments"];

function parseTable(raw) {
    const text = raw.replace(/^\uFEFF/, "").trim();
    const sep = text.split(/\r?\n/)[0].includes(";") ? ";" : ",";
    const rows = [];
    let row = [], field = "", quoted = false;
    for (let i = 0; i <= text.length; i++) {
        const c = text[i] ?? "\n";
        if (c === '"') {
            if (quoted && text[i + 1] === '"') {
                i++;
                field += '"';
            } else {
                quoted = !quoted;
            }
        } else if (!quoted && (c === sep || c === "\n")) {
            row.push(field.trim());
            field = "";
            if (c === "\n") {
                if (row.some(Boolean)) rows.push(row);
                row = [];
            }
        } else {
            field += c;
        }
    }
    if (quoted) throw Error("Проверьте закрывающую кавычку в CSV.");
    const names = (rows.shift() || []).map(n => n.toLowerCase());
    if (!names.includes("url") || new Set(names).size !== names.length ||
        names.some(n => !columns.includes(n))) {
        throw Error("Проверьте заголовки колонок. Обязательная колонка — url.");
    }
    if (!rows.length || rows.length > 200) throw Error("Допустимо от 1 до 200 строк данных.");
    return rows.map((cells, i) => {
        if (cells.length !== names.length) throw Error("Проверьте разделители в записи " + (i + 1));
        return Object.fromEntries(names.map((name, k) => [name, cells[k]]));
    });
}

function manualVideo(project, data) {
    const src = safeLink(data.url);
    if (!src || src.length > 1024) throw Error("Проверьте HTTPS-ссылку.");
    const u = new URL(src);
    u.hash = "";
    const sites = {"instagram.com":"Instagram", "youtube.com":"YouTube", "youtu.be":"YouTube",
        "tiktok.com":"TikTok", "vimeo.com":"Vimeo", "vk.com":"VK", "dailymotion.com":"Dailymotion"};
    const source = Object.entries(sites).find(([host]) =>
        u.hostname === host || u.hostname.endsWith("." + host))?.[1];
    if (!source) throw Error("Нужна ссылка на поддерживаемую площадку.");
    let url = u.href;
    if (source === "Instagram") {
        const m = u.pathname.match(/^\/(?:[\w.]+\/)?(reel|p|tv)\/([\w-]{4,32})\/?$/);
        if (!m || !/^(www\.|m\.)?instagram\.com$/.test(u.hostname)) {
            throw Error("Укажите ссылку на публикацию Instagram.");
        }
        url = "https://www.instagram.com/" + m[1] + "/" + m[2] + "/";
    }
    if (source === "YouTube") {
        const id = u.searchParams.get("v") || u.pathname.split("/").filter(Boolean).pop();
        if (!/^[\w-]{11}$/.test(id)) throw Error("Укажите ссылку на видео YouTube.");
        url = "https://www.youtube.com/watch?v=" + id;
    }
    if (data.date && (!/^\d{4}-\d\d-\d\d$/.test(data.date) ||
        !Number.isFinite(Date.parse(data.date)) || Date.parse(data.date) > Date.now() ||
        new Date(data.date).toISOString().slice(0, 10) !== data.date)) {
        throw Error("Проверьте дату. Нужен формат ГГГГ-ММ-ДД.");
    }
    for (const k of ["views", "likes", "comments"]) {
        if (!/^\d{0,15}$/.test(data[k] ?? "")) throw Error("Проверьте счётчики.");
    }
    return {...record(source, url, data.title || project.topic, data.author,
        data.date, data.views, data.likes, data.comments), origin: "manual"};
}

function appendManual(project, records) {
    const seen = new Set(project.videos.map(v => v.url));
    const rows = [];
    for (const [i, data] of records.entries()) {
        let v;
        try { v = manualVideo(project, data); }
        catch (e) { throw Error("Запись " + (i + 1) + ". " + e.message); }
        if (seen.has(v.url)) {
            if (records.length === 1) throw Error("Ролик уже в проекте.");
            continue;
        }
        rows.push(v);
        seen.add(v.url);
    }
    project.videos.unshift(...rows);
}

function csvDialog() {
    show("Импорт роликов", '<p>CSV в UTF-8, до 200 строк, через запятую или точку с запятой. Достаточно колонки url. Дата — ГГГГ-ММ-ДД. Неизвестные значения оставьте пустыми.</p>' +
        '<p class="note">Дубли пропускаются. Используйте одинаковое имя автора для всех его роликов.</p>' +
        '<label>Файл со статистикой<input type="file" id="batch" accept=".csv,text/csv"></label>' +
        '<div class="row">' + btn("Скачать шаблон", "csvTemplate()") +
        btn("Импортировать", "importVideos()", "primary") + "</div>");
}

function csvTemplate() {
    download("videos.csv", "\uFEFF" + columns.join(";") + "\r\n", "text/csv");
}

async function importVideos() {
    const f = $("#batch").files[0], pid = p.id;
    if (!f || f.size > 350000) return toast("Выберите CSV размером до 350 КБ.");
    try {
        const records = parseTable(await f.text());
        if (pid !== p.id || !dialog.open) return;
        const before = p.videos.filter(x => x.origin === "manual").length;
        if (await api("import", {records}, false)) {
            const count = p.videos.filter(x => x.origin === "manual").length - before;
            dialog.close();
            go("feed");
            toast("Добавлено роликов — " + count + ". Повторов — " + (records.length - count));
        }
    } catch (e) {
        toast(e.message);
    }
}
