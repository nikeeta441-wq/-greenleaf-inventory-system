// Billing screen: search products, build the cart, send it to the server.
const money = n => '\u20B9' + Number(n).toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2});
const csrf = document.querySelector('meta[name=csrf]').content;
const $ = id => document.getElementById(id);

const cart = new Map();          // product_id -> {id, name, price, stock, qty}
let found = [];
let timer;

async function search() {
  const qs = new URLSearchParams({q: $('q').value, category: $('cat').value});
  const res = await fetch('/api/products/search?' + qs);
  if (res.status === 401) { location.href = '/login'; return; }
  found = await res.json();
  const today = new Date().toISOString().slice(0, 10);
  $('results').innerHTML = found.map(p => {
    const expired = p.expiry_date && p.expiry_date < today;
    const blocked = p.stock_qty === 0 || expired;
    const note = expired ? '<span class="tag bad">Expired</span>' : p.stock_qty === 0 ? '<span class="tag bad">Out</span>'
               : p.stock_qty <= 5 ? `<span class="tag warn">${p.stock_qty} left</span>` : `<span class="muted">${p.stock_qty} in stock</span>`;
    return `<li><button type="button" data-id="${p.product_id}" ${blocked ? 'disabled' : ''}>
      <span class="pname">${esc(p.name)}<small>${esc(p.category)} &middot; #${p.product_id}</small></span>
      <span class="pmeta"><b>${money(p.unit_price)}</b>${note}</span></button></li>`;
  }).join('') || '<li class="empty">No product matches that search.</li>';
}

function esc(s) { const d = document.createElement('div'); d.textContent = s; return d.innerHTML; }

function say(text) { $('msg').textContent = text || ''; }

function add(p) {
  const line = cart.get(p.product_id) || {id: p.product_id, name: p.name, price: p.unit_price, stock: p.stock_qty, qty: 0};
  if (line.qty + 1 > line.stock) { say(`Only ${line.stock} of ${line.name} in stock.`); return; }
  line.qty += 1;
  line.stock = p.stock_qty;
  cart.set(p.product_id, line);
  say('');
  render();
}

function totals() {
  let sub = 0;
  cart.forEach(l => sub += l.price * l.qty);
  let d = parseFloat($('discount').value);
  if (isNaN(d) || d < 0) d = 0;
  if (d > MAX_DISCOUNT) d = MAX_DISCOUNT;
  const off = Math.round(sub * d) / 100;
  return {sub, d, off, total: sub - off};
}

function render() {
  $('cart').innerHTML = [...cart.values()].map(l => `<li>
      <div class="n">${esc(l.name)}<small>${money(l.price)} each</small></div>
      <div class="step"><button type="button" data-act="dec" data-id="${l.id}" aria-label="Less">&minus;</button>
        <span>${l.qty}</span><button type="button" data-act="inc" data-id="${l.id}" aria-label="More">+</button></div>
      <b>${money(l.price * l.qty)}</b>
      <button type="button" class="x" data-act="del" data-id="${l.id}" aria-label="Remove ${esc(l.name)}">&times;</button></li>`).join('');
  $('cart-empty').style.display = cart.size ? 'none' : 'block';
  const t = totals();
  $('subtotal').textContent = money(t.sub);
  $('disc-amt').textContent = '-' + money(t.off);
  $('total').textContent = money(t.total);
  $('pay').disabled = cart.size === 0;
}

$('results').addEventListener('click', e => {
  const b = e.target.closest('button[data-id]');
  if (b) add(found.find(p => p.product_id == b.dataset.id));
});

$('cart').addEventListener('click', e => {
  const b = e.target.closest('button[data-act]');
  if (!b) return;
  const line = cart.get(+b.dataset.id);
  if (b.dataset.act === 'inc') {
    if (line.qty + 1 > line.stock) say(`Only ${line.stock} of ${line.name} in stock.`); else { line.qty++; say(''); }
  } else if (b.dataset.act === 'dec') { line.qty--; if (line.qty <= 0) cart.delete(line.id); say(''); }
  else cart.delete(line.id);
  render();
});

$('q').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(search, 180); });
$('cat').addEventListener('change', search);
$('discount').addEventListener('input', render);

// Enter = add the product if there is one clear match (also works with a barcode scanner typing the ID)
$('q').addEventListener('keydown', async e => {
  if (e.key !== 'Enter') return;
  e.preventDefault();
  clearTimeout(timer);
  await search();
  const exact = found.find(p => String(p.product_id) === $('q').value.trim());
  const pick = exact || (found.length === 1 ? found[0] : null);
  if (pick && pick.stock_qty > 0) { add(pick); $('q').value = ''; search(); }
});

$('clear').addEventListener('click', () => { cart.clear(); $('discount').value = 0; say(''); render(); });

$('pay').addEventListener('click', async () => {
  $('pay').disabled = true;
  say('');
  try {
    const res = await fetch('/billing/checkout', {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf},
      body: JSON.stringify({discount: $('discount').value || 0,
                            items: [...cart.values()].map(l => ({product_id: l.id, quantity: l.qty}))})
    });
    const data = await res.json();
    if (!res.ok) { say(data.error || 'Could not save the bill.'); $('pay').disabled = false; search(); return; }
    location.href = data.url;
  } catch (err) {
    say('Could not reach the server. Check your connection and try again.');
    $('pay').disabled = false;
  }
});

search();
render();
