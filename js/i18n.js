// Language handling. Stored in localStorage; default from browser language.
const MONTHS_EN_ = ['January','February','March','April','May','June','July','August','September','October','November','December'];
const I18N = {
  zh: {
    title: '历史上的今天', year: '全年日期', home: '返回今天', leap: '平年也可查看：2月29日', weekdays: ['一','二','三','四','五','六','日'], monthNames: ['1月','2月','3月','4月','5月','6月','7月','8月','9月','10月','11月','12月'], weekStart: 1, toggle: 'EN', today: '回到今天', prev: '前一天', next: '后一天',
    sections: { events: '历史事件', births: '诞生', deaths: '逝世', holidays: '节庆及纪念日' },
    empty: '内容即将加入。', none: '暂无。',
    eras: ['1600年以前', '1601–1900年', '1901年至今'],
    credit: '内容取自<a href="https://zh.wikipedia.org/">中文维基百科</a>和<a href="https://en.wikipedia.org/">英文维基百科</a>（CC BY-SA 4.0），仅有一种语言的条目为机器翻译。'
  },
  en: {
    title: 'Today in History', year: 'Full-year calendar', home: 'Back to today', leap: 'Also available in common years: Feb 29', weekdays: ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'], monthNames: MONTHS_EN_, weekStart: 0, toggle: '中文', today: 'Back to today', prev: 'Previous day', next: 'Next day',
    sections: { events: 'Events', births: 'Births', deaths: 'Deaths', holidays: 'Holidays and observances' },
    empty: 'Content coming soon.', none: 'None listed.',
    eras: ['Before 1601', '1601–1900', '1901–present'],
    credit: 'Content from <a href="https://en.wikipedia.org/">English</a> and <a href="https://zh.wikipedia.org/">Chinese</a> Wikipedia (CC BY-SA 4.0); entries found in only one of them are machine-translated.'
  }
};
const MONTHS_EN = ['January','February','March','April','May','June','July','August','September','October','November','December'];
function getLang() {
  return localStorage.getItem('lang') || ((navigator.language || '').toLowerCase().startsWith('zh') ? 'zh' : 'en');
}
function setLang(l) { localStorage.setItem('lang', l); }
