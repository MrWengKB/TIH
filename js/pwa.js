if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => navigator.serviceWorker.register('sw.js').then(
    () => navigator.serviceWorker.ready).then(() => setTimeout(prefetchDays, 1500)).catch(() => {}));
}

// Offline prefetch of data/days/MM-DD.json, in priority order:
// today, then +-10 days, then this month and the neighbouring months, then the whole year.
// Days without a file (404) are skipped and retried on the next visit; stops when offline.
async function prefetchDays() {
  if (!('caches' in window) || (navigator.connection && navigator.connection.saveData)) return;
  const YEAR = 2024; // leap year, includes Feb 29
  const DAY = 86400000, start = Date.UTC(YEAR, 0, 1);
  const now = new Date(), t0 = Date.UTC(YEAR, now.getMonth(), now.getDate());
  const pad = n => String(n).padStart(2, '0');
  const all = [];
  for (let i = 0; i < 366; i++) {
    const d = new Date(start + i * DAY);
    const mo = d.getUTCMonth() + 1;
    let dist = Math.round((d - t0) / DAY);
    if (Math.abs(dist) > 183) dist -= Math.sign(dist) * 366; // wrap around the year
    const mdist = Math.min((mo - 1 - now.getMonth() + 12) % 12, (now.getMonth() - (mo - 1) + 12) % 12);
    const tier = Math.abs(dist) <= 10 ? 0 : mdist <= 1 ? 1 : 2;
    all.push({url: `data/days/${pad(mo)}-${pad(d.getUTCDate())}.json`, tier, dist: Math.abs(dist), after: dist > 0});
  }
  all.sort((a, b) => a.tier - b.tier || a.dist - b.dist || a.after - b.after);
  const cache = await caches.open('tih-v1');
  for (const {url} of all) {
    if (!navigator.onLine) return;
    try {
      if (await cache.match(url)) continue;
      const r = await fetch(url); // goes through the service worker, which caches ok responses
      if (!r.ok) continue;        // not published yet
    } catch (e) { return; }       // network lost: try again next visit
    await new Promise(res => setTimeout(res, 50));
  }
}
