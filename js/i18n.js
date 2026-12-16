// Language handling. Stored in localStorage; default from browser language.
const I18N = {
  zh: {
    title: '历史上的今天', toggle: 'EN', today: '回到今天', prev: '前一天', next: '后一天',
    sections: { events: '历史事件', births: '诞生', deaths: '逝世', holidays: '节庆及纪念日' },
    empty: '内容即将加入。'
  },
  en: {
    title: 'Today in History', toggle: '中文', today: 'Back to today', prev: 'Previous day', next: 'Next day',
    sections: { events: 'Events', births: 'Births', deaths: 'Deaths', holidays: 'Holidays and observances' },
    empty: 'Content coming soon.'
  }
};
const MONTHS_EN = ['January','February','March','April','May','June','July','August','September','October','November','December'];
function getLang() {
  return localStorage.getItem('lang') || ((navigator.language || '').toLowerCase().startsWith('zh') ? 'zh' : 'en');
}
function setLang(l) { localStorage.setItem('lang', l); }
