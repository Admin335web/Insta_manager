// Запуск через node --test tests/web.test.cjs. Только локальные ответы.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(root,'index.html'), 'utf8');
function client() {
    const elements = new Map(), data = new Map();
    const element = () => ({
        value:'', style:{}, classList:{toggle(){}}, checked:false, focus(){},
        open:false, close(){this.open=false},showModal(){this.open=true},
        contains(){return false},appendChild(){},
        get innerHTML(){return this.html || ''},
        set innerHTML(v) {
            for (const match of v.matchAll(/on(?:click|change|input)="([^"]+)"/g)) {
                new vm.Script(match[1]);
            }
            this.html = v;
        },
        getContext() {
            return new Proxy({measureText:t=>({width:t.length*25}),
                createLinearGradient:()=>({addColorStop(){}})},
                {get:(t,key)=>t[key]||(()=>{})});
        }
    });
    const document = {
        documentElement:{dataset:{mode:'file'}},body:element(),activeElement:{tagName:"DIV"},
        querySelector(k){ if (!elements.has(k)) elements.set(k,element());return elements.get(k); },
        querySelectorAll(){return []}
    };
    const box = vm.createContext({
        console,document, window:{addEventListener(){}}, URL,URLSearchParams,structuredClone,
        scrollTo(){},setTimeout(){},clearTimeout(){},setInterval(){},cancelAnimationFrame(){},
        localStorage:{getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v)},AbortController,
        fetch: async()=>{throw Error("offline")}, assert
    });
    for (const [,name] of html.matchAll(/<script defer src="([^"]+)"/g)) {
        vm.runInContext(fs.readFileSync(path.join(root,name),'utf8'), box, {filename:name});
    }
    return src=>vm.runInContext(src, box);
}

test('Стартовый каталог и переходы', async()=>{
    const run=client();
    await new Promise(res=>setImmediate(res));
    assert.equal(run('state.projects.flatMap(x=>x.videos).length'),18);
    assert.equal(run('state.projects.flatMap(x=>x.videos).filter(v=>v.source==="Instagram").length'),4);
    assert.match(run('$("#cards").innerHTML'), /Fiberdeck/);
    assert.match(run('planWeek();dialog.innerHTML'), /План на неделю/);
    assert.equal(run('dialog.innerHTML.match(/class="listrow"/g).length'),5);
    assert.match(run('openIdea(0);redo();dialog.innerHTML'), /План съёмки/);
    await run('dialog.close();pin(1)');
    assert.match(run('go("ideas");app.innerHTML'), /Поместится ли/);
    assert.match(run('manage(0,1);app.innerHTML'), /Сохранить видео/);
    assert.match(run('go("settings");app.innerHTML'), /Период проверки/);
    await run('selectProject("hall")');
    assert.equal(run('saved().length'),0);
    assert.match(run('setFilter(1);$("#cards").innerHTML'),/Ariana Gardens/);
    await run('selectProject("deck")');
    assert.equal(run('saved().length'),1);
});

test('Медиана исключает оцениваемый ролик, отклик его не отсеивает',()=>{
    const run=client();
    run('p.videos=Array.from({length:11},(_,i)=>({url:"https://www.instagram.com/reel/Example"+i+"/",source:"Instagram",author:i?"@user":"USER",views:i?8000:48000,likes:100,comments:0,date:new Date(Date.now()-(i+7)*86400000).toISOString().slice(0,10)}))');
    assert.equal(run('signal(p.videos[0]).ratio'),6);
    assert.equal(run('signal(p.videos[0]).outlier'),true);
    assert.match(run('signal(p.videos[0]).text'),/ниже обычного/);
    assert.equal(run('p.videos[0].likes=null;signal(p.videos[0]).reactionRatio'),null);
    assert.equal(run('p.minRatio=7;signal(p.videos[0]).outlier'),false);
    assert.equal(run('p.minRatio=2;p.videos[1].source="YouTube";signal(p.videos[0]).outlier'),false);
    assert.equal(run('p.videos[1].source="Instagram";p.videos[0].date=new Date().toISOString();signal(p.videos[0]).outlier'),false);
});

test('Прирост требует двух сравнимых замеров',()=>{
    const run=client();
    run('const at=Date.now(), v={origin:"network",countAt:at,views:16000,samples:[[at-6*36e5,10000],[at,16000]]}');
    assert.equal(run('growth(v).speed'),1000);
    for(const prop of ['views:10','samples:[]','origin:"archive"','countAt:at-25*36e5']){
        assert.equal(run('growth({...v,'+prop+'})'),null);
    }
});

test('CSV с кавычками, пустые поля, отбрасывание дублей и вредных адресов',()=>{
    const run=client();
    const data='\uFEFFurl;title;likes;comments\r\nhttps://instagram.com/reel/Some123/;"";0;\r\n' +
        'https://www.instagram.com/reel/Some124/;"А;Б";;55';
    run('const entries=parseTable('+JSON.stringify(data)+');appendManual(p,entries);appendManual(p,entries)');
    assert.equal(run('p.videos.length'),10);
    assert.equal(run('p.videos[0].likes'),0);
    assert.equal(run('p.videos[0].comments'),null);
    assert.equal(run('p.videos[1].title'),'А;Б');
    assert.throws(()=>run('appendManual(p,[{url:"javascript:alert(1)"}])'));
    assert.throws(()=>run('appendManual(p,[{url:"https://instagram.com.evil.invalid/"}])'));
    assert.throws(()=>run('parseTable("url,title\\nx")'));
});

test('Ручное добавление во время поиска и сохранение своего сценария',async()=>{
    const run=client();
    await run('api("create",{topic:"Керамика",translate:false})');
    await run('api("add",{url:"https://instagram.com/reel/Some345/",title:"<b>Тест</b>"})');
    await new Promise(res=>setImmediate(res));
    assert.equal(run('memory.projects.at(-1).videos.length'),1);
    assert.match(run('cards();$("#cards").innerHTML'), /&lt;b&gt;/);
    await run('pin(0)');
    assert.equal(run('Object.keys(JSON.parse(localStorage.getItem(STORE)).projects.at(-1).saved).length'),1);
});

test('Рейтинг не превращает пропуски в нули и использует недавнюю выборку',()=>{
    const run=client();
    run(`const d=new Date().toISOString(), data=[{views:9999,likes:null,date:d},
      {views:null,likes:500,date:"2016-02-02"},
      {views:null,likes:4,date:d},{views:null,likes:19,date:d}]`);
    assert.equal(run('rankedGroup(data).metric'),'likes');
    assert.equal(run('rankedGroup(data).ordered[0].likes'),19);
    assert.equal(run('rankedGroup(data).ordered.length'),2);
    assert.equal(run('rankedGroup(data.slice(0,2))'),null);
    assert.equal(run('rankedGroup([{views:0},{views:0}])'),null);
    assert.equal(run('rankedGroup([{views:6},{views:8}]).useRecent'),false);
    assert.equal(run('sheetURL("../projects.json")'),'');
    assert.match(run('filmCount({likes:1000,approximate:["likes"]},"likes")'),/^≈/);
});
