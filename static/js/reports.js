// Charts on the reports page. The server builds the plotly figures, we just draw them.
const cfg = {responsive: true, displayModeBar: false};
let metric = 'revenue';

async function loadCharts() {
  const qs = new URLSearchParams({start: RANGE.start, end: RANGE.end, metric});
  try {
    const res = await fetch('/reports/data?' + qs);
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || 'Could not load charts');
    for (const [id, key] of [['chart-daily', 'daily'], ['chart-top', 'top'], ['chart-category', 'category'],
                             ['chart-monthly', 'monthly'], ['chart-forecast', 'forecast']]) {
      Plotly.react(id, d[key].data, d[key].layout, cfg);
    }
    const total = Math.round(d.forecast_total).toLocaleString('en-IN');
    document.getElementById('forecast-note').textContent =
      'Expected ' + (metric === 'units' ? total + ' units' : '\u20B9' + total) +
      ' over the next 7 days, based on the same weekdays in the last 8 weeks.';
  } catch (err) {
    document.querySelectorAll('.chart').forEach(el => el.innerHTML = '<p class="muted pad">' + err.message + '</p>');
  }
}

document.querySelectorAll('#metric-toggle button').forEach(b => b.addEventListener('click', () => {
  metric = b.dataset.metric;
  document.querySelectorAll('#metric-toggle button').forEach(x => x.classList.toggle('on', x === b));
  loadCharts();
}));

document.querySelectorAll('.presets a').forEach(a => a.addEventListener('click', e => {
  e.preventDefault();
  const end = new Date(), start = new Date();
  start.setDate(end.getDate() - (+a.dataset.days - 1));
  const iso = d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  location.search = '?start=' + iso(start) + '&end=' + iso(end);
}));

loadCharts();
