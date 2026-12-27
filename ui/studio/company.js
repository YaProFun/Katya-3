/* «Наборы для бизнеса» (было в company.js вместе с «Компанией» и ИИ-балансом; баланс, талеры, места, приглашения и
   «Пополнить» вырезаны — облако Кати и вход в аккаунт сайта отключены).
   Плагины с business: true (data/plugins/<id>/plugin.json) — карточкой в разделе «Компания»: «Подключить» ставит плагин
   и открывает его страницу (там пошаговая настройка), «Открыть» — страница. В меню «Плагины» и в каталоге их нет:
   одно место — «Компания» (окно кошелька компании и общий ИИ-баланс убраны). */
(() => {
const coEsc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const BIZ_PERKS = { cafe: ["QR на каждый стол", "меню и заказ", "официанты в Telegram", "советы Кати гостям", "оценки за вечер"],
  booking: ["ссылка и QR для записи", "только свободное время", "мастерам — записи в Telegram", "клиентам — напоминания", "расписание и неявки"] };
async function coBiz() {
  const box = $("#co-biz"); if (!box) return;
  let list = [];
  try { list = ((await core.call("plugins")) || {}).plugins || []; } catch (e) { list = []; }
  list = list.filter(p => p.business);
  box.hidden = !list.length; if (!list.length) { box.innerHTML = ""; return; }
  box.innerHTML = `<div class="cb-h"><b>Наборы для бизнеса</b><span>Готовое под ваше дело: всё нужное в одном месте, настройка по шагам.</span></div>
    <div class="cb-list">${list.map(p => `<article class="cb-card${p.installed ? " on" : ""}" style="--pc:${coEsc(p.color)}">
      <i class="cb-ic" aria-hidden="true">${coEsc(p.icon)}</i>
      <div class="cb-t"><b>${coEsc(p.name)}</b><span>${coEsc(p.tagline)}</span>
        <ul>${(BIZ_PERKS[p.id] || []).map(x => `<li>${coEsc(x)}</li>`).join("")}</ul></div>
      <button class="btn ${p.installed ? "" : "primary"}" type="button" data-biz="${coEsc(p.id)}">${p.installed ? "Открыть" : "Подключить"}</button></article>`).join("")}</div>`;
  $$("#co-biz [data-biz]").forEach(b => b.onclick = async () => {
    const p = list.find(x => x.id === b.dataset.biz); if (!p) return;
    if (!p.installed) {
      b.disabled = true; b.textContent = "Подключаю…";
      try { await core.call("plugin_install", { id: p.id }); if (typeof plpCatalog === "function") await plpCatalog(); }
      catch (e) { toast(e.message, 5000); b.disabled = false; b.textContent = "Подключить"; return; }
    }
    if (typeof plpOpen === "function") plpOpen(p.id, "page");
  });
}
window.coBiz = coBiz;
})();
