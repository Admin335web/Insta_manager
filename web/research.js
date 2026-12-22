// All comparisons are local. Unknown counts never enter the rankings.
function videoJob() {
    return state.searchJob?.id === p.id;
}

function canResearch() {
    return state.searchConnected && p.discovery;
}

function researchAction(mode='more') {
    if (!canResearch()) return '';
    const ready=p.research?.version===2 && !!p.research?.round;
    if (!ready && mode!=='ideas') mode='full';
    const text=videoJob()?'Идёт поиск…':mode==='ideas'?'Ещё сценарии':mode==='more'?'Найти ещё ролики':p.research?.time?'Пересобрать по теме':'Найти ролики и идеи';
    return `<button type="button" class="primary" onclick="findVideos('${mode}')" ${busy()||state.searchJob?'disabled':''}>
        ${icon(mode==='ideas'?'idea':'search')}${text}</button>`;
}

let sendingResearch=false;
async function findVideos(mode='full') {
    if (sendingResearch || state.searchJob) return;
    sendingResearch=true;
    try {
        if (await api('research',{mode,force:!!p.research?.time || mode!=='full'},false)) go(mode==='ideas'?'ideas':'feed');
    } finally { sendingResearch=false; }
}

function researchStrip() {
    const r=p.research;
    const error=r?.error||r?.warning;
    const note=error?`<p class="lookup-error" role="status">${esc(error)}</p>`:'';
    if (r?.version!==2) {
        if (!canResearch()) return note;
        return note+`<div class="film-strip"><span>${r?.time?'В прошлой подборке обложки не проверялись':'Ролики и сценарии по вашей теме'}</span>${researchAction()}</div>`;
    }
    const ideas=availablePlans(), covers=publicClips().length, captions=topicRows('caption').length;
    const idea=ideas.find(q=>!p.saved[planUrl(q)])||ideas[0];
    return note+`<section class="topic-result">
      <div class="film-strip">
        <span>${esc(p.discovery.topic)}<small>${time(r.time)}</small></span>
        <div class="film-links">
        ${btn('Ролики · '+covers,"go('feed')",'ghost','reels')}
        ${btn('Идеи · '+ideas.length,"go('ideas')",'ghost','idea')}</div>
      </div>
      ${idea?`<div class="spotlight">
        <div class="teaser"><small>${esc(idea.format||'План съёмки')} · 20 секунд</small>
          <h2>${esc(idea.title)}</h2><p>«${esc(idea.hook)}»</p></div>
        ${btn('Открыть сценарий','proposedIdea('+idea.i+')','action','arrow')}
      </div>`:''}
      <div class="result-recap"><span>Совпало по обложке и тексту · ${covers}</span>
      ${captions?btn('Только по тексту · '+captions,"openCaptions()",'ghost'):''}
      ${researchAction()}</div>
    </section>`;
}

function researchStatus() {
    if (videoJob()) return `<div class="lookup-busy" role="status">
        <div><strong id="phase"></strong><p id="phasehint"></p></div></div>`;
    const r=p.research;
    const msg=r?.error||r?.warning||state.warning;
    const extra=r?.error && r?.time?' Показан прошлый разбор.':'';
    return (msg?`<p class="lookup-error" role="alert">${esc(msg+extra)}</p>`:'')+
       (canResearch()?`<p class="analysis-cost">${r?.time?'Подборка от '+time(r.time)+'. ':''}Новые поиски и сценарии расходуют кредиты OpenAI.</p>`:'');
}

function topicRows(kind) {
    const excluded=new Set(p.discovery?.excluded||[]);
    const urls=new Set(p.research?.version===2?p.research.urls:[]);
    return p.videos.filter(v=>!p.hidden.includes(v.url) &&
        (v.source!=='Instagram' || v.origin==='manual'|| !excluded.has(authorName(v))) &&
        (urls.has(v.url) && v.proof ? v.proof.kind : 'other')===kind);
}

function publicClips() {
    return topicRows('cover');
}

function openCaptions() {
    go('feed');
    setEvidence('caption');
}

function availablePlans() {
    const links=new Set(publicClips().map(v=>v.url));
    return (p.research?.ideas||[]).map((plan,i)=>({...plan,i}))
       .filter(plan=>!plan.url || links.has(plan.url));
}

function planUrl(plan) {
    return plan.url || 'idea:'+p.id+':'+(plan.key ?? (p.research.time*10+plan.i));
}

function videoPlan(v) {
    return v.proposal || availablePlans().find(q=>q.url && q.url===v.url);
}

function planScript(plan) {
    return {...structuredClone(plan), caption:plan.caption||plan.hook,stage:'Идея'};
}

function proposedIdea(i) {
    const plan=availablePlans().find(q=>q.i===i);
    if (!plan) return;
    const v=p.videos.find(v=>v.url===plan.url) || {free:true,url:planUrl(plan),title:p.topic};
    editIdea({...v,proposal:plan});
}

function sourceTitle(v) {
    return v.source==='Instagram' && v.author!=='Автор не указан' ?
        '@'+v.author.replace(/^@/,'') : v.author;
}

function filmCount(v,k) {
    return (v.approximate?.includes(k)?'≈':'')+nf(v[k]);
}

function rankedGroup(rows) {
    // Two independent observations are the minimum to name a leader.
    const metric=['views','likes','comments'].find(k=>rows.filter(v=>Number.isFinite(v[k])).length>=2);
    if (!metric) return null;
    const measured=rows.filter(v=>Number.isFinite(v[metric]));
    const recent=measured.filter(v=>{
        const days=Math.floor(Date.now()/864e5)-Math.floor(Date.parse(v.date)/864e5);
        return days>=0 && days<=120;
    });
    const useRecent=recent.length>=2;
    const ordered=(useRecent?recent:measured).sort((a,b)=>b[metric]-a[metric]);
    if (!ordered[0][metric]) return null;
    return {metric,ordered,useRecent};
}

function ranking(source, group) {
    const {metric,ordered,useRecent}=group;
    const label={views:'Просмотры',likes:'Лайки',comments:'Комментарии'}[metric];
    const best=ordered[0][metric];
    const rest=ordered.slice(1).map(v=>v[metric]);
    const mid=Math.floor(rest.length/2);
    const baseline=rest.length%2?rest[mid]:(rest[mid-1]+rest[mid])/2;
    const lift=rest.length>=3 && baseline>0 && best>rest[0] && best/baseline>=1.1 ?
       (best/baseline).toLocaleString('ru-RU',{maximumFractionDigits:1}):'';
    return `<section class="chart-group">
       <h3>${source==='Instagram'?'Instagram Reels':'YouTube Shorts'}<span>${label}</span></h3>
       <p>${useRecent?'Последние 120 дней':'Все даты'} · В сравнении ${ordered.length}</p>
       <ol>${ordered.slice(0,3).map((v,i)=>`<li>
         <a target="_blank" rel="noopener noreferrer" href="${esc(v.url)}" title="${esc(v.title)}">
           <span class="place">${ordered.findIndex(r=>r[metric]===v[metric])+1}</span>
           <span class="chart-name"><strong>${esc(v.title)} ${icon('out')}</strong>
             <small>${esc(sourceTitle(v))} · ${date(v.date)}</small></span>
           <b>${filmCount(v,metric)}</b>
           <span class="chart-track"><i style="width:${100*v[metric]/best}%"></i></span>
         </a></li>`).join('')}</ol>
       ${lift?`<p class="lift">Лидер набрал ≈${lift}× от медианы остальных роликов (${nf(baseline)}).</p>`:''}
       ${ordered[0].experiment?`<p class="experiment"><b>Что проверить</b> ${esc(ordered[0].experiment)}</p>`:''}
    </section>`;
}

function performanceView() {
    const rows=publicClips();
    if (!rows.length && !p.research?.time) return '';
    const charts=['Instagram','YouTube'].map(source=>{
        const group=rankedGroup(rows.filter(v=>v.source===source && v.provider!=='youtube'));
        return group?ranking(source,group):'';
    }).filter(Boolean);
    const hasIdeas=availablePlans().length;
    return `<section class="results-review">
       <div class="review-title"><h2>${charts.length?'Лидеры по теме':'Ролики по теме'}</h2>
       ${hasIdeas?btn('Идеи для съёмки · '+hasIdeas,"go('ideas')",'ghost','arrow'):''}</div>
       ${charts.length?`<div class="charts">${charts.join('')}</div>
       <p class="basis">Сравниваем внутри каждой площадки по доступным счётчикам. Суммы за всё время зависят от даты выхода и аудитории. Прочерк означает, что данных нет.</p>`:
       `<p class="basis">${rows.length?'Для рейтинга нужны хотя бы два ролика одной площадки с общим открытым показателем.':'Пока нет роликов с совпадением и по обложке, и по тексту.'}</p>`}
    </section>`;
}

function proposalsView(rows) {
    const plans=availablePlans().filter(plan=>!p.saved[planUrl(plan)]);
    const proposals=plans.map(plan=>{
        const v=p.videos.find(x=>x.url===plan.url);
        const ref=v?`<a href="${esc(v.url)}" target="_blank" rel="noopener noreferrer" class="source">По ролику · ${esc(v.source)} · ${esc(sourceTitle(v))} ${icon('out')}</a>`:'По теме «'+esc(p.topic)+'»';
        return `<article class="pitch pitch-plan">
          <div class="pitch-copy"><small>${esc(plan.format||'Сценарий')} · 20 сек. · ${ref}</small>
          <h3>${esc(plan.title)}</h3><p class="speech">«${esc(plan.hook)}»</p>
          <p><b>Первый кадр</b> ${esc(plan.shots[0])}</p>
          ${plan.payoff?`<p><b>Развязка</b> ${esc(plan.payoff)}</p>`:''}
          ${plan.audience?`<p><b>Для кого</b> ${esc(plan.audience)}</p>`:''}
          <p><b>Почему могут досмотреть</b> ${esc(plan.why)}</p></div>
          ${btn('Открыть сценарий','proposedIdea('+plan.i+')','','pen')}</article>`;
    }).join('');
    const savedRows=rows.map(([url,s],i)=>
       `<article class="pitch saved-pitch">
          <div><h3>${esc(s.title)}</h3><p>${esc(s.hook)}</p>
          <small>${time(s.time)}${s.board?' · С иллюстрациями':''}</small></div>
          <div class="row">${btn('Изменить','manage('+i+',0)','','pen')}${btn('Монтаж','manage('+i+',1)','action','film')}
          ${btn('','manage('+i+',2)','ghost','close','Убрать из сохранённых')}</div></article>`).join('');
    const body=heading('Идеи','',btn('Новый сценарий','blankScript()','','plus')+
        (canResearch() && p.research?.version===2?researchAction('ideas'):''));
    app.innerHTML = body + researchStatus() +
       (savedRows?`<section class="pitch-list"><h2>В работе</h2>${savedRows}</section>`:'')+
       (proposals?`<section class="pitch-list"><h2>Что снять по теме</h2>
         <p class="basis">У каждого сюжета четыре кадра с репликами и текстом на экране. У идей по роликам есть ссылка на оригинал.</p>${proposals}</section>`:'')+
       (!proposals && !videoJob() && !savedRows?panelStart('Какая у вас идея?',
          canResearch()?'Подберите примеры по теме или напишите свой сюжет.':'Напишите тему, и ИИ составит план съёмки из четырёх кадров.',
          researchAction() + btn('Найти аккаунты','newTopic()','','search')):'')+
       (proposals||savedRows?`<div class="feed-foot">${btn('К роликам',"go('feed')",'ghost','reels')}${researchAction()}</div>`:'');
}
