import { $, $$, orderPlaced, api, baseName, changed, confirmBox, CUISINES, esc, genieArt, me, plate, rupees, setCart, STAGES, stepper, store, toast, vegMark, wide } from './core.js';
import { addressSheet } from './account.js';
import { dishCard, groupBox, reorder, restaurantCard, wireGroup } from './explore.js';
import { send } from './genie.js';
import { rideMap } from './map.js';

const facts = (...xs) => `<p class="facts">${xs.filter(Boolean).map((x) => `<span>${x}</span>`).join('')}</p>`;
const star = (n) => `<b class="rate">${n.toFixed(1)}</b>`;
const hour = () => (new Date().getUTCHours() + (new Date().getUTCMinutes() + 330) / 60) % 24;
const greeting = () => { const h = hour(); return h < 4 ? 'Still up' : h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'; };
const meal = () => { const h = hour(); return h < 4 ? 'a late bite' : h < 11 ? 'breakfast' : h < 16 ? 'lunch' : h < 19 ? 'a snack' : h < 23 ? 'dinner' : 'a late bite'; };
export const ask = (text) => { if (!wide()) location.hash = '#/genie'; send(text); };

let hello = null;
export const setHello = (h) => { hello = h; };
function varied(dishes, n) {
  const names = new Set(), places = {};
  return dishes.filter((d) => { const k = baseName(d.name); if (names.has(k) || (places[d.restaurant_id] || 0) > 1) return false; names.add(k); places[d.restaurant_id] = (places[d.restaurant_id] || 0) + 1; return true; }).slice(0, n);
}
const browse = () => [api('/api/dishes?sort=rating'), api('/api/dishes?sort=price&min_rating=4'), api('/api/restaurants?limit=25&sort=rating')];
export const warm = () => { Promise.all(browse()).catch(() => {}); };
export async function home(el) {
  const [top, cheap, near, orders] = await Promise.all([...browse(), api('/api/orders')]);
  const first = me().name && me().name !== 'Eval user' ? `, ${esc(me().name.split(' ')[0])}` : '';
  const past = [...new Map(orders.filter((o) => o.status !== 'CANCELLED').map((o) => [o.items.map((i) => i.dish_id).join(), o])).values()].slice(0, 3);
  const best = varied(top.dishes, 11), deal = cheap.dishes[0], usual = past[0], showcase = best.slice(8);
  el.innerHTML = `<section class="hero"><div><h1>${greeting()}${first}. What would you like for ${meal()}?</h1>
      <form id="ask"><input aria-label="Tell Genie what you feel like" placeholder="Something spicy under ₹300, in 30 minutes" autocomplete="off"><button class="btn">Ask Genie</button></form>
      <div class="chips">${['I had a rough day, what should I eat?', ...(hello?.suggestions || []).slice(0, 2)].map((c) => `<button type="button">${esc(c)}</button>`).join('')}</div></div><div class="showcase n${showcase.length}">${showcase.map((d) => plate(d.name)).join('')}</div></section>
    <nav class="cuisines" aria-label="Cuisines">${Object.entries(CUISINES).filter(([c]) => top.cuisines.includes(c)).map(([c, p]) => `<a href="#/explore/${encodeURIComponent(c)}"><span class="round-shot"><img src="/photos/${p}.webp" alt="" width="560" height="560"></span>${c}</a>`).join('')}</nav>
    <section class="duo">${deal ? `<article class="feature">${plate(deal.name)}<div><p class="tag">Best price in ${esc(top.city)}</p><h2>${esc(baseName(deal.name))}</h2><p>${esc(deal.restaurant)}, rated ${deal.rating}, ${deal.eta_minutes} min</p><div class="buy"><b class="price">${rupees(deal.price)}</b><span class="step-slot" data-slot="${deal.id}" data-name="${esc(deal.name)}">${stepper(deal.id, deal.name)}</span></div></div></article>` : ''}
      ${usual ? `<article class="feature">${plate(usual.items[0].name)}<div><p class="tag">Order again</p><h2>${esc(baseName(usual.items[0].name))}${usual.items.length > 1 ? ` and ${usual.items.length - 1} more` : ''}</h2><p>${esc(usual.restaurant.name)}</p><div class="buy"><b class="price">${rupees(usual.total)}</b><button class="add" id="usual">Add to cart</button></div></div></article>`
    : `<article class="feature">${plate('Veg Thali')}<div><p class="tag">Group order</p><h2>Order with friends</h2><p>Share one link. Everyone picks their own dishes, you place one order.</p><div class="buy"><a class="btn quiet" href="#/plan">Start a group order</a></div></div></article>`}</section>
    <section><div class="heading"><h2>Top dishes near you</h2><a class="link" href="#/explore">See all ${top.count} dishes</a></div><ul class="cards">${best.slice(0, 8).map((d) => dishCard(d)).join('')}</ul></section>
    <section class="planner"><div><h2>Planning a group dinner?</h2><p>Tell us how many people and your budget, and get complete meals to choose from. Or start a group order and let everyone pick their own.</p></div><div class="replies"><a class="btn sun" href="#/plan">Plan a meal</a><a class="btn ghost" href="#/plan">Order with friends</a></div></section>
    <section><div class="heading"><h2>Top restaurants</h2><a class="link" href="#/places">See all restaurants</a></div><div class="places">${near.restaurants.slice(0, 6).map(restaurantCard).join('') || '<p class="empty">No open restaurant has a dish that fits your diet and allergies right now.</p>'}</div></section>`;
  $('#ask', el).onsubmit = (e) => { e.preventDefault(); const i = $('#ask input'); if (i.value.trim()) { ask(i.value); i.value = ''; } };
  $$('.hero .chips button', el).forEach((b) => { b.onclick = () => ask(b.textContent); });
  $('#usual', el)?.addEventListener('click', () => reorder(usual));
}

export const refreshSteppers = () => $$('[data-slot]').forEach((s) => { s.innerHTML = s.dataset.open === 'no' ? '' : stepper(s.dataset.slot, s.dataset.name); });

let onlyMine = true;
export async function restaurant(el, id) {
  const { restaurant: r, dishes } = await api(`/api/restaurants/${id}/menu`);
  const covers = [...new Set([...dishes].filter((d) => d.allowed_for_you).sort((a, b) => b.rating - a.rating).map((d) => baseName(d.name)))].slice(0, 3);
  const fits = dishes.filter((d) => d.allowed_for_you).length;
  const top = Math.ceil(Math.max(...dishes.map((d) => d.price)) / 50) * 50, low = Math.floor(Math.min(...dishes.map((d) => d.price)) / 50) * 50;
  const mixed = new Set(dishes.map((d) => d.veg_type)).size > 1 && !['veg', 'jain'].includes(me().diet);
  const f = { q: '', max: top, veg: false, mild: false, sort: 'rating' };
  el.innerHTML = `<section class="banner"><div><a class="back" href="#/places">All restaurants</a><h1>${esc(r.name)}</h1>${facts(star(r.rating), r.cuisine, `${r.distance_km} km away`, `from ${Math.min(...dishes.map((d) => d.eta_minutes))} min`, r.is_open ? `Open ${r.open_hours.replace('-', ' to ')}` : 'Closed now')}</div><div class="showcase n${covers.length}">${covers.map((n) => plate(n)).join('')}</div></section>
    ${r.is_open ? '' : '<p class="notice">This restaurant is closed, so it can\'t take orders right now. You can still read the menu.</p>'}
    <div class="browse"><input type="search" id="find" placeholder="Search this menu" aria-label="Search this menu">
    <div class="filters"><label class="slide">Price<input type="range" id="price" min="${low + 50}" max="${top}" step="25" value="${top}"><output>Any price</output></label>${mixed ? '<button type="button" class="chip" data-key="veg" aria-pressed="false">Veg only</button>' : ''}<button type="button" class="chip" data-key="mild" aria-pressed="false">Not too spicy</button>
      <label class="switch"><input type="checkbox" id="mine" ${onlyMine ? 'checked' : ''}><span></span>Only what I can eat (${fits} of ${dishes.length})</label></div>
    <div class="heading"><p id="count" role="status"></p><label class="sort">Sort by <select id="sort"><option value="rating">Top rated</option><option value="price">Price, low to high</option><option value="price_desc">Price, high to low</option><option value="name">Name</option></select></label></div><ul class="cards" id="menu"></ul></div>`;
  const draw = () => {
    const show = dishes.filter((d) => (!onlyMine || d.allowed_for_you) && d.price <= f.max && (!f.veg || d.veg_type === 'veg') && (!f.mild || d.spice_level <= 2) && d.name.toLowerCase().includes(f.q))
      .sort({ rating: (a, b) => b.rating - a.rating, price: (a, b) => a.price - b.price, price_desc: (a, b) => b.price - a.price, name: (a, b) => a.name.localeCompare(b.name) }[f.sort]);
    $('#count', el).innerHTML = show.length ? `<b>${show.length} ${show.length === 1 ? 'dish' : 'dishes'}</b>` : 'No dish matches. Clear the search or raise the price.';
    $('#menu', el).innerHTML = show.map((d) => dishCard(d)).join('');
    if (!r.is_open) $$('[data-slot]', el).forEach((s) => { s.dataset.open = 'no'; s.innerHTML = ''; });
  };
  $('#find', el).oninput = (e) => { f.q = e.target.value.trim().toLowerCase(); draw(); };
  $('#price', el).oninput = (e) => { f.max = Number(e.target.value); e.target.nextElementSibling.textContent = f.max === top ? 'Any price' : `Up to ${rupees(f.max)}`; draw(); };
  $('#sort', el).onchange = (e) => { f.sort = e.target.value; draw(); };
  $('#mine', el).onchange = (e) => { onlyMine = e.target.checked; draw(); };
  $$('.chip', el).forEach((b) => { b.onclick = () => { f[b.dataset.key] = !f[b.dataset.key]; b.setAttribute('aria-pressed', f[b.dataset.key]); draw(); }; });
  draw();
}

export async function loadGroup() { store.group = await api('/api/group').catch(() => ({ code: null, members: [] })); }

export async function cart(el) {
  const c = store.cart;
  if (!c?.items.length) {
    el.innerHTML = `<div class="nothing">${genieArt}<h1>Your cart is empty</h1><p>Browse the dishes near you, or tell Genie what you feel like.</p><a class="btn" href="#/explore">Explore dishes</a></div>`;
    return;
  }
  const saved = store.account.current_address_id || store.account.demo;
  const asks = [c.total > 2000 && 'it is above ₹2,000', c.total > me().budget && `it is over your ${rupees(me().budget)} budget`].filter(Boolean);
  el.innerHTML = `<h1 class="view-title">Your order from <a href="#/r/${c.restaurant.id}">${esc(c.restaurant.name)}</a></h1><div class="checkout"><div>
    <ul class="lines">${c.items.map((i) => `<li>${plate(i.name)}<div><b>${vegMark(i.veg_type)} ${esc(i.name)}</b><span>${rupees(i.unit_price)} each</span></div><span class="step-slot" data-slot="${i.dish_id}" data-name="${esc(i.name)}">${stepper(i.dish_id, i.name)}</span><b class="amount">${rupees(i.line_total)}</b></li>`).join('')}</ul>
    <a class="link" href="#/r/${c.restaurant.id}">Add more dishes from this restaurant</a>${groupBox()}</div>
    <aside class="pay"><h2>Deliver to</h2><p>${esc(me().address)}</p><button class="link" id="change-address">${saved ? 'Change address' : 'Add your address'}</button>
      <dl><dt>Dishes</dt><dd>${rupees(c.subtotal)}</dd><dt>Delivery</dt><dd>Free</dd><dt>Total</dt><dd class="sum">${rupees(c.total)}</dd></dl><p>Arrives in about ${c.eta_minutes} minutes. Pay on delivery.</p>
      ${c.warnings.map((w) => `<p class="notice">${esc(w)}</p>`).join('')}${asks.length ? `<p class="notice">We will ask you to confirm twice, because ${asks.join(' and ')}.</p>` : ''}
      <button class="btn wide" id="place">${saved ? `Place order, ${rupees(c.total)}` : 'Add your address to order'}</button><button class="link" id="empty">Empty the cart</button></aside></div>`;
  $('#change-address').onclick = addressSheet;
  $('#empty').onclick = async () => { if (await confirmBox({ title: 'Empty the cart?', text: 'This removes every dish in it.', yes: 'Empty cart', no: 'Keep it' })) setCart(await api('/api/cart', 'DELETE')); };
  $('#place').onclick = (e) => (saved ? place(e.target) : addressSheet());
  wireGroup(el);
}

async function place(btn) {
  const label = btn.textContent;
  btn.disabled = true; btn.textContent = 'Checking your order';
  try {
    const p = await api('/api/orders/preview', 'POST', {});
    const list = p.items.map((i) => `${i.quantity} × ${i.name}`).join(', ');
    if (!await confirmBox({ title: `Place this order for ${rupees(p.total)}?`, text: `${list} from ${p.restaurant.name}, to ${p.delivery_address}.`, yes: 'Yes, place it' })) return;
    btn.textContent = 'Placing your order';
    let order;
    try { order = await api('/api/orders', 'POST', { confirmation_id: p.confirmation_id }); } catch (e) {
      if (e.code !== 'RECONFIRMATION_REQUIRED') throw e;
      if (!await confirmBox({ title: `Are you sure about ${rupees(e.details.total)}?`, text: p.total > 2000 ? 'This order is above ₹2,000, so we check twice.' : `This is over your ${rupees(me().budget)} budget, so we check twice.`, yes: "Yes, I'm sure" })) return;
      order = await api('/api/orders', 'POST', { confirmation_id: e.details.reconfirmation_id });
    }
    store.live = order; changed('order');
    setCart(await api('/api/cart'));
    location.hash = `#/order/${encodeURIComponent(order.order_id)}`;
    orderPlaced(order);
  } catch (e) { toast(e.message); setCart(await api('/api/cart')); } finally { btn.disabled = false; btn.textContent = label; }
}

const when = (iso) => new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
const label = (s) => (s === 'CANCELLED' ? 'Cancelled' : STAGES.find(([k]) => k === s)[1]);
export async function orders(el) {
  const all = await api('/api/orders');
  el.innerHTML = all.length ? `<h1 class="view-title">Your orders</h1><ul class="orders">${all.map((o, i) => `<li><a href="#/order/${encodeURIComponent(o.order_id)}"><span class="table">${o.items.slice(0, 3).map((x) => plate(x.name)).join('')}</span><div><b>${esc(o.restaurant.name)}</b><span>${esc(o.items.map((x) => `${x.quantity} × ${x.name}`).join(', '))}</span><span>${when(o.placed_at)}, ${rupees(o.total)}</span></div></a><span class="status ${o.status}">${label(o.status)}</span><button class="btn quiet" data-o="${i}">Order again</button></li>`).join('')}</ul>`
    : `<div class="nothing">${genieArt}<h1>No orders yet</h1><p>Your first order will show up here, with live tracking.</p><a class="btn" href="#/explore">Explore dishes</a></div>`;
  $$('[data-o]', el).forEach((b) => { b.onclick = () => reorder(all[b.dataset.o]); });
}

export async function order(el, id) {
  const o = store.live?.order_id === id ? store.live : await api(`/api/orders/${encodeURIComponent(id)}`);
  const at = STAGES.findIndex(([s]) => s === o.status), off = o.status === 'CANCELLED', done = o.status === 'DELIVERED';
  el.innerHTML = `<section class="track ${off ? 'off' : ''}"><div><h1>${off ? 'This order was cancelled' : done ? 'Delivered. Enjoy your meal!' : ['Your order is with the restaurant', 'The restaurant accepted your order', 'Your food is cooking', 'Your rider is on the way'][at]}</h1><p>${off || done ? '' : `From ${esc(o.restaurant.name)} to ${esc(o.delivery_address)}`}</p></div>${off || done ? genieArt : '<p class="arrive"><b id="arrive"></b> <span>min away</span></p>'}
    ${off ? '' : `<div id="ride"></div><ol class="stages">${STAGES.map(([, l], i) => `<li class="${i < at || done ? 'past' : i === at ? 'now' : ''}" ${i === at ? 'aria-current="step"' : ''}>${l}</li>`).join('')}</ol>`}</section>
    <div class="checkout"><div><h2>${esc(o.restaurant.name)}</h2><ul class="lines">${o.items.map((i) => `<li>${plate(i.name)}<div><b>${esc(i.name)}</b><span>${i.quantity} × ${rupees(i.unit_price)}</span></div><b class="amount">${rupees(i.line_total)}</b></li>`).join('')}</ul></div>
    <aside class="pay"><h2>Delivering to</h2><p>${esc(o.delivery_address)}</p><dl><dt>Total</dt><dd class="sum">${rupees(o.total)}</dd></dl><p class="hint">Placed ${when(o.placed_at)}<br>Order ${esc(o.order_id)}</p>
    ${o.can_cancel ? '<button class="btn quiet wide" id="cancel">Cancel order</button><p class="hint">You can cancel until cooking starts.</p>' : ''}${off || done ? '<button class="btn wide" id="again">Order again</button>' : ''}</aside></div>`;
  if (!off) rideMap($('#ride', el), o, $('#arrive', el));
  $('#cancel')?.addEventListener('click', async () => {
    if (!await confirmBox({ title: 'Cancel this order?', text: `${o.restaurant.name} will stop working on it.`, yes: 'Cancel order', no: 'Keep it' })) return;
    try { store.live = await api(`/api/orders/${encodeURIComponent(id)}/cancel`, 'POST'); changed('order'); } catch (e) { toast(e.message); }
  });
  $('#again')?.addEventListener('click', () => reorder(o));
}
