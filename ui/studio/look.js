/* Студия → «Оформление»: тема виджета (ui.skin) и чем голос отзывается вокруг портрета (ui.voice_fx).
   Карточки — живые образцы: тема — фон, портрет и строка состояния в её цветах; анимация — настоящий облик
   (Katya3Entity) главного персонажа, который «говорит» в выбранной манере. Выбор сохраняется сразу (save), виджет
   получает событие settings и перекрашивается (hud.html applyLook); студия перекрашивается сама (studio/theme.js). */
const LOOK_FX = [
  ["bars", "Лучи", "Полоски вокруг портрета отзываются на голос"],
  ["pulse", "Пульс", "От портрета мягко расходятся круги"],
  ["wave", "Волна", "Живая линия по кругу"],
];
let lookEnts = [];
if (typeof IS_WIN !== "undefined" && IS_WIN && $("#lk-smooth")) $("#lk-smooth").style.display = "none";   // прозрачное окно — только Linux (№234)
if (typeof IS_WIN !== "undefined" && IS_WIN && $("#lk-sharp")) $("#lk-sharp").style.display = "none";     // Wayland — только Linux (№442)

function loadLook() {
  const ui = (S && S.ui) || {};
  const skin = window.katya3SkinPick ? katya3SkinPick(ui.skin, ui.skin_auto === true).id : "brand";   // «каждый день новая» — отмечена сегодняшняя
  const fx = LOOK_FX.some(x => x[0] === ui.voice_fx) ? ui.voice_fx : "bars";
  const p = personas.find(x => x.id === "katya") || personas.find(x => x.id === active) || personas[0] || {};
  const img = p.avatar_url || "";
  const esc = (t) => String(t).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const skins = window.KATYA3_SKINS || [], groups = [...new Set(skins.map(x => x.group))];
  $("#lk-skins").innerHTML = groups.map(g => `<div class="lk-group">${esc(g)}</div><div class="lk-grid">` + skins.filter(x => x.group === g).map(x => `<button class="lk ${x.id === skin ? "on" : ""}" data-skin="${x.id}">
      <div class="lk-prev skin-${x.id}" style="--persona:${esc(p.color || "#9BD4FF")}"><canvas class="lk-face"></canvas><span class="pl">Ваша очередь</span></div>
      <b>${esc(x.name)}</b><span>${esc(x.sub)}</span></button>`).join("") + `</div>`).join("");
  lookEnts.forEach(e => e.destroy()); lookEnts = [];
  const look = (cv, sk, fx, still) => new Katya3Entity(cv, { style: img && p.style !== "aura" ? "photo" : (p.style || "nexus"), color: p.color || "#9BD4FF",
    image: img || null, live: p.live || "", plate: false, still, tone: (window.katya3Skin ? katya3Skin(sk).tone : "") || "mono", fx,
    head3d: ui.head3d === true && p.head3d === true });
  // образцы фона — тот же облик, что в виджете (живое лицо, край портрета этой темы), неподвижный
  $$("#lk-skins .lk").forEach(b => lookEnts.push(look($("canvas", b), b.dataset.skin, "bars", true)));
  $("#lk-fx").innerHTML = LOOK_FX.map(([id, name, sub]) => `<button class="lk ${id === fx ? "on" : ""}" data-fx="${id}">
      <div class="lk-prev skin-${skin}"><canvas></canvas></div><b>${name}</b><span>${sub}</span></button>`).join("");
  $$("#lk-fx .lk").forEach(b => {
    const e = look($("canvas", b), skin, b.dataset.fx, false);
    e.set({ state: "speaking", level: 0.45 });
    lookEnts.push(e);
  });
  // выбрали тему сами — «Тема — каждый день новая» (окно образов в виджете) выключается, как у образов
  $$("#lk-skins .lk").forEach(b => b.onclick = () => { const wasAuto = (S.ui || {}).skin_auto === true;
    return save({ ui: { skin: b.dataset.skin, skin_auto: false } }).then(async () => {
    if (window.studioSkin) studioSkin(b.dataset.skin);
    if (wasAuto) toast("Тема больше не меняется сама — включить снова можно в окне образов");
    if ((S.ui || {}).plugin_theme) { await lookPtReset(true); toast("Тема из плагина снята — теперь выбранный фон"); }   // выбрали фон — он и виден
    loadLook(); }); });
  faceUi();
  lookPt();
  $$("#lk-fx .lk").forEach(b => b.onclick = () => save({ ui: { voice_fx: b.dataset.fx } }).then(loadLook));
}

/* «Формирование лица»: ползунки черт живого портрета (ui.face; сама геометрия — assets/entities.js, Katya3Face).
   Разметка строится здесь, в JS, а не в settings.html. Каждая правка сразу перерисовывает портреты-образцы
   (Katya3Face.set → refresh), а настройка тихо сохраняется через 350 мс, как «Размер» (zoomSave). */
const FACE_ROWS = [
  ["iris", "Размер глаз", "Крупнее или мельче радужка и зрачок. 100 % — как в оригинале."],
  ["gap", "Расстояние между глазами", "Шире или уже посадка глаз. 100 % — как в оригинале."],
  ["eyeY", "Глаза вверх-вниз", "Плюс — опустить оба глаза, минус — поднять."],
  ["mouthW", "Ширина рта", "Ширина губ и улыбки при речи. 100 % — как в оригинале."],
  ["mouthH", "Высота губ", "Насколько открываются губы, когда Катя говорит. 100 % — как в оригинале."],
  ["mouthX", "Сдвиг рта влево-вправо", "Плюс — правее, минус — левее."],
  ["mouthY", "Сдвиг рта вверх-вниз", "Плюс — ниже, минус — выше."],
];
const FACE_PX = { eyeY: 1, mouthX: 1, mouthY: 1 };
const FACE_PRESETS = [
  ["soft", "Мягче черты", { iris: 1.08, gap: 1.03, mouthW: 0.96, mouthH: 0.95 }],
  ["wide", "Глаза пошире", { iris: 1.2, gap: 1.08 }],
  ["warm", "Тёплый взгляд", { tint: "#ffd27a" }],
];
const FACE_TINT0 = "#9bd4ff";
let faceT = 0, faceReady = false;
function faceShow(k, v) { return FACE_PX[k] ? ((+v > 0 ? "+" : "") + (+v) + " px") : Math.round(v * 100) + " %"; }
function faceSync() {
  const F = window.Katya3Face, box = $("#lk-face"); if (!F || !box) return;
  const f = F.get();
  for (const [k] of FACE_ROWS) {
    const r = $('input[data-f="' + k + '"]', box), o = $('output[data-v="' + k + '"]', box);
    if (r && document.activeElement !== r) r.value = f[k];
    if (o) o.textContent = faceShow(k, f[k]);
  }
  const c = $('input[data-f="tint"]', box);
  if (c && document.activeElement !== c) c.value = f.tint || FACE_TINT0;
}
function faceStore(f, label) {
  const F = window.Katya3Face; if (!F) return;
  const n = F.norm(f);
  if (S) { S.ui = S.ui || {}; S.ui.face = n; }
  F.set(n);
  faceSync();
  clearTimeout(faceT);
  faceT = setTimeout(() => save({ ui: { face: n } }, true).then(() => { if (label) toast(label); }), 350);
}
function faceUi() {
  const F = window.Katya3Face; if (!F || !$("#p-look")) return;
  if (faceReady) { faceSync(); return; }
  const anchor = $("#zm") || $("#lk-pt"); if (!anchor) return;
  const rows = FACE_ROWS.map(([k, name, hint]) => `<div class="zm-row"><div class="zm-l"><b>${name}</b><span>${hint}</span></div>
    <div class="zm-ctl"><input type="range" data-f="${k}" min="${F.LIM[k][0]}" max="${F.LIM[k][1]}" step="${FACE_PX[k] ? 1 : 0.01}" aria-label="${name}"><output data-v="${k}"></output></div></div>`).join("");
  const tint = `<div class="zm-row"><div class="zm-l"><b>Цвет глаз</b><span>Оттенок радужки для образов, у которых нет своих файлов глаз; у образов с готовыми глазами цвет остаётся их собственным.</span></div>
    <div class="zm-ctl"><input type="color" data-f="tint" aria-label="Цвет радужки" style="width:46px;height:30px;padding:0;border:0;border-radius:8px;background:none;cursor:pointer"><button class="btn small ghost" id="lk-face-tint-off">Без своего цвета</button></div></div>`;
  const presets = FACE_PRESETS.map(([id, name]) => `<button class="btn small ghost" data-preset="${id}">${name}</button>`).join("");
  anchor.insertAdjacentHTML("afterend", `<h2>Формирование лица</h2><div class="zm" id="lk-face">${rows}${tint}
    <div class="zm-prev"><div class="cl-m"><div class="tx">Черты живого портрета: настройка сразу видна и здесь, и в виджете.</div></div>
    <div class="zm-ctl">${presets}<button class="btn small ghost" id="lk-face-reset">Как в оригинале</button></div></div></div>`);
  const box = $("#lk-face");
  box.oninput = (e) => {
    const k = e.target.dataset.f; if (!k) return;
    const f = F.get();
    if (k === "tint") f.tint = e.target.value; else f[k] = +e.target.value;
    faceStore(f);
  };
  box.onclick = (e) => {
    const b = e.target.closest ? e.target.closest("button") : null; if (!b) return;
    if (b.id === "lk-face-reset") { faceStore(null, "Лицо — как в оригинале"); return; }
    if (b.id === "lk-face-tint-off") { const f = F.get(); f.tint = ""; faceStore(f, "Цвет глаз — как в оригинале"); return; }
    const pre = FACE_PRESETS.find(x => x[0] === b.dataset.preset);
    if (pre) faceStore(Object.assign({}, F.DEF, pre[2]), "Лицо: " + pre[1]);
  };
  faceReady = true;
  F.set(((S && S.ui) || {}).face || null);      // в студии лицо подхватываем из настроек сразу
  faceSync();
}

/* «Размер»: масштаб интерфейса (ui.zoom) и текста (ui.text) — assets/zoom.js. Текст меняется сразу, пока тянете
   ползунок; масштаб — когда отпустили (иначе страница уезжает из-под курсора). Виджет получает settings и подгоняет
   окно (hud.html → Api.set_zoom). Ctrl + / Ctrl − / Ctrl 0 и Ctrl + колесо — в любом месте студии. */
let zoomT = 0;
function zoomSave(patch, label) {
  clearTimeout(zoomT);
  zoomT = setTimeout(() => save({ ui: patch }, true).then(() => toast(label)), 350);
}
function zoomSet(k, v) {
  const ui = Object.assign({}, (S && S.ui) || {}, Katya3Zoom.get(), { [k]: v });
  const cur = Katya3Zoom.apply(ui);
  zoomSync(cur);
  zoomSave({ [k]: cur[k] }, (k === "zoom" ? "Масштаб " : "Текст ") + Katya3Zoom.pct(cur[k]));
}
function zoomSync(cur) {
  if (!window.Katya3Zoom || !$("#zm-zoom")) return;
  cur = cur || Katya3Zoom.get();
  for (const k of ["zoom", "text"]) {
    const r = $("#zm-" + k);
    if (document.activeElement !== r) r.value = cur[k];
    $("#zm-" + k + "-v").textContent = Katya3Zoom.pct(cur[k]);
  }
}
if (window.Katya3Zoom && $("#zm")) {
  $("#zm-zoom").oninput = (e) => { $("#zm-zoom-v").textContent = Katya3Zoom.pct(+e.target.value); };
  $("#zm-zoom").onchange = (e) => zoomSet("zoom", +e.target.value);
  $("#zm-text").oninput = (e) => zoomSet("text", +e.target.value);
  $$("#zm .zm-b").forEach(b => b.onclick = () => {
    const k = b.dataset.k, d = +b.dataset.d, cur = Katya3Zoom.get()[k];
    zoomSet(k, k === "zoom" ? Katya3Zoom.step(cur, d) : Math.round((cur + d * 0.05) * 100) / 100);
  });
  $("#zm-reset").onclick = () => { Katya3Zoom.apply({ zoom: 1, text: 1 }); zoomSync(); clearTimeout(zoomT); save({ ui: { zoom: 1, text: 1 } }, true).then(() => toast("Обычный размер")); };
  Katya3Zoom.keys(() => Katya3Zoom.get().zoom, z => { zoomSync(); zoomSave({ zoom: z }, "Масштаб " + Katya3Zoom.pct(z) + " · Ctrl 0 — обычный"); });
  window.zoomSync = zoomSync;
}

/* Тема из плагина (Creator, 03.11: плагин «Тема оформления» и другие с katya3.theme): какая сейчас и «Сбросить тему» —
   всегда здесь, даже если плагин уже удалили. */
function lookPt() {
  const box = $("#lk-pt"); if (!box) return;
  const t = ((S && S.ui) || {}).plugin_theme;
  box.hidden = !t;
  if (!t) { box.innerHTML = ""; return; }
  const sw = Object.entries(t.vars || {}).filter(([k]) => /^--(accent|ink|panel2?|field|good|bad)$/.test(k)).slice(0, 6)
    .map(([, v]) => `<i style="background:${String(v).replace(/[<>"]/g, "")}"></i>`).join("");
  box.innerHTML = `<span class="lk-pt-sw" aria-hidden="true">${sw}</span><div><b>Сейчас — тема из плагина «${String(t.name || "").replace(/[&<>"]/g, "")}»</b><span>Цвета студии подобраны плагином. Вернуть выбранный ниже фон — «Сбросить тему».</span></div>
    <button class="btn" id="lk-pt-reset">Сбросить тему</button>`;
  $("#lk-pt-reset").onclick = () => lookPtReset();
}
async function lookPtReset(quiet) {
  try { await core.call("plugin_theme", { reset: true }); } catch (e) { if (!quiet) toast(e.message); }
  if (S && S.ui) S.ui.plugin_theme = null;
  if (window.studioPluginTheme) studioPluginTheme(null);
  lookPt();
  if (!quiet) toast("Тема сброшена");
}
window.lookPt = lookPt;
