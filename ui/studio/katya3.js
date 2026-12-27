/* Студия YaPro_Katya_3: раздел «О программе» (сводка по компьютеру, сети, мессенджерам и обновлениям карточками),
   свой сервер моделей (подключение по адресу и порту) — и запуск студии: обработчик события hello.
   Облако «мозг Кати», талеры, пополнение и вход в аккаунт сайта вырезаны: облачные карточки и обработчики убраны,
   от них остались только пустые заглушки cloudFill/dkAccFill — их зовут другие файлы студии.
   Файлы студии подключаются по порядку из ui/settings.html и делят одну глобальную область; этот файл последний, поэтому
   всё, что нужно всем разделам при старте, — здесь: core.on("hello") раздаёт снимок состояния ядра (S, personas,
   пресеты, голоса) функциям всех файлов, а bindFields() в конце вешает обработчики на поля data-k.
   hello приходит при каждом переподключении к ядру — обработчик должен выдерживать повторный запуск.
   Команды ядра: device, sync_*, update_*, av_*, net*, probe_server, phone_config. */
/* ---------- «О программе»: всё о компьютере и связи на одной странице ----------
   DW — последние ответы ядра по каждой карточке; dwRender() рисует всё из DW, dwLoad(full) обновляет DW
   (full — «Проверить всё»: заново спросить сеть и антивирус). dwSet — значок состояния карточки. */
const DW = { acc: null, cloud: null, dev: null, av: null, tg: null, mx: null, upd: null, kb: null, checked: {} };
const dwSet = (id, cls, text) => { const e = $("#dws-" + id); if (!e) return; e.className = "dws " + (cls || ""); e.textContent = text; };
function dwSyncRender() {
  const s = DW.sync; if (!s) return;
  const t = s.at ? new Date(s.at * 1000) : null, devs = (s.devices || []).map(d => d.name).filter(Boolean);
  $("#dw-sync-on").checked = !!s.on; $("#dw-sync-on").disabled = !s.available;
  $("#dw-sync-via").textContent = s.available ? "по " + s.via : "синхронизация через облако Кати отключена";
  $("#dw-sync-now").disabled = !s.available || !s.on;
  $("#dw-sync-st").textContent = !s.available ? "" : !s.on ? "выключено" : s.ok === false ? s.error
    : t ? `в ${t.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })}` + (devs.length ? ` · ещё: ${devs.join(", ")}` : " · других устройств пока нет") : "первая — в течение минуты";
  dwSet("sync", !s.available || !s.on ? "" : s.ok === false ? "bad" : s.ok ? "ok" : "", !s.available ? "нет входа" : !s.on ? "выключена" : s.ok === false ? "ошибка" : s.ok ? "работает" : "—");
  // шифрование на устройстве: включено, ждём ключ от своего устройства или выключено
  const e = s.e2e || {};
  $("#dw-e2e").checked = !!e.on; $("#dw-e2e").disabled = !s.available || !s.on;
  $("#dw-e2e-why").textContent = e.on ? "Включено: в облаке — только шифротекст; ключ — у ваших устройств. Новое устройство получит его само, когда эти будут на связи."
    : e.remote && !e.key ? `Ваши данные зашифрованы на другом устройстве — жду ключ от него (оно должно быть включено и на связи)${e.locked ? `; пока не открыто записей: ${e.locked}` : ""}.`
    : "Заметки, дела, деньги и память уходят в облако уже зашифрованными — ключ знают только ваши устройства, сервер katya3.pro их не прочитает. Включите на одном — остальные получат ключ сами.";
}
$("#dw-e2e").onchange = async (ev) => {
  const on = ev.target.checked;
  if (!on && !await ask("Выключить шифрование на этом компьютере? Свои изменения он снова будет отправлять открытыми. На других устройствах выключите отдельно.")) { ev.target.checked = true; return; }
  ev.target.disabled = true;
  DW.sync = await core.call("sync_e2e", { on }).catch(x => (toast(x.message), DW.sync)); dwSyncRender();
};
$("#dw-sync-on").onchange = async (e) => { DW.sync = await core.call("sync_set", { on: e.target.checked }).catch(x => (toast(x.message), DW.sync)); dwSyncRender(); };
$("#dw-sync-now").onclick = async (e) => { e.target.disabled = true; $("#dw-sync-st").textContent = "синхронизирую…";
  DW.sync = await core.call("sync_now").catch(x => (toast(x.message), DW.sync)); dwSyncRender(); };
function dwRender() {
  dwSyncRender();
  const d = DW.dev;
  // мессенджеры
  const tg = DW.tg || {}, mx = DW.mx || {};
  $("#dw-tg").textContent = tg.paired ? `подключён: @${tg.bot}` : tg.connected ? "ждёт «Запустить» в Telegram" : "не подключён";
  $("#dw-mx").textContent = mx.paired ? "подключён" + (mx.bot ? ": " + mx.bot : "") : mx.connected ? "ждёт «Начать» в MAX" : "не подключён";
  $("#dw-tg-go").textContent = tg.paired ? "Настроить" : "Подключить"; $("#dw-mx-go").textContent = mx.paired ? "Настроить" : "Подключить";
  dwSet("chat", tg.paired || mx.paired ? "ok" : tg.connected || mx.connected ? "warn" : "", [tg.paired && "Telegram", mx.paired && "MAX"].filter(Boolean).join(" и ") || (tg.connected || mx.connected ? "ждут подтверждения" : "не подключены"));
  // компьютер
  if (d) {
    $("#dw-pc-kv").innerHTML = `<span>Память</span><div>${d.ram} ГБ${d.free ? ` (свободно ${d.free})` : ""}</div><span>Процессор</span><div>${d.cores} ${plural(d.cores, "ядро", "ядра", "ядер")}</div>`
      + `<span>Распознавание</span><div>${{ gigaam: "GigaAM (точное, тяжёлое)", vosk: "Vosk (лёгкое)" }[d.stt] || d.stt}</div><span>Голос</span><div>${{ vosk: "Vosk TTS", piper: "Piper (лёгкий)", espeak: "системный", off: "выключен" }[d.tts] || d.tts}</div>`;
    $("#dw-light").checked = !!d.light;
    $("#dw-pc-adv").textContent = d.advice || (d.level === "ok" ? "Мощности хватает — всё работает на этом компьютере." : "");
    dwSet("pc", d.level === "ok" ? "ok" : "warn", d.level === "ok" ? "мощности хватает" : d.level === "very_weak" ? "очень слабый" : "слабый");
    const weak = d.level !== "ok", tight = !!(d.mem && d.mem.tight);
    $("#dw-weak").style.display = weak || tight ? "" : "none";
    if (tight && !weak) $("#dw-weak").innerHTML = `<b>Сейчас не хватает памяти</b><p>${escH(d.mem.text || "Открыто много других программ — окна и голос могут тормозить. Закройте лишнее.")}</p>`;
    if (tight) dwSet("pc", "warn", "мало свободной памяти");
    if (weak) $("#dw-weak").innerHTML = `<b>На этом компьютере мало мощности (${escH(d.why)})</b><p>${d.light ? "Включён лёгкий режим — ассистент работает, но распознаёт речь попроще." : "Ассистент может тормозить. Включите ниже лёгкий режим — или выберите модель полегче в разделе «Мозг»."}</p>`;
    $("#dw-dot").classList.toggle("on", weak || tight);
  }
  // антивирус
  const av = DW.av;
  $("#dwc-av").style.display = av && av.supported ? "" : "none";
  if (av && av.supported) {
    const m = av.main || {}, adv = av.advice || {};
    $("#dw-av-text").textContent = (av.products || []).length ? `Установлен: ${(av.products || []).map(p => p.name + (p.on ? "" : " (выключен)")).join(", ")}.` + (av.missing.length ? " Часть файлов Катю пропала — похоже, антивирус убрал их в карантин." : " Если он мешает Катя (ложная тревога), добавьте папку в исключения:")
      : "Если антивирус мешает Катя (ложная тревога), добавьте папку в исключения:";
    $("#dw-av-path").textContent = (av.paths || [])[0] || "";
    $("#dw-av-steps").innerHTML = (adv.steps || []).slice(0, 3).map(x => `<li>${escH(x)}</li>`).join("");
    $("#dw-av-ex").style.display = adv.auto ? "" : "none";
    dwSet("av", av.missing.length ? "bad" : "ok", av.missing.length ? "убрал файлы" : (m.name || "в порядке"));
  }
  // сеть: только свой прокси; прокси Кати и запасной путь (их давал сайт) больше не показываем
  const n = DW.net;
  if (n) {
    const px = $("#dw-px");
    if (document.activeElement !== px && !px.dataset.dirty) px.value = n.proxy || "";
    const hide = (el) => { const sw = el && el.closest(".switch"); if (sw) sw.style.display = "none"; };
    if ($("#dw-px-dw")) { $("#dw-px-dw").checked = false; hide($("#dw-px-dw")); }
    if ($("#dw-rv")) { $("#dw-rv").checked = false; hide($("#dw-rv")); }
    if ($("#dw-web")) { $("#dw-web").checked = false; hide($("#dw-web")); }
    if ($("#dw-rv-hint")) $("#dw-rv-hint").textContent = "";
    if ($("#dw-rv-hint")) $("#dw-rv-hint").dataset.state = "";
    const ck = n.check, viaOk = ck && ck.proxy && ck.proxy[0], dirOk = ck && ck.direct[0];
    if (ck) { $("#dw-net-res").className = "res " + (dirOk || viaOk ? "ok" : "bad"); $("#dw-net-res").textContent = ck.advice; }
    if (ck) dwSet("net", ck.proxy ? (viaOk ? "ok" : "bad") : (dirOk ? "ok" : "bad"), ck.proxy ? (viaOk ? "через прокси" : "прокси не работает") : (dirOk ? "напрямую" : "нет соединения"));
    else dwSet("net", n.on ? "ok" : "", n.on ? "через прокси" : "напрямую");
    if (n.sys_socks4 && !(ck && (dirOk || viaOk))) { $("#dw-net-res").className = "res"; $("#dw-net-res").textContent = n.sys_socks4; }   // прокси Windows — SOCKS4
  }
  // обновления
  const u = DW.upd;
  if (u) {
    const dl = u.downloading;
    $("#dw-upd-text").textContent = u.available ? `Доступна версия ${u.available.version} — уже скачана.` : dl ? `Скачиваю ${dl.version} — ${dl.pct | 0} %${dl.from ? " (с " + dl.from + ")" : ""}`
      : `YaPro_Katya_3 ${u.current}` + (u.error ? ` · не проверилось: ${u.error}` : u.checked ? " — последняя версия." : "");
    $("#dw-upd-open").style.display = u.available ? "" : "none";
    dwSet("upd", u.available ? "warn" : dl ? "run" : u.error ? "bad" : "ok", u.available ? "есть новая" : dl ? "скачиваю" : u.error ? "ошибка" : "последняя");
  }
  // свёрнутый блок «Компьютер, сеть, антивирус и обновления»: в заголовке — их метки; что-то не так — раскрывается сам
  // (если человек сам его не сворачивал)
  const tech = ["pc", "net", "upd"].concat(av && av.supported ? ["av"] : []), more = $("#dw-more");
  const techBad = tech.filter(k => / (bad|warn)/.test($("#dws-" + k).className));
  $("#dw-more-sum").innerHTML = (techBad.length ? techBad : tech).map(k => $("#dws-" + k)).filter(e => e.textContent.trim() && e.textContent !== "—")
    .map(e => `<span class="${escH(e.className)}">${escH(e.textContent)}</span>`).join("");
  if (techBad.length && !more.dataset.user) more.open = true;
  const cards = ["chat", "pc", "net", "upd"].concat(av && av.supported ? ["av"] : []);
  const okN = cards.filter(k => ($("#dws-" + k).className || "").includes(" ok")).length, badN = cards.filter(k => ($("#dws-" + k).className || "").includes(" bad")).length;
  $("#dw-sum").textContent = DW.checked.at ? `Работает ${okN} из ${cards.length}` + (badN ? ` · требует внимания: ${badN}` : "") + ` · проверено в ${new Date(DW.checked.at).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })}` : "";
}
async function dwLoad(full) {
  const tasks = [core.call("device").then(x => DW.dev = x), core.call("sync_status").then(x => DW.sync = x), core.call("update_status").then(x => DW.upd = x)];
  if (!DW.av || full) tasks.push(core.call("av_status").then(x => DW.av = x));
  // net_check — медленная проверка соединения; без full оставляем её прошлый результат
  tasks.push(core.call(full ? "net_check" : "net").then(x => DW.net = full || !DW.net || !DW.net.check ? x : Object.assign(x, { check: DW.net.check })));
  await Promise.all(tasks.map(t => t.catch(() => {})));
  if (full) DW.checked.at = Date.now();
  dwRender();
}
$("#dw-px").oninput = () => { $("#dw-px").dataset.dirty = "1"; };
$("#dw-px").onkeydown = (e) => { if (e.key === "Enter") $("#dw-px-save").click(); };
$("#dw-px-save").onclick = async (ev) => {
  const b = ev.target, res = $("#dw-net-res"), v = $("#dw-px").value.trim();
  b.disabled = true; res.className = "res"; res.textContent = v ? "проверяю, открывается ли katya3.pro через этот прокси…" : "выключаю прокси…";
  try { DW.net = await core.call("net_proxy", { proxy: v }); $("#dw-px").dataset.dirty = ""; dwRender(); }
  catch (e) { res.className = "res bad"; res.textContent = e.message; dwSet("net", "bad", "не сохранён"); }
  b.disabled = false;
};
$("#dw-px-dw").onchange = async (ev) => {
  const on = ev.target.checked, res = $("#dw-net-res");
  ev.target.disabled = true; res.className = "res"; res.textContent = on ? "получаю прокси с katya3.pro и проверяю…" : "выключаю…";
  try { DW.net = await core.call("net_katya3", { on }); dwRender();
        if (on && DW.net.katya3_off) { res.className = "res"; res.textContent = "прокси Кати сейчас не раздаётся. Если провайдер блокирует katya3.pro — укажите свой прокси в поле выше (HTTP или SOCKS5)."; } }
  catch (e) { res.className = "res bad"; res.textContent = e.message; }
  ev.target.disabled = false;
};
$("#dw-web").onchange = (ev) => save({ net: { web_via: ev.target.checked } });
$("#dw-rv").onchange = async (ev) => {
  const on = ev.target.checked; ev.target.disabled = true;
  try { DW.net = Object.assign(DW.net || {}, await core.call("net_reserve", { on })); dwRender(); }
  catch (e) { $("#dw-net-res").className = "res bad"; $("#dw-net-res").textContent = e.message; }
  ev.target.disabled = false;
};
core.on("account", e => { DW.acc = e.account; DW.kb = null; if ($("#p-dw").classList.contains("cur")) dwLoad(); });
core.on("telegram", e => { DW.tg = e; dwRender(); });
core.on("max", e => { DW.mx = e; dwRender(); });
core.on("device", e => { DW.dev = e; dwRender(); });
core.on("update", e => { DW.upd = e.update; if (e.update && $("#p-dw").classList.contains("cur")) dwRender(); });   // ход скачивания
$("#dw-check").onclick = async (ev) => {
  ev.target.disabled = true; $("#dw-sum").textContent = "проверяю…";
  ["chat", "pc", "net", "upd", "av"].forEach(k => dwSet(k, "run", "проверяю…"));
  try {
    await core.call("update_check").then(x => DW.upd = x).catch(() => {});
    await dwLoad(true);
  } finally { ev.target.disabled = false; dwRender(); }
};
window.studioGo = (p) => {
  // «wxcity» (15.12): «смени город для погоды» голосом — «Главная» → «Утро с Катей», поиск города открыт
  if (p === "wxcity") {
    window.MN_FORCE = true; ($('nav button[data-p="home"]') || { click() {} }).click();
    return setTimeout(() => { if (typeof mnLoad === "function" && !$("#mn-cedit") && !$("#mn-city")) mnLoad();
      const o = $("#mn-open"); if (o) o.click();                     // «Утро» свёрнуто на сегодня — раскрыть
      setTimeout(() => { const e = $("#mn-cedit"); if (e) e.click(); const i = $("#mn-city"); if (i) { i.scrollIntoView({ block: "center" }); i.focus(); } }, 500); }, 400);
  }
  // «plg:<id>» (26.11): событие плагина на «Пульте» или в виджете — сразу страница плагина
  if (/^plg:[\w-]+$/.test(String(p || "")) && typeof hmOpen === "function") return hmOpen(String(p));
  // «insight:<id>» (12.11): весточка Радара в виджете — сразу материал в «читалке» Радара
  const m = /^insight:([\w-]+)$/.exec(String(p || "")); if (m) p = "insight";
  const sb = /^sites-blog:([\w-]+)$/.exec(String(p || "")); if (sb) p = "sites";      // 0.93: черновик статьи — сразу «Статьи» сайта
  // «close:<pid>» (владелец 01.12: «нажатие никуда не вело»): сообщение близкого в виджете или на «Пульте» — сразу его переписка
  const cp = /^close:([\w-]+)$/.exec(String(p || "")); if (cp) p = "close";
  ($(`nav button[data-p="${p}"]`) || { click() {} }).click();
  if (m) setTimeout(() => window.rdRead && rdRead(m[1]), 250);
  if (sb && typeof stOpen === "function") setTimeout(() => stOpen(sb[1]).then(() => stTab("blog")), 300);
  if (cp && typeof clOpen === "function") setTimeout(() => clOpen(cp[1]), 300);
};
$("#dw-light").onchange = async (e) => { const on = e.target.checked;
  try { const r = await core.call("device_light", { on }); DW.dev = r; toast(on ? "Лёгкий режим включён" : "Лёгкий режим выключен" + (r.done && r.done.length ? ": " + r.done.join(", ") : "")); }
  catch (x) { e.target.checked = !on; toast(x.message); } dwRender(); };
$("#dw-more > summary").addEventListener("click", () => { $("#dw-more").dataset.user = "1"; });
const dwGoCard = (id) => { $('nav button[data-p="connect"]').click(); setTimeout(() => $(id).scrollIntoView({ behavior: "smooth", block: "start" }), 150); };
$("#dw-tg-go").onclick = () => dwGoCard("#tg-box");
$("#dw-mx-go").onclick = () => dwGoCard("#mx-box");
$("#dw-av-copy").onclick = async () => { const p = (DW.av && DW.av.paths || [])[0] || ""; let okc = false;
  // в окне pywebview буфер обмена страницы бывает недоступен — тогда копирует ядро (av_copy)
  try { await navigator.clipboard.writeText(p); okc = true; } catch (e) { okc = !!(await core.call("av_copy").catch(() => null) || {}).ok; }
  $("#dw-av-res").className = okc ? "res ok" : "res"; $("#dw-av-res").textContent = okc ? "Путь скопирован — вставьте его в антивирусе (Ctrl+V)." : "Выделите путь выше и скопируйте (Ctrl+C)."; };
$("#dw-av-ex").onclick = async () => { const r = $("#dw-av-res");
  const x = await core.call("av_exclude").catch(e => ({ error: e.message }));
  r.className = x && x.ok ? "res ok" : "res bad"; r.textContent = x && x.ok ? "Открыла настройки Защитника. «Исключения» → «Добавить исключение» → «Папка» → Ctrl+V (путь уже скопирован)." : (x && x.error) || "Не получилось открыть настройки Защитника — Пуск → «Безопасность Windows»."; };
$("#dw-upd-go").onclick = () => { dwSet("upd", "run", "проверяю…"); core.call("update_check").then(u => { DW.upd = u; dwRender(); }).catch(e => toast(e.message)); };
$("#dw-upd-open").onclick = () => $('nav button[data-p="about"]').click();
async function dwQr() {
  try { const c = await core.call("phone_config"); $("#dw-qr").innerHTML = qrSvg(c.apk); } catch (e) { $("#dwc-phone").style.display = "none"; }
}

/* Облако «мозг Кати», талеры и пополнение вырезаны. Здесь остались только имена, которые зовут другие файлы студии:
   cloudFill зовут company.js и core.js, dkAccFill — connect.js. Карточки облака и плитки с ключом dw-… в разметке больше нет. */
function cloudFill(c) {
  DW.cloud = null;
  const card = $("#cloud-card"), chip = $("#nav-cloud");
  if (card) card.style.display = "none";
  if (chip) chip.style.display = "none";
  if (typeof dkAccFill === "function") dkAccFill();
}
function dkAccFill() { const box = $("#dk-acc"); if (box) box.innerHTML = ""; }
const dvGo = (code) => { const b = document.querySelector('nav button[data-p="devices"]'); if (b) b.click(); if (code) setTimeout(() => { const g = $("#dv-give-go"); if (g && !g.disabled) g.click(); }, 600); };
/* ---------- свой сервер: адрес и порт ----------
   probe_server сам определяет, что отвечает по адресу (протокол, base_url, список моделей); профиль создаётся
   с disable_thinking, как пресет vLLM: модели с «размышлениями» (Qwen3 и подобные) иначе долго молчат перед ответом. */
let svFound = null;
$("#sv-go").onclick = async (ev) => {
  const r = $("#sv-res"); $("#sv-found").style.display = "none"; r.className = "res"; r.textContent = "ищу сервер…"; ev.target.disabled = true;
  try {
    svFound = await core.call("probe_server", { address: $("#sv-host").value, port: $("#sv-port").value });
    $("#sv-what").textContent = `Нашёл: ${svFound.server}`; r.textContent = "";
    $("#sv-model").innerHTML = ""; svFound.models.forEach(m => { const o = document.createElement("option"); o.value = o.textContent = m; $("#sv-model").appendChild(o); });
    $("#sv-model").value = svFound.model; $("#sv-found").style.display = "";
  } catch (e) { r.className = "res bad"; r.textContent = e.message; }
  ev.target.disabled = false;
};
$("#sv-host").onkeydown = $("#sv-port").onkeydown = (e) => { if (e.key === "Enter") $("#sv-go").click(); };
$("#sv-use").onclick = async () => {
  const id = uid(), host = $("#sv-host").value.trim().replace(/^https?:\/\//, "").replace(/[:/].*$/, "");
  S.llm.profiles[id] = { name: `Сервер ${host} — ${$("#sv-model").value}`, kind: svFound.kind, base_url: svFound.base_url,
                         api_key: "", model: $("#sv-model").value, disable_thinking: true };
  await save({ llm: { profiles: S.llm.profiles, active: id } });
  renderProfiles(); $("#sv-found").style.display = "none";
  $("#sv-res").textContent = "";
  await wizardCheck(id);
};

let S_presets = {}, S_voices = {}, S_fx = [];
/* «Подключение»: календари, умный дом (Яндекс, Home Assistant), коды для телефона — при первом открытии раздела (03.11) */
function connLoad() {
  core.call("cal_list").then(csFill).catch(() => {});
  core.call("home_get").then(shFill).catch(() => {});
  core.call("ha_get").then(haFill).catch(() => {});
  phFill();
}
secLazy("connect", connLoad);
/* оценка ядра «слабый компьютер» (device.level) — повод для «Облегчённого вида» в положении «сам» */
function liteDevice(x) { if (x && x.level && x.level !== "ok") liteAuto(x.why ? "слабый компьютер: " + x.why : "слабый компьютер"); }
core.on("hello", d => {
  S = d.settings; personas = d.personas; active = d.persona; S_presets = d.presets; S_voices = d.piper_voices; S_fx = d.voice_fx || [];
  $("#conn").classList.add("ok"); $("#conn span").textContent = "ядро на связи";
  $("#presets").innerHTML = ""; Object.entries(S_presets).forEach(([k, p]) => { const b = document.createElement("button"); b.className = "chip"; b.textContent = "+ " + p.name; b.onclick = () => addProfile(k); $("#presets").appendChild(b); });
  // №834: сначала масштаб, тема и видимые разделы (refreshStatic) — сбой отрисовки персонажей или профилей не должен
  // оставлять студию в чужом масштабе и с лишними пунктами меню до первого изменения настроек
  for (const f of [refreshStatic, renderPersonas, renderProfiles, () => renderStatus(d.status), fillNamePick])
    try { f(); } catch (e) { console.error(e); if (typeof jsErr === "function") jsErr("studio hello: " + (e && e.stack || e)); }
  renderCurrent();
  // раздел, открытый до связи с ядром (по #адресу или кликом), получает свои данные только теперь — кликаем снова
  const curNav = $("nav button.cur");
  if (curNav && ["skills", "hands", "sound", "about", "folder", "voice", "tasks", "me", "memory", "reminders", "calendar", "safety", "close"].includes(curNav.dataset.p)) curNav.click();
  renderUpdate(d.update);
  renderAccount(d.account);
  mlFill(d.mail);
  tgFill(d.telegram); mxFill(d.max);
  DW.acc = d.account; DW.tg = d.telegram; DW.mx = d.max; DW.upd = d.update;
  core.call("device").then(x => { DW.dev = x; dwRender(); liteDevice(x); }).catch(() => {});
  obFill(d.obsidian);
  if (secSeen("connect")) connLoad();               // календари, умный дом, телефон — при первом открытии «Подключения» (secLazy ниже)
  if (secSeen("voice")) loadVosk();                 // голоса Vosk — когда открыли «Голос» или «Персонажей»
  studioLite();
  secHello();
  const q = dwQuery();
  // перенос настроек: ждущий в ядре импорт, файл (?import=) или адрес (?address=) из ссылки; нет ни модели, ни
  // #раздела — сразу в «Мозг», без модели ассистент не отвечает
  if (d.pending_import) showPreview(d.pending_import);
  else if (q.get("import")) preview({ path: q.get("import") });
  else if (/^katya3:\/\/close/.test(q.get("address") || "")) {       // ссылка-приглашение в «Близкие» (браузер → katya3://close?t=…)
    $('nav button[data-p="close"]').click(); $("#cl-link").value = q.get("address"); $(".cl-add").open = true; setTimeout(clAccept, 600); }
  else if (q.get("address")) { $("#c-addr").value = q.get("address"); preview({ address: q.get("address") }); }
  else if (q.get("note") && !DW.noteShown) { DW.noteShown = true; ntGoto(q.get("note")); }    // заметка из окна напоминания
  else if (!DW.hashLoaded && location.hash === "#wxcity") { DW.hashLoaded = true; setTimeout(() => window.studioGo("wxcity"), 300); }
  else if (!DW.hashLoaded && /^#(?:plg|close|insight):[\w-]+$/.test(location.hash)) { DW.hashLoaded = true; setTimeout(() => window.studioGo(location.hash.slice(1)), 300); }
  else if (!S.llm.active && !location.hash) $('nav button[data-p="brain"]').click();
  // владелец 17.11: «из блокнота „Всё облако — в студии“ — „Мои файлы“ пустые, а через другой раздел — всё есть». Студию
  // открыли сразу на разделе (#docs): кнопку раздела нажали при загрузке, ещё до связи с ядром (S нет — данные раздела не
  // грузились) — после первой связи нажимаем её ещё раз
  else if (!DW.hashLoaded && /^#[\w-]+$/.test(location.hash) && $(`nav button[data-p="${location.hash.slice(1)}"]`)) {
    DW.hashLoaded = true; $(`nav button[data-p="${location.hash.slice(1)}"]`).click(); }
  wlcBoot(d);
})
.on("offline", () => { $("#conn").classList.remove("ok"); $("#conn span").textContent = "нет связи с ядром"; })
.on("voices", () => { if (secSeen("voice") || secSeen("personas")) loadVosk(); })
.on("persona", e => { active = e.persona; renderPersonas(); })
.on("personas", e => { personas = e.personas; renderPersonas(); fillNamePick(); })
.on("settings", e => { S = e.settings; refreshStatic(); renderCurrent(); profilesSync(); studioLite(); renderStatus(); })   // GitHub #18 (24.10); №513 — строка «Сейчас» в «Слухе»
.on("mcp", e => { if ($("#p-skills").classList.contains("cur")) renderMcp(e.status); })
.on("status", e => renderStatus(e.status));
bindFields();

/* №530 (04.11): последняя строка этого файла выполнилась — обработчик «hello» студии на месте (studio/core.js проверяет) */
window.__studioReady = true;
