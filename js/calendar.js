// Full-year calendar: weekday layout follows the actual current year (changes every Jan 1).
let lang = getLang();
const pad = n => String(n).padStart(2, '0');
function render() {
  const t = I18N[lang], now = new Date(), Y = now.getFullYear();
  const leap = new Date(Y, 1, 29).getMonth() === 1;
  document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
  document.title = `${t.year} · ${t.title}`;
  document.getElementById('site-title').firstChild.textContent = t.title;
  document.getElementById('home-link').textContent = t.home;
  document.getElementById('lang-toggle').textContent = t.toggle;
  document.getElementById('cal-title').textContent = lang === 'zh' ? `${Y}年` : String(Y);
  const box = document.getElementById('months'); box.innerHTML = '';
  for (let m = 0; m < 12; m++) {
    const days = new Date(Y, m + 1, 0).getDate();
    const first = (new Date(Y, m, 1).getDay() - t.weekStart + 7) % 7;
    const sec = document.createElement('section'); sec.className = 'month';
    let h = `<h2>${t.monthNames[m]}</h2><div class="grid">`;
    for (let i = 0; i < 7; i++) h += `<span class="wd">${t.weekdays[(i + t.weekStart) % 7]}</span>`;
    for (let i = 0; i < first; i++) h += '<span></span>';
    for (let d = 1; d <= days; d++) {
      const cls = [(new Date(Y, m, d).getDay() === 0) ? 'sun' : '', (m === now.getMonth() && d === now.getDate()) ? 'today' : ''].join(' ').trim();
      h += `<a href="index.html#${pad(m + 1)}-${pad(d)}"${cls ? ` class="${cls}"` : ''}>${d}</a>`;
    }
    sec.innerHTML = h + '</div>'; box.appendChild(sec);
  }
  const ln = document.getElementById('leap');
  ln.hidden = leap;
  if (!leap) ln.innerHTML = `<a href="index.html#02-29">${t.leap}</a>`;
}
document.getElementById('lang-toggle').onclick = () => { lang = lang === 'zh' ? 'en' : 'zh'; setLang(lang); render(); };
render();
