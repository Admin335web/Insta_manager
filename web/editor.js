let editing = '', assets = [], timer = 0, streamer = null, ctxAudio = null, raf = 0, contextId = 0;

function destroyStudio() {
    contextId++;
    cancelAnimationFrame(raf);
    clearTimeout(timer);
    for (let a of assets){
        if (a?.el?.pause) a.el.pause();
        if (a?.url) URL.revokeObjectURL(a.url);
    }
    assets = [];
    if (ctxAudio) {
        ctxAudio.close().catch(()=>{});
        ctxAudio = null;
    }
}

function studio() {
    destroyStudio();
    let ls = saved();
    if (!ls.some(([key])=>key === editing)) editing = ls[0]?.[0] || '';
    let story = p.saved[editing];
    app.innerHTML = heading('Монтаж', 'Вертикальный ролик из ваших видео и фотографий') + '<section class="edit"><div><canvas id="canvas" width="1080" height="1920"></canvas><div class="row status" id="progress">Предпросмотр · 9∶16</div></div><div class="panel"><div class="bar"><h3>План ролика</h3><select id="chosen" style="max-width:65%" onchange="changeStory(this.value)"><option value="">Без сценария</option>' + ls.map(([key, s])=>'<option value="' + esc(key) + '" ' + (key === editing ? 'selected' : '') + '>' + esc(s.title) + '</option>').join('') + '</select></div><p class="note">Загрузите до четырёх фрагментов в порядке съёмки. Пустые сцены пропускаются. Кадры подрезаются по центру. Видеофайлы остаются в этой вкладке.</p><input id="files" type="file" accept="image/*,video/*" multiple onchange="loadMedia(this.files)"><div id="clips"></div><div class="space"></div><label class="check"><input type="checkbox" id="sound" checked>Оставить звук исходных видео</label><label class="check"><input type="checkbox" id="rights">У меня есть права на эти материалы</label><div class="row">' + btn('Смотреть', 'playCuts(false)', '', 'play') + btn('Сохранить видео', 'playCuts(true)', 'primary', 'film') + '</div><p class="note" id="renderInfo">Экспорт 1080 × 1920 в реальном времени. Используйте Chrome или Edge и оставьте вкладку активной. Формат зависит от браузера.</p></div></section>';
    sceneList();
    paint(-1, 0);
}

function changeStory(url) {
    if (rendering) return;
    editing = url;
    sceneList();
    paint(assets.length ? 0 : -1, 0);
}

function sceneList() {
    let story = p.saved[editing], n = Math.max(story ? 4 : 0, assets.length);
    $('#clips').innerHTML = Array.from({
        length: n
    }, (_, i)=>{
        let a = assets[i];
        return '<div class="cut"></div><b>' + esc(a?.name || 'Сцена ' + (i + 1)) + '</b><p class="note">' + esc(story?.shots[i] || '') + '</p>' + (a ? '<div class="row"><input style="flex:3;min-width:120px" aria-label="Титр" placeholder="Титр кадра" maxlength="94" value="' + esc(i === 0 ? story?.hook || '' : '') + '" id="txt' + i + '" oninput="paint(' + i + ',0)"><input title="Секунды" aria-label="Длина в секундах" style="width:76px" type="number" step=".1" min="0.5" max="15" value="' + Math.min(a.duration || 15, [
            2,
            5,
            7,
            6
        ][i]) + '" id="seconds' + i + '">' + btn('Кадр', 'paint(' + i + ',0)', 'ghost') + '</div>' : '');
    }).join('');
}

async function loadMedia(files) {
    if (!files.length || rendering) return;
    if (files.length > 4) toast('Будут использованы первые четыре файла');
    destroyStudio();
    let serial = contextId;
    $('#progress').textContent = 'Читаем файлы…';
    for (let f of Array.from(files).slice(0, 4)){
        let vid = f.type.startsWith('video'), el = document.createElement(vid ? 'video' : 'img'), url = URL.createObjectURL(f);
        if (vid) {
            el.playsInline = true;
            el.preload = 'auto';
        }
        let ok = await new Promise((r)=>{
            let done = ()=>r(true);
            el[vid ? 'onloadeddata' : 'onload'] = done;
            el.onerror = ()=>r(false);
            el.src = url;
            setTimeout(()=>r(false), 10000);
        });
        if (serial !== contextId) {
            URL.revokeObjectURL(url);
            return;
        }
        if (!ok || vid && !isFinite(el.duration)) {
            URL.revokeObjectURL(url);
            toast('Не удалось открыть ' + f.name);
            continue;
        }
        assets.push({
            vid,
            el,
            url,
            name: f.name,
            duration: vid ? el.duration : 15
        });
    }
    sceneList();
    paint(assets.length ? 0 : -1, 0);
    $('#progress').textContent = assets.length ? 'Загружено фрагментов · ' + assets.length : 'Нужны фото или видео';
}

function paint(i, t) {
    let c = $('#canvas');
    if (!c) return;
    let g = c.getContext('2d'), a = assets[i], w = 1080, h = 1920;
    g.fillStyle = '#11151b';
    g.fillRect(0, 0, w, h);
    if (a) {
        let el = a.el, vw = el.videoWidth || el.naturalWidth, vh = el.videoHeight || el.naturalHeight;
        let scale = Math.max(w / vw, h / vh) * (a.vid ? 1 : 1 + .055 * t);
        g.drawImage(el, (w - vw * scale) / 2, (h - vh * scale) / 2, vw * scale, vh * scale);
    } else {
        let z = g.createLinearGradient(0, 0, 1080, 1800);
        z.addColorStop(0, '#1c3734');
        z.addColorStop(1, '#111313');
        g.fillStyle = z;
        g.fillRect(0, 0, w, h);
        g.lineWidth = 4;
        g.strokeStyle = '#c9fd7650';
        for(let j = 0; j < 20; j++){
            g.beginPath();
            g.ellipse(530, 720, 420 - j * 13, 580 - j * 15, j * .09, 0, Math.PI * 2);
            g.stroke();
        }
        g.textAlign = 'center';
        g.fillStyle = '#d4fc79';
        g.font = '600 45px Segoe UI, sans-serif';
        g.fillText(p.name.slice(0, 28), 540, 190);
    }
    let caption = a ? $('#txt' + i)?.value : p.saved[editing]?.hook || 'Добавьте свои кадры';
    if (!caption) return;
    g.font = 'bold 62px Segoe UI,Arial,sans-serif';
    g.textAlign = 'center';
    let lines = [
        ''
    ];
    for (let word of caption.split(/\s+/)){
        let pos = lines.length - 1, st = lines[pos] + ' ' + word;
        if (g.measureText(st).width > 850 && lines[pos]) lines.push(word);
        else lines[pos] = st.trim();
    }
    let start = 1450 - (lines.length - 1) * 78;
    g.fillStyle = 'rgba(0,0,0,.62)';
    g.fillRect(65, start - 68, 950, lines.length * 78 + 26);
    g.fillStyle = '#fff';
    lines.forEach((v, j)=>g.fillText(v, 540, start + j * 78, 880));
}

async function playCuts(record) {
    if (rendering) return;
    if (!assets.length) return toast('Выберите свои фото или видео');
    if (record && !$('#rights').checked) return toast('Подтвердите права на материалы');
    let c = $('#canvas'), chunks = [], rec, stream, track, recordError;
    let mime = window.MediaRecorder && [
        'video/mp4;codecs=avc1.42002a,mp4a.40.2',
        'video/mp4',
        'video/webm;codecs=vp8,opus',
        'video/webm'
    ].find((t)=>MediaRecorder.isTypeSupported(t));
    if (record && !mime) return toast('Для экспорта нужен современный Chrome или Edge');
    rendering = true;
    let serial = contextId;
    $$('button,select,input').forEach((x)=>x.disabled = true);
    try {
        const useSound = $('#sound').checked && assets.some((a)=>a.vid);
        if (assets.some((a)=>a.vid)) {
            if (!ctxAudio) ctxAudio = new AudioContext();
            await ctxAudio.resume();
            if (record && useSound) track = ctxAudio.createMediaStreamDestination();
            for (let a of assets.filter((a)=>a.vid)){
                a.node = a.node || ctxAudio.createMediaElementSource(a.el);
                a.node.disconnect();
                if (useSound) a.node.connect(record ? track : ctxAudio.destination);
                a.el.currentTime = 0;
            }
        }
        let done;
        if (record) {
            stream = c.captureStream(30);
            if (track) stream.addTrack(track.stream.getAudioTracks()[0]);
            rec = new MediaRecorder(stream, {
                mimeType: mime,
                videoBitsPerSecond: 6500000
            });
            done = new Promise((res)=>{
                rec.onstop = ()=>res();
                rec.onerror = (e)=>{
                    recordError = e.error || Error('Ошибка записи');
                    res();
                };
            });
            rec.ondataavailable = (e)=>{
                if (e.data.size) chunks.push(e.data);
            };
            rec.start(500);
        }
        for(let i = 0; i < assets.length; i++){
            let a = assets[i], dur = Math.min(15, a.duration, Math.max(.5, parseFloat($('#seconds' + i).value) || 3));
            if (a.vid) {
                a.el.currentTime = 0;
                await a.el.play();
            }
            let t0 = performance.now();
            await new Promise((resolve, reject)=>{
                function frame(now) {
                    if (serial !== contextId || document.hidden) return reject(Error('Оставьте вкладку открытой при сборке'));
                    let t = (now - t0) / (1000 * dur);
                    paint(i, Math.min(1, t));
                    $('#progress').textContent = (record ? 'Экспорт' : 'Просмотр') + ' · фрагмент ' + (i + 1) + ' из ' + assets.length + ' · ' + Math.min(100, Math.round(t * 100)) + '%';
                    if (t >= 1) resolve();
                    else raf = requestAnimationFrame(frame);
                }
                raf = requestAnimationFrame(frame);
            });
            if (a.vid) a.el.pause();
        }
        if (record) {
            if (recordError) throw recordError;
            rec.stop();
            await done;
            if (recordError) throw recordError;
            if (!chunks.length) throw Error('Не удалось записать файл');
            let ext = mime.includes('mp4') ? 'mp4' : 'webm';
            download('Instagramolog-' + Date.now() + '.' + ext, new Blob(chunks, {
                type: mime
            }));
            $('#progress').textContent = 'Экспорт завершён · ' + ext.toUpperCase();
        } else $('#progress').textContent = 'Предпросмотр завершён';
    } catch (e) {
        toast(e.message || 'Ошибка экспорта');
        $('#progress').textContent = 'Сборка остановлена';
    } finally {
        if (rec && rec.state !== 'inactive') rec.stop();
        stream?.getTracks().forEach((x)=>x.stop());
        assets.forEach((x)=>{
            if (x.vid) x.el.pause();
        });
        rendering = false;
        $$('button,select,input').forEach((x)=>x.disabled = false);
    }
}
window.addEventListener('beforeunload', (e)=>{
    if (rendering) {
        e.preventDefault();
        e.returnValue = '';
    }
});
