function settings(){
    const fields = [["name","Название"],["topic","Тема"],["market","Рынок проекта"],
        ["query","Поисковая фраза, включая страну"], ["filming","Подсказка для съёмки"]];
    const inputs = fields.map(([key, label]) =>
        '<label class="field">' + label + '<input id="' + key +
        '" maxlength="' + (key === "filming" ? 180 : 90) + '" value="' +
        esc(p[key]) + '"></label>').join("");
    const interval = [6, 12, 24].map(hours =>
        '<option value="' + hours + '" ' + (hours === (p.interval || 6) ? "selected" : "") +
        '>Каждые ' + hours + (hours === 24 ? " часа" : " часов") + '</option>').join("");
    if (discoveryEnabled()) return sourceWorkspace(inputs,interval);
    let instagram = state.instagram
        ? "Подключён режим проверки профилей. При следующем поиске будут запрошены доступные публикации из списка."
        : "Поиск аккаунтов работает отдельно. Для автоматической проверки их Reels подключите Meta.";
    const settingsForm = `
        <section class="panel">
          <h3>Настройки проекта</h3>
          ${inputs}
          <label class="check"><input id="tr" type="checkbox" ${p.translate?"checked":""}>Переводить запрос через MyMemory</label>
          <label class="check"><input id="auto" type="checkbox" ${p.auto?"checked":""}>Автоматически искать ролики</label>
          <label class="field">Период проверки<select id="interval">${interval}</select></label>
          <div class="split compact">
            <label class="field">Мин. просмотров<input type="number" min="1" step="1" id="minViews" value="${esc(p.minViews??3000)}"></label>
            <label class="field">К норме автора, ×<input type="number" min="1" max="100" step="0.1" id="minRatio" value="${esc(p.minRatio??2)}"></label>
          </div>
          <p class="note">Нужны 10 других роликов этого автора с той же площадки за период от 7 до 120 дней. Скрытые показатели пропускаем.</p>
          <div ${STANDALONE?"hidden":""}>
            <label class="field">Instagram · до 20 имён<textarea id="handles" placeholder="@имя_профиля">${esc((p.handles||[]).join("\n"))}</textarea></label>
            <p class="note">${instagram} Не вводите сюда ключи и пароли.</p>
            <label class="field">YouTube · до 8 ID каналов<textarea id="feeds">${esc(p.feeds.join("\n"))}</textarea></label>
            <p class="note">Введите ID вида UC… по одному в строке. Отслеживается вся лента канала.</p>
          </div>
          ${btn("Сохранить настройки","updateProject()","primary","check")}
        </section>`;
    app.innerHTML = heading("Источники и поиск", p.topic, btn("Добавить ссылку","add()","","link")) +
        '<div class="split">' + settingsForm + `
          <div>
            <section class="panel">
              <h3>Последний поиск</h3>
              <p class="note">${esc(state.offline?"Автономный режим":busy()?"Идёт проверка…":time(p.last))} · ${esc(p.effective || p.query)}</p>
              ${(p.log || []).map(([name, value]) =>
                  '<div class="listrow"><b>' + esc(name) + '</b><small>' +
                  esc(typeof value==="number"?"Найдено — "+value:value) + '</small></div>').join("")}
              <p class="note">${STANDALONE?
                "Оставьте вкладку открытой. Браузер может ограничивать поиск.":
                "Для обновлений оставьте окно программы открытым."}
                При сбое сохраняются предыдущие результаты. Для другой темы создайте новый проект.</p>
            </section>
            <section class="panel">
              <h3>Данные проекта</h3>
              <p class="note">Записи хранятся ${STANDALONE?"в браузере":"на этом компьютере"}. Можно загрузить таблицу со своими ссылками и статистикой. Скачиваемая копия JSON включает сценарии, настройки и ролики текущего проекта.</p>
              <div class="row">${btn("Импорт CSV","csvDialog()","action")}${btn("Скачать JSON","backup()")}</div>
            </section>
            <section class="panel">
              <h3>Откуда данные</h3>
              <p class="note">Dailymotion и PeerTube ищут ролики по запросу. Bluesky помогает найти ссылки на Reels без счётчиков. ${STANDALONE?"YouTube доступен в архиве.":"YouTube загружается из лент каналов."}</p>
              <p class="note">Поисковая фраза передаётся внешним сервисам. Рынок служит ориентиром. Страну автора и платное продвижение нужно проверить отдельно. Файлы монтажа остаются на вашем устройстве.</p>
            </section>
          </div>
        </div>`;
}

async function updateProject(){
    const b = {};
    for(const k of ["name","topic","market","query","filming","feeds","handles"]) b[k] = field(k);
    if(!b.topic || !b.name || !b.query) return toast("Укажите название, тему и запрос");
    const channels = b.feeds.split(/[\s,]+/).filter(Boolean);
    if(channels.length > 8 || channels.some(x=>!/^UC[\w-]{22}$/.test(x))) {
        return toast("Проверьте ID каналов YouTube.");
    }
    b.minViews = Number(field("minViews"));
    b.minRatio = Number(field("minRatio"));
    b.interval = Number(field("interval"));
    if(!/^\d{1,15}$/.test(field("minViews")) || b.minViews < 1 ||
       !(b.minRatio >= 1 && b.minRatio <= 100)) return toast("Проверьте пороги.");
    b.translate = $("#tr").checked;
    b.auto = $("#auto").checked;
    if(await api("update", b, false)){
        go("feed");
        toast("Настройки сохранены");
    }
}

function backup(){
    download("Проект.json", JSON.stringify(p,null,2), "application/json");
}

// Group the source list and the matching criteria separately so the user can
// change a handle without scrolling through shooting and reporting preferences.
function sourceWorkspace(inputs,interval) {
    const feeds=esc((p.feeds||[]).join('\n'));
    const handles=esc((p.handles||[]).join('\n'));
    const log=(p.log||[]).map(([name,value])=>
        `<div class="listrow"><b>${esc(name)}</b><small>${esc(typeof value==="number"?"Найдено — "+value:value)}</small></div>`).join('');
    app.innerHTML=heading('Источники','',btn('Добавить ссылку','add()','','link'))+
      `<div class="source-workspace">
        <div class="settings-form">
          <section><h2>Аккаунты Instagram</h2>
            <label class="field">До 20 аккаунтов, по одному в строке
              <textarea id="handles" spellcheck="false" rows="5" placeholder="@имя_профиля">${handles}</textarea>
            </label>
            <p class="note">${state.instagram?'Meta подключена. При обновлении проверим доступные публикации из списка.':'Чтобы автоматически получать Reels от этих авторов, подключите Meta. Поиск аккаунтов уже доступен.'}</p>
          </section>
          <details><summary>Каналы YouTube</summary>
            <label class="field">До 8 идентификаторов каналов, по одному в строке
              <textarea id="feeds" spellcheck="false" placeholder="UC…">${feeds}</textarea>
            </label>
          </details>
          <details><summary>Проект и запрос для поиска роликов</summary>
            <div class="topic-params">${inputs}</div>
            <label class="check"><input id="tr" type="checkbox" ${p.translate?"checked":""}>Переводить запрос через MyMemory</label>
            <p class="note">Для поиска аккаунтов по другой теме выберите «Новый поиск».</p>
          </details>
          <details><summary>Обновления и порог просмотров</summary>
            <label class="check"><input id="auto" type="checkbox" ${p.auto?"checked":""}>Автоматически искать ролики</label>
            <label class="field">Период проверки<select id="interval">${interval}</select></label>
            <div class="split compact">
              <label class="field">Минимум просмотров<input type="number" min="1" step="1" id="minViews" value="${esc(p.minViews??3000)}"></label>
              <label class="field">К норме автора, ×<input type="number" min="1" max="100" step="0.1" id="minRatio" value="${esc(p.minRatio??2)}"></label>
            </div>
            <p class="note">Сравниваем с медианой просмотров автора на той же площадке. Для расчёта нужно ещё 10 его видео возрастом от 7 до 120 дней.</p>
          </details>
          ${btn("Сохранить настройки","updateProject()","primary","check")}
        </div>
        <aside>
          <section><h2>Данные проекта</h2>
            <p class="note">Проект хранится на этом компьютере. Можно загрузить ролики со статистикой или скачать копию проекта.</p>
            <div class="row">${btn('Импорт CSV','csvDialog()')}${btn('Скачать JSON','backup()','','down')}</div>
          </section>
          <section><h2>Поиск роликов</h2>
            <p class="note">${esc(busy()?'Идёт проверка…':time(p.last))}</p>${log}
            <p class="note">При поиске отправляем запрос в Dailymotion, PeerTube и Bluesky. Для YouTube используем ленты указанных каналов.</p>
          </section>
        </aside>
      </div>`;
}
