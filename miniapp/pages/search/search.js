// 发现页
const app = getApp();
const WEEKDAYS = ['日','一','二','三','四','五','六'];

Page({
  data: { keyword: '', searchResults: [], ipoLoading: true, calendar: [], watchlistCodes: [], },
  _searchTimer: null, _lastFetch: 0,

  onLoad() { this.loadCalendar(); this.loadWatchlistCodes(); },
  onShow() { if (Date.now() - this._lastFetch > 300000) this.loadCalendar(); this.loadWatchlistCodes(); },
  onUnload() { clearTimeout(this._searchTimer); },

  onInput(e) {
    const kw = e.detail.value;
    this.setData({ keyword: kw });
    clearTimeout(this._searchTimer);
    if (kw.length < 2) { this.setData({ searchResults: [] }); return; }
    this._searchTimer = setTimeout(() => this.doSearch(kw), 400);
  },

  onSearch(e) { const kw = e.detail.value || this.data.keyword; if (kw.length >= 2) this.doSearch(kw); },
  onClear() { this.setData({ keyword: '', searchResults: [] }); clearTimeout(this._searchTimer); },

  async doSearch(kw) {
    try {
      const res = await app.get('/api/stocks/search', { q: kw });
      const list = (res.results || []).map(r => ({ ...r, followed: this.data.watchlistCodes.includes(r.code) }));
      this.setData({ searchResults: list });
    } catch (e) {}
  },

  loadCalendar() {
    this.setData({ ipoLoading: true });
    wx.showNavigationBarLoading();
    const now = new Date();
    const days = [];
    for (let i = 0; i < 7; i++) {
      const d = new Date(now); d.setDate(d.getDate() + i);
      days.push({ date: this.fmt(d), displayDate: (d.getMonth()+1)+'/'+d.getDate(), weekday: WEEKDAYS[d.getDay()], isToday: i===0, isWeekend: d.getDay()===0||d.getDay()===6, items: [], count: 0 });
    }
    Promise.all([app.get('/api/ipo/today'), app.get('/api/bonds/today')])
      .then(([ipo, bonds]) => {
        const all = [...(ipo.today||[]).map(x=>({...x,type:'stock'})), ...(ipo.upcoming||[]).map(x=>({...x,type:'stock'})), ...(bonds.today||[]).map(x=>({...x,type:'bond'})), ...(bonds.upcoming||[]).map(x=>({...x,type:'bond'}))];
        const filled = days.map(day => { const m = all.filter(x => (x.apply_date||'') === day.date); return m.length ? {...day,items:m,count:m.length} : day; });
        this._lastFetch = Date.now();
        this.setData({ calendar: filled, ipoLoading: false });
        wx.hideNavigationBarLoading();
      }).catch(() => { this.setData({ calendar: days, ipoLoading: false }); wx.hideNavigationBarLoading(); });
  },

  fmt(d) { return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'); },

  async loadWatchlistCodes() {
    try { const res = await app.get('/api/watchlist'); const codes = (res.data||[]).map(w=>w.stock_code); this.setData({ watchlistCodes: codes }); } catch(e) {}
  },

  async onFollow(e) {
    const { code, name, index } = e.currentTarget.dataset;
    try {
      await app.post('/api/watchlist', { code, name });
      wx.vibrateShort({ type: 'light' });
      this.loadWatchlistCodes();
      this.setData({ ['searchResults['+index+'].followed']: true });
    } catch (err) {
      if (err && err.error === 'limit') {
        this.triggerUpgradeModal();
        return;
      }
      const msg = (err && err.error) || '';
      wx.showToast({ title: msg.includes('已存在') ? '已添加过了' : '添加失败', icon: 'none', duration: 1500 });
    }
  },

  triggerUpgradeModal() {
    const pages = getCurrentPages();
    const indexPage = pages.find(p => p.route === 'pages/index/index');
    if (indexPage) indexPage.showUpgradeModal();
  },
});
