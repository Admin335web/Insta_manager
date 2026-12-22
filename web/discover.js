// The form has no preset account sources. Only the server talks to the search provider.
let newLookup = false, submittingLookup = false, activeList = 'all', lookupPoll = 0;
let profileOrder = '', profileFilter = '', lookupDraft = null, includeVideos = true;
try { includeVideos = localStorage.getItem('instagramolog-videos') !== 'off'; } catch {}

function setVideoSearch(value) {
    includeVideos = value;
    const button=$('#find-now');
    if (button) {
        button.setAttribute('aria-label',value?'Собрать подборку':'Найти аккаунты');
        button.innerHTML=value?'Собрать<span> подборку</span>':'Найти<span> аккаунты</span>';
    }
    try { localStorage.setItem('instagramolog-videos',value?'on':'off'); } catch {}
}

function discoveryEnabled() {
    return !STANDALONE && state && !state.offline;
}

function newTopic() {
    if (!discoveryEnabled()) return project();
    newLookup = true;
    resetLookup();
    go('discover');
    $('#subject')?.focus();
}

function resetLookup() {
    activeList = 'all';
    filterOpen = false;
    profileOrder = profileFilter = cityFilter = '';
    lookupDraft = null;
}

function topicHistory() {
    return state.projects.filter(q => !q.blank || Object.keys(q.saved).length)
        .sort((a,b) => (b.discovery?.started || 0) - (a.discovery?.started || 0));
}

function projectButton(q) {
    const d = q.discovery;
    const current = !newLookup && p.id === q.id;
    const name = d?.topic || q.name;
    const market = d ? d.market : q.market;
    const details = [market, d && time(d.started)].filter(Boolean).join(' · ');
    const count = d?.profiles.length;
    return `<button type="button" class="past-query" data-project="${esc(q.id)}"
        ${current?'aria-current="true"':''} title="${esc(q.name)}"
        onclick="if (dialog.open) dialog.close(); selectProject(this.dataset.project)">
      <span><strong>${esc(name)}</strong>${details?`<small>${esc(details)}</small>`:''}</span>
      ${count != null?`<span class="query-count" aria-label="Аккаунтов ${count}">${count}</span>`:''}
      ${icon('arrow')}
    </button>`;
}

function openHistory() {
    const items = topicHistory();
    show('История поиска',items.length ?
        `<div class="recent-list">${items.map(q=>projectButton(q)).join('')}</div>` :
        '<p class="note">Здесь появятся ваши поиски. Открывать сохранённые результаты можно бесплатно.</p>');
}

const catalogBrand = `<svg class="brand-symbol" viewBox="0 0 36 34" aria-hidden="true">
    <path fill="#ff3e68" d="M9.4 2h17.3A7.3 7.3 0 0 1 34 9.3v15.4a7.3 7.3 0 0 1-7.3 7.3H9.4A7.4 7.4 0 0 1 2 24.7V9.3A7.4 7.4 0 0 1 9.4 2Z"/>
    <path fill="white" d="M8 22.7V11.2l4.7-2.8V20zm7 3V11.6l5-3V23zm7.5-2.6V11.7l4.8-2.9v11.5z"/></svg>`;
let catalogLayout = 'tiles', cityFilter='';
try { if (localStorage.getItem('instagramolog-layout')==='rows') catalogLayout='rows'; } catch {}

function accountNav() {
    const menu=[['discover','Аккаунты','people'],['feed','Ролики','reels'],['ideas','Идеи','idea'],['settings','Источники','tune']];
    return `<div class="wordmark">${catalogBrand}Инстаграмолог</div>
        <nav class="section-nav" aria-label="Разделы">${menu.map(([k,title,symbol])=>
        `<button type="button" onclick="go('${k}')" ${tab===k?'aria-current="page"':''}>${icon(symbol)}${title}</button>`
        ).join('')}</nav>
        <div class="nav-actions">
           <button type="button" class="small-history" onclick="openHistory()" aria-label="История поиска" title="История поиска">${icon('history')}<span>История</span></button>
           <button type="button" class="new-topic" onclick="newTopic()" aria-label="Новый поиск" title="Новый поиск">${icon('plus')}<span>Новый поиск</span></button>
        </div>`;
}

// An editable query example never launches a paid search.
const lookupExamples = [
    ['Студии керамики', 'Киото, Япония'],
    ['Теплицы', ''],
    ['Ландшафтные дизайнеры', 'Италия']
];

function prefillLookup(i) {
    const [topic,market]=lookupExamples[i];
    $('#subject').value=topic;
    $('#place').value=market;
    keepLookup();
    $('#subject').focus();
    $('#subject').select();
}

function keepLookup() {
    lookupDraft = {topic:$('#subject').value, market:$('#place').value};
    markChangedQuery();
}

function markChangedQuery() {
    const label=$('#original-query');
    if (!label || !p.discovery) return;
    const d=p.discovery;
    label.hidden=field('subject')===d.topic && field('place')===d.market;
    const more=$('.more-profiles');
    if (more) more.hidden=!label.hidden;
}

function startingPoints() {
    const history = topicHistory();
    return `<div class="starting-points">
       ${history.length ? `<section class="recent"><h2>Недавние поиски</h2>
         ${history.slice(0,4).map(q=>projectButton(q)).join('')}
         ${history.length>4?btn('Вся история','openHistory()','ghost','history'):''}</section>` : ''}
       <section class="suggestions"><h2>Примеры запросов</h2>
         ${lookupExamples.map(([topic,market],i)=>`<button type="button" onclick="prefillLookup(${i})" title="Подставить в форму">
           ${icon('search')}<strong>${esc(topic)}</strong><span>${esc(market||"Все страны")}</span>${icon('insert')}</button>`).join('')}
       </section></div>`;
}

function lookupPage() {
    const record = newLookup ? null : p.discovery;
    const job = state.searchJob;
    const running = job && !newLookup && job.id === p.id;
    const list = record?.profiles || [];
    const hasWork = record || running;
    const topic = lookupDraft?.topic ?? record?.topic ?? (!newLookup && !p.blank && p.handles?.length ? p.topic : '');
    const market = lookupDraft?.market ?? record?.market ?? '';
    const full=state.searchConnected && includeVideos;
    const header = `<section class="lookup">
        <h1>${hasWork?'Поиск по теме':state.searchConnected?'О чём снимаем?':'Что ищем в Instagram?'}</h1>
        ${hasWork?'':state.searchConnected?'<p class="intro">Введите тему. Найдём авторов и ролики, напишем сценарии с первым кадром и развязкой.</p>':'<p class="intro">Найдём аккаунты по теме и стране.</p>'}
        <form id="finder" class="lookup-form" oninput="keepLookup()" onsubmit="event.preventDefault();startLookup()">
          <label class="topic-input"><span>Тема</span><span class="lookup-box">${icon('search')}
            <input aria-label="Тема поиска" autocomplete="off" type="search" id="subject" minlength="2" maxlength="90" required value="${esc(topic)}" placeholder="Например, теплицы" ${running?'readonly':''}></span></label>
          <label class="market-input"><span>География</span><span class="lookup-box">${icon('pin')}
            <input aria-label="Страна или город" autocomplete="off" type="search" id="place" maxlength="70" value="${esc(market)}" placeholder="Все страны" ${running?'readonly':''}></span></label>
          <button id="find-now" type="submit" class="primary" aria-label="${running?'Идёт поиск':full?'Собрать подборку':'Найти аккаунты'}" ${job?'disabled':''}>${running?'Ищем…':full?'Собрать<span> подборку</span>':'Найти<span> аккаунты</span>'}</button>
        </form>
        ${state.searchConnected?`<label class="with-films"><input type="checkbox" id="with-films" ${includeVideos?'checked':''} ${job?'disabled':''} onchange="setVideoSearch(this.checked)">Искать ролики и писать сценарии</label>`:''}
        <p class="query-note">${state.searchConnected ?
            'Поиск, разбор обложек и сценарии расходуют кредиты OpenAI.' :
            'Поиск через DuckDuckGo, перевод через MyMemory. Для OpenAI запустите CONNECT.cmd.'}</p>
        ${list.length?'<div id="desk-filters"></div>':''}
      </section>`;

    app.innerHTML = `<div class="lookup-page ${hasWork?'has-query':'start-query'}">
        ${header}
        <div class="catalog-area">
        ${state.warning?`<p class="lookup-error" role="alert">${esc(state.warning)}</p>`:''}
        ${job?`<div class="lookup-busy" role="status"><div><strong id="phase"></strong>
        <p id="phasehint"></p></div>${running?'':btn('Открыть поиск', 'selectProject(state.searchJob.id)')}</div>`:''}
        ${running && !list.length?'<div class="waiting-lines" aria-hidden="true"><i></i><i></i><i></i></div>':''}
        ${record?.error && !running ? `<div class="lookup-error" role="alert"><p>${esc(record.error)}</p><div class="row">${btn('Повторить', "startLookup('retry')")}${state.searchConnected?btn('Открытый поиск', "startLookup('retry',true)"):''}</div></div>`:''}
        ${record && !record.time && !record.error && !running?`<div class="lookup-error">Поиск прерван. Чтобы повторить запрос, нажмите «Найти».</div>`:''}
        ${record && !running ? researchStrip() : ''}
        ${list.length ? '<section id="found" aria-label="Результаты поиска"></section>' : record?.time && !record.error && !running ?
          `<div class="no-profiles"><h2>Не нашли ссылок на профили</h2>
           <p>Проверено источников — ${record.checked}. Попробуйте уточнить тему или убрать город.</p></div>`:''}

        ${hasWork?'':startingPoints()}</div>
       </div>`;
    if (list.length) renderAccounts();
    if (job) {
        displayPhase();
        pollLookup();
    }
}

function displayPhase() {
    const j=state.searchJob;
    if(!j || !$('#phase')) return;
    const project=state.projects.find(x=>x.id===j.id);
    $('#phase').textContent=j.label + (j.total ? ` · ${j.done} из ${j.total}` : '');
    $('#phasehint').textContent= (project?.name||'')+' · Поиск продолжится, даже если закрыть вкладку.';
}

function pollLookup(){
    clearTimeout(lookupPoll);
    lookupPoll=setTimeout(async()=>{
        if (!state.searchJob) return;
        const stage=state.searchJob.kind;
        const ok=await api('data',{},false);
        if(ok && (!state.searchJob || stage!==state.searchJob.kind)) {
            if(['discover','feed','ideas'].includes(tab)) draw();
        }
        displayPhase();
        if (state.searchJob) pollLookup();
    },1200);
}

async function startLookup(mode='search',publicSearch=false){
    if (submittingLookup || state.searchJob) return;
    const topic=mode==='search'?field('subject'):p.discovery.topic;
    const market=mode==='search'?field('place'):p.discovery.market;
    if (topic.length<2) return toast('Введите тему поиска');
    submittingLookup=true;
    $('#find-now').disabled=true;
    try {
        if(await api('discover',{topic,market,mode,public:publicSearch,videos:includeVideos && state.searchConnected && !publicSearch && mode!=='more'},false)){
            newLookup=false;
            resetLookup();
            go('discover');
            if(!state.searchJob) toast('Открыли сохранённые результаты без нового запроса');
        }
    } finally {
        submittingLookup=false;
        if($('#find-now')) $('#find-now').disabled=!!state.searchJob;
    }
}

function sourceLink(row) {
    try {
        const u = new URL(row.source);
        if (u.protocol !== 'https:' || u.username || u.password) return '';
        const evidence = row.evidence === 'site' ? 'Ссылка на сайте' : row.evidence==='reel'?'Автор ролика':'Профиль из поиска';
        const domain = esc(u.hostname.replace(/^www\./,''));
        return `<a class="ref" href="${esc(u.href)}" target="_blank" rel="noreferrer noopener"
            aria-label="Источник — ${domain}" title="${evidence} · ${domain}"><span>${domain}</span>${icon('website')}</a>`;
    } catch { return ''; }
}

function coverURL(row) {
    if(row.evidence!=='site') return '';
    return '/cover/'+encodeURIComponent(p.id)+'/'+encodeURIComponent(row.username);
}

function profileArt(row,priority=false) {
    const url=coverURL(row);
    const tag=url?`<img class="site-photo" alt="" decoding="async" loading="${priority?'eager':'lazy'}"
        src="${esc(url)}" onload="this.parentElement.classList.add('has-photo')" onerror="this.parentElement.classList.add('no-photo');this.remove()">`:'';
    return `<span class="image-surface ${url?'':'no-photo'}">
       <span class="blank-photo">${icon('camera')}<span>${esc(row.username)}</span></span>${tag}</span>`;
}

function watchButton(row,i) {
    const saved=p.handles.includes(row.username);
    return `<button class="watch-profile" type="button" aria-pressed="${saved}" data-row="${i}"
           aria-label="${saved?'Исключить':'Добавить'} @${esc(row.username)}" title="${saved?'Исключить из списка':'Добавить в список'}"
           onclick="toggleProfile(${i},this)">${icon('save')}</button>`;
}

function profileURL(row) {
    return `https://www.instagram.com/${encodeURIComponent(row.username)}/`;
}

function accountRow(row,i) {
    const username=esc(row.username);
    const title=esc(row.name);
    const reason=esc(row.reason || '');
    const location=esc(row.location || 'Место не указано');
    const url=profileURL(row);
    const clip=publicClips().find(v=>v.source==='Instagram' && authorName(v)===row.username);
    return `<article class="profile-line">
        <button type="button" class="see-profile" data-open="${i}" onclick="openProfile(${i})"
            aria-label="Подробнее о @${username}" title="Открыть карточку @${username}">
            ${profileArt(row,i<4)}<span class="view-detail">${icon('expand')}</span>
        </button>
        ${watchButton(row,i)}
        <div class="identity">
            <a class="handle" href="${url}" target="_blank" rel="noreferrer noopener" title="@${username}">
             ${icon('camera')}<span>@${username}</span>${icon('out')}</a>
            <p class="full-name" title="${title}">${title}</p>
        </div>
        <div class="account-bio">
            <span class="geo">${icon('pin')}${location}</span>
            ${reason?`<p>${reason}</p>`:''}
        </div>
        <div class="profile-tools">
            ${sourceLink(row)}
            ${clip?`<a class="reels-link" href="${esc(clip.url)}" target="_blank" rel="noreferrer noopener" title="${esc(clip.title)}">${icon('reels')}По теме</a>`:
            `<a class="reels-link" href="${url}reels/" target="_blank" rel="noreferrer noopener" aria-label="Открыть Reels @${username}">${icon('reels')}Reels</a>`}
        </div>
    </article>`;
}

let profileFocus=-1;
function openProfile(i) {
    const row=p.discovery?.profiles[i];
    if(!row) return;
    const url=profileURL(row);
    const pairs=visibleProfiles();
    const index=pairs.findIndex(r=>r.i===i);
    profileFocus=i;
    const siteCopy=row.evidence==='site'?'Источник профиля':row.evidence==='reel'?'Публикация автора':'Профиль из поиска';
    const controls = pairs.length<=1?'':`<div class="step-profile">
        ${btn('', 'stepProfile(-1)', 'step-back', 'previous', 'Предыдущий аккаунт')}
        <span>${index+1} / ${pairs.length}</span>
        ${btn('', 'stepProfile(1)', 'step-next', 'next', 'Следующий аккаунт')}</div>`;
    show('@'+row.username, `<section class="profile-detail">
        <div class="detail-art">${profileArt(row,true)}
            ${controls}</div>
        <div class="detail-body">
            <h3>${esc(row.name)}</h3>
            ${row.location?`<div class="geo">${icon('pin')}${esc(row.location)}</div>`:''}
            ${row.reason?`<p class="why-found">${esc(row.reason)}</p>`:''}
            <div class="source-path"><span>${siteCopy}</span>${sourceLink(row)}</div>
            <div class="detail-actions">
                <a class="btn primary" href="${url}" target="_blank" rel="noreferrer noopener">${icon('camera')}Профиль${icon('out')}</a>
                <a class="btn" href="${url}reels/" target="_blank" rel="noreferrer noopener">${icon('reels')}Reels${icon('out')}</a>
                ${watchButton(row,i)}
            </div>
        </div>
    </section>`);
    dialog.querySelector('.bar h2').setAttribute('tabindex','-1');
    dialog.querySelector('.bar h2').focus({preventScroll:true});
}

function stepProfile(step) {
    const pairs=visibleProfiles();
    const index=pairs.findIndex(r=>r.i===profileFocus);
    if(pairs.length) openProfile(pairs[(index+step+pairs.length)%pairs.length].i);
}

function visibleProfiles() {
    const query=profileFilter.trim().toLocaleLowerCase().replace(/^@/,'');
    const pairs=p.discovery.profiles.map((row,i)=>({row,i})).filter(({row})=>
        (activeList==='all'||p.handles.includes(row.username)) &&
        (!cityFilter||row.location===cityFilter) &&
        (!query || [row.username,row.name,row.location,row.reason,row.source].join(' ').toLocaleLowerCase().includes(query)));
    if (profileOrder) {
        const dir=profileOrder.startsWith('-')?-1:1;
        const key=profileOrder.replace(/^-/,'');
        pairs.sort((a,b)=>dir*(a.row[key]||'').localeCompare(b.row[key]||'','ru'));
    }
    return pairs;
}

let filterOpen=false;
function showRows() {
    const pairs=visibleProfiles();
    const empty=profileFilter.trim()||cityFilter?'Совпадений нет. Уберите фильтры или выберите другой город.':'Пока ничего не выбрано. Добавьте аккаунты из вкладки «Все».';
    $('.profile-lines').innerHTML=pairs.map(({row,i})=>accountRow(row,i)).join('') ||
        `<p class="nothing-new" role="status">${empty}</p>`;
    $('#csv-profiles').disabled=!pairs.length;
    $('#local-count').textContent=`Показано ${pairs.length} из ${p.discovery.profiles.length}`;
    $('#reset-filters').hidden=!(cityFilter||profileOrder||profileFilter);
    $('#filter-profiles').classList.toggle('configured',!$('#reset-filters').hidden);
}

function changeList(list) {
    activeList=list;
    renderAccounts();
    $('.scope-filter [aria-pressed="true"]').focus({preventScroll:true});
}

function closeProfileFilter() {
    profileOrder=profileFilter=cityFilter='';
    filterOpen=false;
    renderAccounts();
    (window.matchMedia('(max-width:990px)').matches ? $('#filter-profiles') : $('#filter-text'))?.focus({preventScroll:true});
}

function toggleLocalFilter() {
    filterOpen=!filterOpen;
    $('#local-filter').classList.toggle('expanded',filterOpen);
    $('#filter-profiles').setAttribute('aria-expanded',String(filterOpen));
    if (filterOpen) $('#filter-text').focus();
}

function sortProfiles(value) {
    profileOrder=profileOrder===value?'-'+value:profileOrder==='-'+value?'':value;
    renderAccounts();
    $('button[data-order="'+value+'"]').focus({preventScroll:true});
}

function columnTitle(field,title) {
    const active=profileOrder.replace(/^-/,'')===field;
    const reverse=profileOrder.startsWith('-');
    const hint=active?(reverse?'Сбросить сортировку':'Сортировать по убыванию'):'Сортировать по возрастанию';
    return `<button type="button" title="${hint}" data-order="${field}" aria-pressed="${active}"
            class="${active&&reverse?'desc':''}" onclick="sortProfiles('${field}')">${title}${icon(active?'up':'order')}</button>`;
}

function setLayout(value) {
    catalogLayout=value;
    try {localStorage.setItem('instagramolog-layout',value);} catch {}
    const list=$('.profile-lines');
    list.classList.toggle('rows',value==='rows');
    list.classList.toggle('tiles',value==='tiles');
    for(const button of $$('.layout-switch button')) button.setAttribute('aria-pressed',String(button.dataset.layout===value));
}

function filterPanel(d) {
    const cities=Array.from(new Set(d.profiles.map(r=>r.location).filter(Boolean))).sort((a,b)=>a.localeCompare(b,'ru'));
    return `<section id="local-filter" class="${filterOpen?'expanded':''}">
        <div class="filter-title">${icon('controls')}Фильтры
          <button id="reset-filters" type="button" onclick="closeProfileFilter()">Сбросить</button></div>
        <div class="filter-inputs">
          <label>По результатам
            <span class="lookup-box">${icon('search')}<input id="filter-text" type="search" autocomplete="off" aria-label="Фильтр по результатам" value="${esc(profileFilter)}"
              oninput="profileFilter=this.value;showRows()" placeholder="Имя, ник или слово"
              onkeydown="if(event.key==='Escape'){event.preventDefault();closeProfileFilter()}"></span>
          </label>
          ${cities.length?`<label>Местоположение
            <select id="city-select" onchange="cityFilter=this.value;showRows()"><option value="">Все города</option>
             ${cities.map(city=>`<option ${city===cityFilter?'selected':''} value="${esc(city)}">${esc(city)}</option>`).join('')}
            </select></label>`:''}
          <div class="ordering">Сортировка<div>${columnTitle('username','Аккаунт')}${columnTitle('location','Город')}</div></div>
        </div>
        <div id="local-count" aria-live="polite"></div>
    </section>`;
}

function renderAccounts() {
    const d=p.discovery;
    const selected=d.profiles.filter(x=>p.handles.includes(x.username));
    const more=d.profiles.length<20 && !state.searchJob && d.provider==='api';
    $('#desk-filters').innerHTML=filterPanel(d);
    $('#found').innerHTML=`<div class="note" id="original-query" hidden>Результаты для «${esc(d.topic)}»${d.market?' · '+esc(d.market):''}</div>
       <div class="accounts-bar">
         <div class="scope-filter" role="group" aria-label="Показать аккаунты">
            <button type="button" aria-pressed="${activeList==='all'}" onclick="changeList('all')">Все <span>${d.profiles.length}</span></button>
            <button type="button" aria-pressed="${activeList==='saved'}" onclick="changeList('saved')">${icon('save')}В списке <span>${selected.length}</span></button>
         </div>
         <div class="export-tools">
           <button type="button" id="filter-profiles" aria-label="Фильтр по результатам" title="Фильтр по результатам" aria-controls="local-filter" aria-expanded="${filterOpen}" onclick="toggleLocalFilter()">${icon('controls')}</button>
           <button type="button" aria-label="Скачать CSV" id="csv-profiles" title="Скачать видимые профили в CSV" onclick="exportProfiles()">${icon('down')}<span>CSV</span></button>
           <div class="layout-switch" role="group" aria-label="Вид результатов">
             <button type="button" data-layout="tiles" title="Карточки" aria-label="Карточки" aria-pressed="${catalogLayout==='tiles'}" onclick="setLayout('tiles')">${icon('grid')}</button>
             <button type="button" data-layout="rows" title="Список" aria-label="Список" aria-pressed="${catalogLayout==='rows'}" onclick="setLayout('rows')">${icon('list')}</button>
           </div>
         </div>
       </div>
       ${!state.searchJob && d.count===0?'<p class="nothing-new">Новых ссылок не найдено. Предыдущие результаты сохранены.</p>':''}
       <div class="profile-lines ${catalogLayout}"></div>
       ${more?`<button type="button" aria-label="Найти ещё" class="more-profiles" title="Новый запрос по теме «${esc(d.topic)}»" onclick="startLookup('more')">${icon('plus')}Найти ещё</button>`:''}
       <div class="source-note"><span>${time(d.time)}</span>
         <details><summary>Откуда данные</summary>
           <p>Обложки берём с сайтов в карточках. Снимки иллюстрируют деятельность авторов и компаний. Активность профиля проверьте в Instagram.
             Отмеченные закладкой аккаунты попадают в «Источники». ${state.instagram?'Доступные Reels появятся после обновления роликов.':'Открытый поиск находит отдельные Reels. Для обхода профилей подключите Meta.'}
             ${state.searchConnected?'Повторный просмотр из истории бесплатный. «Найти ещё» расходует кредиты OpenAI.':''}</p>
         </details>
       </div>`;
    markChangedQuery();
    showRows();
}

async function toggleProfile(i,control) {
    const user=p.discovery.profiles[i].username;
    const pid=p.id;
    const fromDialog=dialog.contains(control);
    const focus=control?.matches(':focus-visible');
    if(control) control.disabled=true;
    const ok=await api('toggle_profile',{username:user,include:!p.handles.includes(user)},false);
    if(control) control.disabled=false;
    if (!ok || tab!=='discover' || !$('#found') || pid!==p.id) return;
    renderAccounts();
    if (fromDialog && dialog.open) {
        if(activeList==='saved' && !p.handles.includes(user)) { dialog.close(); return; }
        openProfile(i);
        dialog.querySelector('.watch-profile').focus({preventScroll:true});
    } else if (focus) {
        ($('.watch-profile[data-row="'+i+'"]') || $('.watch-profile') || $('.scope-filter button')).focus({preventScroll:true});
    }
}

function exportProfiles(){
    const d=p.discovery;
    const rows=visibleProfiles().map(x=>x.row);
    if(!rows.length) return toast('Выберите хотя бы один профиль');
    const quote=v=>{
        let s=String(v||'').replace(/[\r\n]+/g,' ');
        if(/^\s*[=+@-]/.test(s)) s="'"+s;
        return '"'+s.replaceAll('"','""')+'"';
    };
    const csv=[['topic','username','name','location','profile','source','reason','included'],
       ...rows.map(r=>[d.topic,r.username,r.name,r.location,r.profile,r.source,r.reason,p.handles.includes(r.username)?'да':'нет'])];
    download('Instagram-accounts.csv','\uFEFF'+csv.map(a=>a.map(quote).join(';')).join('\r\n'),'text/csv');
}
