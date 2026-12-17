// Daily page: date comes from the hash (#MM-DD) or the device's local date.
const DAYS_IN_MONTH = [31,29,31,30,31,30,31,31,30,31,30,31];
const SECTION_KEYS = ['events','births','deaths','holidays'];
let lang = getLang();

function todayMD() { const d = new Date(); return [d.getMonth()+1, d.getDate()]; }
function currentMD() {
  const m = /^#(\d{1,2})-(\d{1,2})$/.exec(location.hash);
  if (m) {
    const mo = +m[1], da = +m[2];
    if (mo>=1 && mo<=12 && da>=1 && da<=DAYS_IN_MONTH[mo-1]) return [mo, da];
  }
  return todayMD();
}
function shift([mo, da], delta) {
  const d = new Date(2024, mo-1, da + delta); // 2024: leap year, includes Feb 29
  return [d.getMonth()+1, d.getDate()];
}
const pad = n => String(n).padStart(2, '0');

// Day data: data/days/MM-DD.json (built by scripts/build_days.py); missing file => placeholder.
const dayCache = {};
async function loadDay(mo, da) {
  const key = `${pad(mo)}-${pad(da)}`;
  if (key in dayCache) return dayCache[key];
  try {
    const r = await fetch(`data/days/${key}.json`);
    dayCache[key] = r.ok ? await r.json() : null;
  } catch (e) { dayCache[key] = null; }
  return dayCache[key];
}

// Sections the reader has opened stay open (across days and language switches).
const openSecs = new Set(['events']);

function itemHTML(n) {
  const y = n.y ? `<span class="yr">${n.y[lang]}</span>` : '';
  const note = n.note ? ` <span class="note">(${n.note[lang]})</span>` : '';
  const kids = n.c || n['c_' + lang];
  const sub = kids && kids.length ? `<ul>${kids.map(itemHTML).join('')}</ul>` : '';
  return `<li>${y}<span class="tx">${n[lang] || ''}</span>${note}${sub}</li>`;
}

function sectionHTML(k, items) {
  const t = I18N[lang];
  if (!items || !items.length) return `<p class="empty">${t.none}</p>`;
  if (k === 'holidays') return `<ul class="list">${items.map(itemHTML).join('')}</ul>`;
  let html = '', era = null, buf = [];
  const flush = () => { if (buf.length) html += `<ul class="list">${buf.join('')}</ul>`; buf = []; };
  items.forEach(n => {
    if (n.e !== undefined && n.e !== era) { flush(); era = n.e; html += `<h3 class="era">${t.eras[era]}</h3>`; }
    buf.push(itemHTML(n));
  });
  flush();
  return html;
}

let renderSeq = 0;
async function render() {
  const seq = ++renderSeq;
  const t = I18N[lang], [mo, da] = currentMD();
  document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
  document.title = `${lang==='zh' ? mo+'月'+da+'日' : MONTHS_EN[mo-1]+' '+da} · ${t.title}`;
  document.getElementById('site-title').textContent = t.title;
  document.getElementById('lang-toggle').textContent = t.toggle;
  document.getElementById('year-link').textContent = t.year;
  document.getElementById('prev').setAttribute('aria-label', t.prev);
  document.getElementById('next').setAttribute('aria-label', t.next);
  document.getElementById('date-main').textContent = lang==='zh' ? `${mo}月${da}日` : `${MONTHS_EN[mo-1]} ${da}`;
  document.getElementById('date-sub').textContent = lang==='zh' ? `${MONTHS_EN[mo-1]} ${da}` : `${mo}月${da}日`;
  document.getElementById('credit').innerHTML = t.credit;

  const data = await loadDay(mo, da);
  if (seq !== renderSeq) return; // a newer render started meanwhile
  const c = document.getElementById('content');
  c.innerHTML = '';
  SECTION_KEYS.forEach(k => {
    const d = document.createElement('details');
    d.className = 'sec'; d.dataset.key = k;
    d.open = openSecs.has(k);
    const items = data && data[k];
    const count = items && items.length ? ` <span class="count">${items.length}</span>` : '';
    d.innerHTML = `<summary>${t.sections[k]}${count}</summary><div class="body">${data ? sectionHTML(k, items) : `<p class="empty">${t.empty}</p>`}</div>`;
    d.addEventListener('toggle', () => { d.open ? openSecs.add(k) : openSecs.delete(k); });
    c.appendChild(d);
  });
  c.querySelectorAll('a[href^="http"]').forEach(a => { a.target = '_blank'; a.rel = 'noopener'; });
}


document.getElementById('lang-toggle').onclick = () => { lang = lang==='zh' ? 'en' : 'zh'; setLang(lang); render(); };
document.getElementById('prev').onclick = () => { const [m,d]=shift(currentMD(),-1); location.hash=`#${pad(m)}-${pad(d)}`; };
document.getElementById('next').onclick = () => { const [m,d]=shift(currentMD(),1); location.hash=`#${pad(m)}-${pad(d)}`; };
window.addEventListener('hashchange', render);
document.getElementById('site-title').addEventListener('click', e => {
  e.preventDefault();
  if (location.hash) { history.pushState(null, '', location.pathname + location.search); render(); }
  window.scrollTo(0, 0);
});
render();
