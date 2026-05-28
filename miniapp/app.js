// 盯盘打新助手 — 小程序全局逻辑
// 开发环境用本地地址，上线后改成 https 域名
const API_BASE = 'http://127.0.0.1:5000';

App({
  globalData: {
    API_BASE: API_BASE,
    openid: '',     // 用户openid，登录后设置
    userInfo: null,
  },

  onLaunch() {
    // 读取本地存储的openid
    const openid = wx.getStorageSync('openid');
    if (openid) {
      this.globalData.openid = openid;
    }
    // 静默登录
    this.silentLogin();
  },

  // 静默登录：wx.login -> code -> 后端换 openid
  silentLogin() {
    if (this.globalData.openid) {
      return Promise.resolve(this.globalData.openid);
    }
    return new Promise((resolve, reject) => {
      wx.login({
        success: (res) => {
          if (res.code) {
            this.post('/api/auth/login', { code: res.code })
              .then((data) => {
                this.globalData.openid = data.openid;
                wx.setStorageSync('openid', data.openid);
                resolve(data.openid);
              })
              .catch((err) => {
                console.error('[登录] 失败:', err);
                reject(err);
              });
          } else {
            reject(res.errMsg);
          }
        },
        fail: reject,
      });
    });
  },

  // 统一请求封装
  request(method, path, data = {}) {
    const url = this.globalData.API_BASE + path;
    const header = {};
    if (this.globalData.openid) {
      header['X-Openid'] = this.globalData.openid;
    }
    return new Promise((resolve, reject) => {
      wx.request({
        url,
        method,
        data,
        header,
        timeout: 15000,
        success: (res) => {
          if (res.statusCode === 200) {
            resolve(res.data);
          } else {
            reject(res.data);
          }
        },
        fail: (err) => {
          reject(err);
        }
      });
    });
  },

  get(path, data) {
    return this.request('GET', path, data);
  },

  post(path, data) {
    return this.request('POST', path, data);
  },

  put(path, data) {
    return this.request('PUT', path, data);
  },

  del(path, data) {
    return this.request('DELETE', path, data);
  },

  // 格式化价格
  formatPrice(price) {
    if (price === null || price === undefined) return '--';
    return Number(price).toFixed(2);
  },

  // 格式化涨跌幅
  formatChange(change) {
    if (change === null || change === undefined) return '';
    const prefix = change >= 0 ? '+' : '';
    const color = change > 0 ? '#E53935' : change < 0 ? '#1B8A3D' : '#5F6368';
    return { text: `${prefix}${change.toFixed(2)}%`, color };
  },

  // 格式化金额（万/亿）
  formatAmount(val) {
    if (!val) return '--';
    if (val >= 100000000) return (val / 100000000).toFixed(2) + '亿';
    if (val >= 10000) return (val / 10000).toFixed(2) + '万';
    return val.toFixed(2);
  }
});
