// Four timestamped frames, one cached illustration sheet. Text is always editable.
function blankScript() {
    cur={free:true,url:'idea:'+p.id+':'+Date.now(),title:p.topic};
    script={title:p.blank?'':p.topic,hook:'',shots:['','','',''],caption:'',stage:'Идея'};
    variant=0;
    renderStoryboard();
    $('#sTitle').focus();
}

const framesKey = s=>JSON.stringify([s.title,s.shots,s.directions?.map(d=>d.camera)]);
const sheetURL = board=>/^[0-9a-f]{64}$/.test(board||'')?'/storyboard/'+board:'';
const position = i=>(i%2?'100%':'0%')+' '+(i>1?'100%':'0%');

function readStoryboard() {
    const output={
        title:field('sTitle'),hook:field('sHook'),caption:field('sCaption'),
        shots:timings.map((_,i)=>field('shot'+i)),stage:'Идея',
        directions:timings.map((_,i)=>({camera:field('camera'+i), voice:field('voice'+i),overlay:field('overlay'+i)}))
    };
    for (const key of ['why','payoff','audience','format']) if (script[key]) output[key]=script[key];
    if (script.board && framesKey(output)===framesKey(script)) output.board=script.board;
    return output;
}

function frameMarkup(i) {
    const d=script.directions?.[i]||{};
    const pic=sheetURL(script.board);
    return `<section class="shot-block">
        <div class="frame-rail">
          <h3>${timings[i]}</h3>
          ${pic?`<div class="frame-image" role="img" aria-label="Иллюстрация к кадру ${i+1}" style="background-image:url(${pic});background-position:${position(i)}"></div>`:''}
        </div>
        <div class="shot-content">
           <label>Что в кадре<textarea maxlength="500" id="shot${i}" aria-label="Кадр ${i+1}" rows="2">${esc(script.shots[i])}</textarea></label>
           <label>Камера<input id="camera${i}" maxlength="300" placeholder="Ракурс и движение" value="${esc(d.camera||'')}"></label>
           <label>Реплика<textarea id="voice${i}" maxlength="300" placeholder="Что сказать" rows="2">${esc(d.voice||'')}</textarea></label>
           <label>Текст на экране<input id="overlay${i}" maxlength="300" value="${esc(d.overlay||'')}"></label>
        </div></section>`;
}

function updateBoardButton() {
    const editor=$('#story-editor');
    if (!editor) return;
    const current=readStoryboard();
    const stale=!!script.board && !current.board;
    editor.classList.toggle('stale',stale);
    if ($('#illustrate')) $('#illustrate').hidden=!!current.board;
    if ($('#board-download')) $('#board-download').hidden=!current.board;
    $('#picture-warning').hidden=!stale;
}

function renderStoryboard() {
    const v=cur, saved=!!p.saved[cur.url];
    const ref=v.free?'':`<div class="story-source">
        <a class="source" target="_blank" rel="noopener noreferrer" href="${esc(v.url)}">${esc(v.source)} · ${esc(sourceTitle(v))} ${icon('out')}</a>
        <span>${date(v.date)} · Просмотры ${filmCount(v,'views')} · Лайки ${filmCount(v,'likes')} · Комментарии ${filmCount(v,'comments')}</span>
      </div><p class="basis">${esc(v.title)}${v.via?` · <a target="_blank" rel="noopener noreferrer" href="${esc(v.via)}">Источник ссылки</a>`:''}</p>
      <p class="basis">${esc(v.note||'Основа идеи — название и описание публикации. Видео и звук не анализировались.')} ${esc(summary(v))}</p>`;
    const board=sheetURL(script.board);
    const detailed=!!script.directions?.some(d=>d.voice);
    const compose=state.searchConnected?`<div class="generate-tools">
        <button type="button" onclick="generateStory('script')" id="write-script" class="${detailed?'':'primary'}">${icon('pen')}${detailed?'Другой сценарий':'Написать с ИИ'}</button>
        <button type="button" onclick="generateStory('storyboard')" id="illustrate" ${board?'hidden':''} class="${detailed?'primary':''}">${icon('camera')}Нарисовать 4 кадра</button>
        <a class="source" id="board-download" ${board?'':'hidden'} href="${board}" download="Раскадровка">${icon('down')}Скачать картинки</a>
        </div><p class="basis">Генерация расходует кредиты OpenAI. Для текста отправим тему, название и начало, для иллюстраций — название, действия и ракурсы.</p>`:'';
    show('Сценарий · 20 секунд',`<div id="story-editor" oninput="updateBoardButton()">
      ${ref}
      <fieldset><label>Идея<input id="sTitle" maxlength="160" value="${esc(script.title)}" placeholder="О чём снять ролик?"></label>
      <label>Начало ролика<input id="sHook" maxlength="500" value="${esc(script.hook)}" placeholder="Первая фраза"></label>
      ${script.payoff?`<p class="why-story"><b>Развязка</b> ${esc(script.payoff)}</p>`:''}
      ${script.why?`<p class="why-story"><b>Что проверить</b> ${esc(script.why)}</p>`:''}
      ${compose}
      <div id="drawing-status" role="status"></div>
      <p id="picture-warning" hidden>Кадры изменились. Нарисуйте их заново или сохраните текст без прежних картинок.</p>
      ${script.shots.map((_,i)=>frameMarkup(i)).join('')}
      <label>Подпись к ролику<textarea id="sCaption" maxlength="2200" rows="3">${esc(script.caption)}</textarea></label>
      <div class="story-actions">
        ${!v.free&&!saved?btn('Пропустить','skip()','ghost'):''}
        ${btn('Скачать сценарий','downloadStory()','','down')}
        ${btn(saved?'Сохранить правки':'Взять в работу','commit(false)','primary','save')}
      </div></fieldset></div>`);
}

async function generateStory(op) {
    const panel=$('#story-editor');
    if (!panel || panel.querySelector('fieldset').disabled) return;
    const current=readStoryboard(), drawing=op==='storyboard';
    if (current.title.length<2) return toast('Укажите идею для ролика');
    if (drawing && current.shots.some(t=>!t)) return toast('Сначала напишите сценарий или заполните все четыре кадра');
    const payload=drawing?{title:current.title,frames:current.shots.map((action,i)=>({action,camera:current.directions[i].camera}))}:
        {title:current.title,hook:current.hook,topic:p.blank?'':p.topic};
    panel.querySelector('fieldset').disabled=true;
    const status=$('#drawing-status');
    status.textContent=drawing?'Рисуем четыре кадра. Оставьте окно открытым.':'Пишем реплики и план съёмки…';
    status.className='working';
    const disabled=dialog.querySelector('.bar button');
    disabled.disabled=true;
    const stay=e=>e.preventDefault();
    dialog.addEventListener('cancel',stay);
    try {
        const response=await fetch('/'+op,{method:'POST',headers:{'Content-Type':'application/json','X-Local':'studio'},
            body:JSON.stringify({...payload,generate:true})});
        const result=await response.json();
        if (!response.ok) throw new Error(result.error||'Не удалось получить результат.');
        if (!panel.isConnected || !dialog.open) return;
        script=drawing?{...current,board:result.board}:{...result.script,stage:'Идея'};
        renderStoryboard();
        if(drawing) toast(result.cached?'Открыли сохранённые иллюстрации':'Кадры готовы. Сохраните сценарий или скачайте его.');
    } catch (e) {
        status.className='lookup-error';
        status.textContent=e instanceof TypeError?'Проверьте подключение к приложению.':e.message;
    } finally {
        panel.querySelector('fieldset').disabled=false;
        disabled.disabled=false;
        dialog.removeEventListener('cancel',stay);
    }
}

async function downloadStory() {
    const s=readStoryboard();
    const link=cur.free?'':`<p><a href="${esc(cur.url)}">Оригинал · ${esc(cur.source)}</a></p>`;
    let picture='';
    if (sheetURL(s.board)) {
        try {
            const r=await fetch(sheetURL(s.board));
            if (!r.ok) throw Error();
            const blob=await r.blob();
            picture=await new Promise((resolve,reject)=>{
                const reader=new FileReader();
                reader.onload=()=>resolve(reader.result);
                reader.onerror=reject;
                reader.readAsDataURL(blob);
            });
        } catch { return toast('Не удалось прочитать картинки. Откройте раскадровку ещё раз.'); }
    }
    const html=`<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>${esc(s.title)}</title>
    <style>*{box-sizing:border-box}body{--sheet:url("${picture}");font:16px/1.5 system-ui,sans-serif;color:#202026;max-width:850px;margin:36px auto;padding:0 22px;overflow-wrap:anywhere}
    h1{line-height:1.12;font-size:clamp(26px,4.8vw,40px);letter-spacing:-.04em;margin:16px 0}
    a,h2{color:#ba1046}h2{font-size:19px;margin:0}p{margin:7px 0}article{display:flex;align-items:flex-start;gap:24px;border-top:1px solid #ddd;padding:22px 0;break-inside:avoid}
    .frame{flex:0 0 26%;aspect-ratio:2/3;background-image:var(--sheet);background-size:200% 200%;border-radius:8px;print-color-adjust:exact;-webkit-print-color-adjust:exact}
    header{margin-bottom:28px}header strong{font-size:18px}small{color:#565764}
    @media(max-width:540px){article{display:block}.frame{width:100%;max-width:300px;margin-bottom:14px}}
    @media print{body{margin:0;font-size:12px}article{gap:15px;padding:12px 0}.frame{flex-basis:21%}}</style>
    <header><small>Инстаграмолог · План съёмки · 20 секунд</small><h1>${esc(s.title)}</h1>
    <strong>${esc(s.hook)}</strong>${link}${s.why?`<p>${esc(s.why)}</p>`:''}</header>
    ${s.shots.map((action,i)=>{
        const d=s.directions[i];
        return `<article>${picture?`<div class="frame" role="img" aria-label="Кадр ${i+1}" style="background-position:${position(i)}"></div>`:''}
        <div><h2>${timings[i]}</h2><p>${esc(action)}</p>
        ${[['Камера',d.camera],['Реплика',d.voice],['На экране',d.overlay]].filter(([k,t])=>t).map(([k,t])=>`<p><b>${k}</b> · ${esc(t)}</p>`).join('')}</div></article>`;
    }).join('')}
    ${s.caption?`<h2>Подпись к ролику</h2><p>${esc(s.caption)}</p>`:''}</html>`;
    download('Сценарий.html',html,'text/html;charset=utf-8');
}
