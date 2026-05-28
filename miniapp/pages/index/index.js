// 自选页 — 极简版
const app = getApp();

Page({
  data: { 
    watchlist: [], loading: true, editing: false, dateStr: '',
    // 弹窗
    showModal: false, modalStockName: '', modalStockId: null,
    modalPlaceholder: '', modalValue: '', modalFocus: false,
    showUpgrade: false, devWechat: '17788593224',
  },
  _timer: null, _loaded: false,

  onShow() {
    this.setData({ dateStr: this.fmtDate() });
    if (!this._loaded) {
      this.loadData();
    }
    this.startTimer();
  },

  onHide() { this.stopTimer(); },
  onUnload() { this.stopTimer(); },

  startTimer() {
    this.stopTimer();
    this._timer = setInterval(() => this.refreshPrices(), 30000);
  },
  stopTimer() { if (this._timer) { clearInterval(this._timer); this._timer = null; } },

  fmtDate() {
    const n = new Date();
    const w = ['日','一','二','三','四','五','六'];
    return (n.getMonth()+1) + '月' + n.getDate() + '日 周' + w[n.getDay()];
  },

  async loadData() {
    this.setData({ loading: true });
    try {
      const res = await app.get('/api/watchlist');
      const list = this.enhance(res.data || []);
      this._loaded = true;
      this.setData({ watchlist: list, loading: false });
      this.refreshPrices();
    } catch (e) {
      this.setData({ loading: false });
    }
  },

  enhance(list) {
    return list.map(w => {
      const p = w.price, t = w.target_price, c = w.change_pct;
      const out = {
        id: w.id, stock_name: w.stock_name,
        stock_code: w.stock_code, target_price: t,
      };

      out.priceDisplay = p != null ? Number(p).toFixed(2) : '--';
      out.priceClass = c > 0 ? 'up' : c < 0 ? 'down' : 'steady';

      if (c != null) {
        out.changeDisplay = (c > 0 ? '+' : '') + Number(c).toFixed(2) + '%';
        out.changeClass = c > 0 ? 'up' : c < 0 ? 'down' : 'steady';
      } else {
        out.changeDisplay = '--';
        out.changeClass = 'steady';
      }

      // 目标价：纯本地计算，不依赖异步
      if (t && t > 0 && p != null) {
        const diff = Math.abs(p - t) / t * 100;
        if (p > t) {
          out.targetLabel = '高出 ' + diff.toFixed(1) + '%';
          out.targetClass = 'over';
        } else if (p < t) {
          out.targetLabel = '还差 ' + diff.toFixed(1) + '%';
          out.targetClass = 'under';
        } else {
          out.targetLabel = '已到目标';
          out.targetClass = 'hit';
        }
      } else {
        out.targetLabel = '';
        out.targetClass = 'steady';
      }
      return out;
    });
  },

  async refreshPrices() {
    const codes = this.data.watchlist.map(w => w.stock_code).filter(Boolean);
    if (!codes.length) return;
    try {
      const res = await app.post('/api/stocks/realtime', { codes });
      const priceMap = {};
      (res.data || []).forEach(p => { priceMap[p.code] = p; });

      const merged = this.data.watchlist.map(w => {
        const p = priceMap[w.stock_code] || {};
        return {
          ...w,
          price: p.price != null ? p.price : w.price,
          change_pct: p.change_pct != null ? p.change_pct : w.change_pct,
        };
      });

      this.setData({ watchlist: this.enhance(merged) });
    } catch (e) {}
  },

  goSearch() { wx.switchTab({ url: '/pages/search/search' }); },

  onTapStock(e) {
    const id = e.currentTarget.dataset.id;
    const s = this.data.watchlist.find(w => w.id === id);
    if (!s) return;
    wx.showActionSheet({
      itemList: ['设目标价', '查低点', '删除'],
      success: (r) => {
        if (r.tapIndex === 0) this.setPrice(s);
        else if (r.tapIndex === 1) this.showLows(s);
        else if (r.tapIndex === 2) this.delStock(s.id);
      }
    });
  },

  setPrice(s) {
    this.setData({
      showModal: true,
      modalStockName: s.stock_name,
      modalStockId: s.id,
      modalPlaceholder: s.target_price ? '当前: ' + s.target_price : '输入目标价',
      modalValue: '',
      modalFocus: true,
    });
  },

  onModalInput(e) {
    this.setData({ modalValue: e.detail.value });
  },

  closeModal() {
    this.setData({ showModal: false, modalValue: '', modalFocus: false });
  },

  // 升级弹窗
  showUpgradeModal() {
    this.setData({ showUpgrade: true });
  },

  closeUpgrade() {
    this.setData({ showUpgrade: false });
  },

  copyWechat() {
    wx.setClipboardData({ data: this.data.devWechat });
    wx.showToast({ title: '已复制微信号', icon: 'none', duration: 1500 });
  },

  goUpgrade() {
    wx.navigateTo({ url: '/pages/upgrade/upgrade' });
  },

  confirmModal() {
    const v = parseFloat(this.data.modalValue);
    if (isNaN(v) || v <= 0) { wx.showToast({ title: '请输入有效价格', icon: 'none' }); return; }
    app.put('/api/watchlist/' + this.data.modalStockId, { target_price: v })
      .then(() => {
        wx.vibrateShort({ type: 'light' });
        this.setData({ showModal: false, modalValue: '', modalFocus: false });
        this.loadData();
      })
      .catch(() => wx.showToast({ title: '失败', icon: 'none' }));
  },

  async showLows(s) {
    wx.showLoading({ title: '查询中' });
    try {
      const r = await app.get('/api/stocks/lows', { code: s.stock_code });
      const lo = r.lows || {};
      const lb = { '3d':'近3日','7d':'近7日','1m':'近1月','3m':'近1季','1y':'近1年' };
      let msg = '';
      for (const [k, l] of Object.entries(lb)) msg += l + ': ' + (lo[k] ? lo[k].toFixed(2) : '暂无') + '\n';
      wx.hideLoading();
      wx.showModal({ title: s.stock_name + ' 低点', content: msg, showCancel: false });
    } catch (e) { wx.hideLoading(); wx.showToast({ title: '失败', icon: 'none' }); }
  },

  delStock(id) {
    wx.showModal({
      title: '确认', content: '删除该自选股？',
      success: (r) => {
        if (!r.confirm) return;
        app.del('/api/watchlist', { id })
          .then(() => { wx.vibrateShort({ type: 'light' }); this.loadData(); })
          .catch(() => wx.showToast({ title: '失败', icon: 'none' }));
      }
    });
  },
});
