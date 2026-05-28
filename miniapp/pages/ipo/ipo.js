// 打新日历页 — 显示未来7天的滚动日历
const app = getApp();
const WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六'];

Page({
  data: {
    loading: true,
    calendar: [],    // 未来7天每一天的数据
    todayStr: '',
  },

  onShow() { this.loadData(); },

  loadData() {
    this.setData({ loading: true });
    const now = new Date();
    const todayStr = this.toDateStr(now);
    this.setData({ todayStr });

    // 生成未来7天的日期列表
    const days = [];
    for (let i = 0; i < 7; i++) {
      const d = new Date(now);
      d.setDate(d.getDate() + i);
      const dateStr = this.toDateStr(d);
      days.push({
        date: dateStr,
        displayDate: (d.getMonth()+1) + '/' + d.getDate(),
        weekday: '周' + WEEKDAYS[d.getDay()],
        isToday: i === 0,
        isWeekend: d.getDay() === 0 || d.getDay() === 6,
        items: [],
        count: 0,
      });
    }

    // 从API获取数据填充
    Promise.all([
      app.get('/api/ipo/today'),
      app.get('/api/bonds/today'),
    ]).then(([ipo, bonds]) => {
      // 合并所有数据
      const allItems = [
        ...(ipo.today || []).map(x => ({...x, type: x.type || 'stock'})),
        ...(ipo.upcoming || []).map(x => ({...x, type: x.type || 'stock'})),
        ...(bonds.today || []).map(x => ({...x, type: x.type || 'bond'})),
        ...(bonds.upcoming || []).map(x => ({...x, type: x.type || 'bond'})),
        ...(ipo.listing || []).map(x => ({...x, type: 'listing'})),
      ];

      // 按日期填充
      const filled = days.map(day => {
        const matchDate = (item) => {
          const d = item.apply_date || item.listing_date || '';
          return d === day.date;
        };
        const matched = allItems.filter(matchDate);
        if (matched.length > 0) {
          return { ...day, items: matched, count: matched.length };
        }
        return day;
      });

      this.setData({ calendar: filled, loading: false });
    }).catch(() => {
      // API失败，展示空白日历
      this.setData({ calendar: days, loading: false });
    });
  },

  toDateStr(d) {
    return d.getFullYear() + '-' +
      String(d.getMonth()+1).padStart(2,'0') + '-' +
      String(d.getDate()).padStart(2,'0');
  },
});
