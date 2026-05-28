const app = getApp();

Page({
  data: { watchlistCount: 0, settings: { push_enabled: true, push_time: '08:30', alert_push_enabled: true, ipo_push_enabled: true } },

  onShow() { this.loadData(); },

  async loadData() {
    try {
      const [watchlist, settings] = await Promise.all([app.get('/api/watchlist'), app.get('/api/user/settings')]);
      this.setData({ watchlistCount: (watchlist.data||[]).length, settings: { ...this.data.settings, ...settings } });
    } catch (e) {}
  },

  async togglePush(e) {
    const key = e.currentTarget.dataset.key;
    const value = e.detail.value;
    const settings = { ...this.data.settings, [key]: value };
    this.setData({ settings });
    try { await app.put('/api/user/settings', { [key]: value ? 1 : 0 }); } catch (e) { this.loadData(); }
  },

  async onTimeChange(e) {
    const time = e.detail.value;
    const settings = { ...this.data.settings, push_time: time };
    this.setData({ settings });
    try { await app.put('/api/user/settings', { push_time: time }); } catch (e) { this.loadData(); }
  },

  onShare() { wx.shareAppMessage({ title: '盯盘打新助手 - 你的私人盯盘工具' }); },

  copyWechat() {
    wx.setClipboardData({ data: '17788593224' });
    wx.showToast({ title: '微信号已复制', icon: 'none', duration: 1500 });
  },
});
