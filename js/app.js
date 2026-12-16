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

// Day data is expected at data/days/MM-DD.json (added later); missing file => placeholder.
async function loadDay(mo, da) {
  try {
    const r = await fetch(`data/days/${pad(mo)}-${pad(da)}.json`);
    return r.ok ? await r.json() : null;
  } catch (e) { return null; }
}

function render() {
  const t = I18N[lang], [mo, da] = currentMD();
  document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
  document.title = `${lang==='zh' ? mo+'月'+da+'日' : MONTHS_EN[mo-1]+' '+da} · ${t.title}`;
  document.getElementById('site-title').textContent = t.title;
  document.getElementById('lang-toggle').textContent = t.toggle;
  document.getElementById('prev').setAttribute('aria-label', t.prev);
  document.getElementById('next').setAttribute('aria-label', t.next);
  document.getElementById('date-main').textContent = lang==='zh' ? `${mo}月${da}日` : `${MONTHS_EN[mo-1]} ${da}`;
  document.getElementById('date-sub').textContent = lang==='zh' ? `${MONTHS_EN[mo-1]} ${da}` : `${mo}月${da}日`;
  const gt = document.getElementById('go-today');
  const [tm, td] = todayMD();
  gt.textContent = t.today; gt.href = `#${pad(tm)}-${pad(td)}`;
  gt.parentElement.hidden = (tm === mo && td === da);
  const c = document.getElementById('content');
  c.innerHTML = '';
  SECTION_KEYS.forEach(k => {
    const d = document.createElement('details');
    d.className = 'sec'; d.dataset.key = k;
    if (k === 'events') d.open = true; // only events open by default
    d.innerHTML = `<summary>${t.sections[k]}</summary><div class="body">${t.empty}</div>`;
    c.appendChild(d);
  });
  loadDay(mo, da); // hook for step 2: fill sections from data
}

document.getElementById('lang-toggle').onclick = () => { lang = lang==='zh' ? 'en' : 'zh'; setLang(lang); render(); };
document.getElementById('prev').onclick = () => { const [m,d]=shift(currentMD(),-1); location.hash=`#${pad(m)}-${pad(d)}`; };
document.getElementById('next').onclick = () => { const [m,d]=shift(currentMD(),1); location.hash=`#${pad(m)}-${pad(d)}`; };
window.addEventListener('hashchange', render);
render();
