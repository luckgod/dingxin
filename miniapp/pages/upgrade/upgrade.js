const app = getApp();

Page({
  data: {
    plans: { free: { features: ['10只自选股', '每日推送简报', '打新日历查看'] }},
    selectedPlan: 'pro',
    currentPlan: null,
    devWechat: '17788593224',
  },

  onLoad() {
    this.loadPlans();
    this.loadCurrentPlan();
  },

  async loadPlans() {
    try {
      const plans = await app.get('/api/plans');
      this.setData({ plans });
    } catch (e) {}
  },

  async loadCurrentPlan() {
    try {
      const plan = await app.get('/api/user/plan');
      this.setData({ currentPlan: plan });
    } catch (e) {}
  },

  selectPlan(e) {
    this.setData({ selectedPlan: e.currentTarget.dataset.plan });
  },

  contactDev() {
    wx.setClipboardData({
      data: this.data.devWechat,
      success: () => {
        wx.showModal({
          title: '已复制微信号',
          content: `添加微信 ${this.data.devWechat} 即可开通\n\n发送内容范例：\n"升级专业版1个月"\n"升级VIP3个月"`,
          showCancel: false,
        });
      }
    });
  },
});
