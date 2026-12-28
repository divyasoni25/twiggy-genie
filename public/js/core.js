export const $ = (s, el = document) => el.querySelector(s);
export const $$ = (s, el = document) => [...el.querySelectorAll(s)];
export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const rupees = (n) => `₹${Number(n).toLocaleString('en-IN')}`;

export const DIETS = { veg: ['Vegetarian', 'No meat, fish or egg'], jain: ['Jain', 'Vegetarian without root vegetables'], eggetarian: ['Eggetarian', 'Vegetarian plus egg'], nonveg: ['Non-veg', 'Everything'] };
export const ALLERGENS = { peanut: 'Peanut', tree_nut: 'Tree nuts', dairy: 'Dairy', gluten: 'Gluten', soy: 'Soy', egg: 'Egg', shellfish: 'Shellfish' };
export const SPICE = ['', 'Not spicy', 'Mild', 'Medium spicy', 'Spicy', 'Very spicy'];
export const STAGES = [['PLACED', 'Order placed'], ['ACCEPTED', 'Restaurant accepted'], ['PREPARING', 'Cooking'], ['OUT_FOR_DELIVERY', 'On the way'], ['DELIVERED', 'Delivered']];
export const CUISINES = {
  Biryani: 'veg-dum-biryani', 'North Indian': 'paneer-butter-masala', 'South Indian': 'masala-dosa', Chinese: 'veg-hakka-noodles',
  'Street Food': 'pav-bhaji', Healthy: 'quinoa-salad', Seafood: 'prawn-curry', Desserts: 'gulab-jamun',
};
const slug = (name) => baseName(name).toLowerCase().replace(/[^a-z]+/g, '-').replace(/^-|-$/g, '');
export const baseName = (name) => name.replace(/\s*\(.*\)$/, '');
export const plate = (name, cls = '') => `<img class="plate ${cls}" src="/photos/${slug(name)}.webp" alt="" loading="lazy" width="560" height="560">`;
export const vegMark = (t) => `<span class="mark ${t}" role="img" aria-label="${{ veg: 'Vegetarian', egg: 'Contains egg', nonveg: 'Non-vegetarian' }[t]}"></span>`;
export const allergenText = (list) => list.map((a) => (ALLERGENS[a] || a).toLowerCase()).join(', ');

export const store = { token: localStorage.getItem('twiggy_token'), account: null, cart: null, live: null, group: { code: null, members: [] } };
const listeners = new Set();
export const onChange = (fn) => { listeners.add(fn); };
export const changed = (what, data) => listeners.forEach((fn) => fn(what, data));
export const me = () => store.account?.user;
export function setCart(cart) {
  const before = store.cart;
  store.cart = cart;
  changed('cart');
  const added = before && cart.items.find((i) => i.quantity > (before.items.find((b) => b.dish_id === i.dish_id)?.quantity || 0));
  if (added) changed('added', added);
}
export const setAccount = (a) => { fresh.clear(); store.account = { ...store.account, ...a }; changed('account'); };

export function setToken(t) {
  fresh.clear();
  store.token = t;
  if (t) localStorage.setItem('twiggy_token', t); else localStorage.removeItem('twiggy_token');
}

const fresh = new Map(), KEEP = 60000;
/** Menus and dish lists are kept for a minute, so going back to a page or opening a hovered link is instant. */
export function api(path, method = 'GET', body) {
  if (method !== 'GET' || !/^\/api\/(dishes|restaurants)/.test(path)) return request(path, method, body);
  const hit = fresh.get(path);
  if (hit && Date.now() - hit.at < KEEP) return hit.data;
  const data = request(path);
  fresh.set(path, { at: Date.now(), data });
  data.catch(() => fresh.delete(path));
  return data;
}
async function request(path, method = 'GET', body) {
  const res = await fetch(path, { method, headers: { 'content-type': 'application/json', ...(store.token ? { authorization: `Bearer ${store.token}` } : {}) }, body: body && JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && store.token) { changed('signed-out'); throw new Error('Your session ended. Log in again.'); }
  if (!res.ok) throw Object.assign(new Error(data.error?.message || `Something went wrong (${res.status}). Try again.`), { code: data.error?.code, details: data.error?.details });
  return data;
}

let toastTimer;
export function toast(text) {
  const t = $('#toast');
  t.textContent = text; t.classList.add('on');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('on'), 3600);
}

export function confirmBox({ title, text, yes, no = 'Not now' }) {
  const d = $('#confirm');
  d.innerHTML = `<h2>${esc(title)}</h2><p>${esc(text)}</p><div class="row-end"><button class="btn quiet" value="no">${esc(no)}</button><button class="btn" value="yes">${esc(yes)}</button></div>`;
  d.showModal();
  return new Promise((done) => {
    const end = (v) => { d.onclose = null; if (d.open) d.close(); done(v); };
    $$('button', d).forEach((b) => { b.onclick = () => end(b.value === 'yes'); });
    d.onclose = () => end(false);
  });
}

export async function addDish(id, quantity = 1, { replace = false } = {}) {
  try {
    setCart(await api('/api/cart/items', 'POST', { dish_id: id, quantity, replace_cart: replace }));
    return true;
  } catch (e) {
    if (e.code === 'CART_HAS_OTHER_RESTAURANT') {
      const ok = await confirmBox({ title: 'Start a new cart?', text: `Your cart has dishes from ${store.cart?.restaurant?.name || 'another restaurant'}. One order comes from one restaurant.`, yes: 'Start new cart', no: 'Keep my cart' });
      return ok ? addDish(id, quantity, { replace: true }) : false;
    }
    toast(e.message);
    return false;
  }
}
export async function setQuantity(id, quantity) {
  try { setCart(await api(`/api/cart/items/${id}`, 'PUT', { quantity })); } catch (e) { toast(e.message); }
}
const inCart = (id) => store.cart?.items.find((i) => i.dish_id === id)?.quantity || 0;
const wanted = new Map();
const shown = (id) => wanted.get(id) ?? inCart(id);
let queue = Promise.resolve();
/** Show the new quantity at once, then save it. Saves run one after another, and only the latest quantity is sent. */
function want(id, quantity) {
  wanted.set(id, quantity); changed('steppers');
  queue = queue.then(async () => {
    const q = wanted.get(id);
    if (q !== undefined && q !== inCart(id)) await (inCart(id) ? setQuantity(id, q) : addDish(id, q));
    if (wanted.get(id) === q) wanted.delete(id);
    changed('steppers');
  });
}
export const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
function fly(from) {
  const to = $$('[data-nav=cart]').find((a) => a.offsetParent), img = from.closest('li, article')?.querySelector('.plate');
  if (!to || !img || calm() || !img.animate) return;
  const a = img.getBoundingClientRect(), b = to.getBoundingClientRect(), size = Math.min(a.width, 120), ghost = img.cloneNode();
  Object.assign(ghost.style, { position: 'fixed', left: `${a.left + (a.width - size) / 2}px`, top: `${a.top + (a.height - size) / 2}px`, width: `${size}px`, height: `${size}px`, borderRadius: '50%', zIndex: 40, pointerEvents: 'none' });
  document.body.append(ghost);
  const x = b.left + b.width / 2 - (a.left + a.width / 2), y = b.top + b.height / 2 - (a.top + a.height / 2);
  ghost.animate([{ transform: 'none' }, { transform: `translate(${x * .5}px, ${y * .5 - 60}px) scale(.7)`, offset: .5 }, { transform: `translate(${x}px, ${y}px) scale(.15)`, opacity: .4 }], { duration: 600, easing: 'ease-in-out' }).onfinish = () => ghost.remove();
}
export function orderPlaced(o) {
  const d = $('#placed');
  d.innerHTML = `<svg class="tick" viewBox="0 0 72 72" aria-hidden="true"><circle cx="36" cy="36" r="33"/><path d="M21 37l11 11 20-23"/></svg><h2>Order placed</h2><p>${esc(o.restaurant.name)} has your order. It should reach you in about ${o.eta_minutes} minutes.</p>
    <ul>${o.items.map((i) => `<li>${plate(i.name)}<span>${i.quantity} × ${esc(i.name)}</span><b>${rupees(i.line_total)}</b></li>`).join('')}</ul><p class="paid"><span>Pay on delivery</span><b>${rupees(o.total)}</b></p>
    <a class="btn wide" href="#/order/${encodeURIComponent(o.order_id)}">Track my order</a><button type="button" class="link">Close</button>`;
  $$('a, button', d).forEach((b) => { b.onclick = () => d.close(); });
  if (!d.open) d.showModal();
}
export function stepper(id, name) {
  const q = shown(id);
  return q ? `<span class="stepper" data-dish="${id}"><button type="button" data-step="-1" aria-label="Remove one ${esc(name)}">−</button><b aria-live="polite">${q}</b><button type="button" data-step="1" aria-label="Add one ${esc(name)}">+</button></span>`
    : `<button type="button" class="add" data-dish="${id}" data-step="1" aria-label="Add ${esc(name)}">Add</button>`;
}
export const wide = () => matchMedia('(min-width: 1100px)').matches;
export async function copy(text, done) {
  try { await navigator.clipboard.writeText(text); toast(done); } catch { toast('Your browser blocked copying. Allow clipboard access and try again.'); }
}
document.addEventListener('click', (e) => {
  const c = e.target.closest('[data-copy]');
  if (c) return copy(c.dataset.copy, c.dataset.done || 'Copied');
  const b = e.target.closest('[data-step]');
  const id = b?.closest('[data-dish]')?.dataset.dish;
  if (!id) return;
  const step = Number(b.dataset.step);
  if (step > 0) fly(b);
  want(id, Math.max(0, shown(id) + step));
});
document.addEventListener('pointerover', (e) => {
  const menu = e.target.closest?.('a[href^="#/r/"]');
  if (menu && store.token) api(`/api/restaurants/${menu.hash.slice(4)}/menu`).catch(() => {});
});

const COOKER = `<g><ellipse cx="160" cy="352" rx="96" ry="9" fill="#0F4A38" opacity=".18"/><path d="M226 282h62a10 10 0 0 1 10 10v2a10 10 0 0 1-10 10h-62z" fill="#16261F"/><path d="M94 288H72a9 9 0 0 0 0 18h22z" fill="#16261F"/>
<path d="M84 270h152v58a22 22 0 0 1-22 22H106a22 22 0 0 1-22-22z" fill="#C9D3D6"/><path d="M84 270h38v80h-16a22 22 0 0 1-22-22z" fill="#EEF3F4"/><path d="M78 272c0-16 34-26 82-26s82 10 82 26z" fill="#E3EAEC"/><rect x="74" y="266" width="172" height="13" rx="6.5" fill="#AEBBC0"/><rect x="150" y="228" width="20" height="20" rx="5" fill="#8C9BA1"/></g>`;
const FACE = `<path d="M150 20c-6-16 24-18 20-2 8 6 4 18-10 18s-17-10-10-16z" fill="#16261F"/><rect x="146" y="31" width="28" height="9" rx="4.5" fill="#FFC531"/><circle cx="160" cy="80" r="44" fill="#D9EDBF"/><path d="M118 92a44 44 0 0 0 84 0c-14 22-70 22-84 0z" fill="#BEDD97"/>
<g class="blink"><ellipse cx="144" cy="74" rx="5" ry="7" fill="#16261F"/><ellipse cx="177" cy="74" rx="5" ry="7" fill="#16261F"/></g><path d="M136 60q8-6 15-1M170 59q8-5 15 1" stroke="#16261F" stroke-width="3.5" fill="none" stroke-linecap="round"/><circle cx="131" cy="90" r="7" fill="#FF9EC0"/><circle cx="190" cy="90" r="7" fill="#FF9EC0"/>
<path d="M160 90c-8-7-20-2-24 4-3 4-8 2-7-2 0 12 20 14 31 3 11 11 31 9 31-3 1 4-4 6-7 2-4-6-16-11-24-4z" fill="#0F4A38"/><path d="M150 104q10 9 21 0" stroke="#0F4A38" stroke-width="3.5" fill="none" stroke-linecap="round"/><circle cx="115" cy="88" r="5" fill="#FFC531"/><circle cx="205" cy="88" r="5" fill="#FFC531"/>`;
export const genieFace = `<svg viewBox="108 0 104 128" aria-hidden="true">${FACE}</svg>`;
export const genieArt = `<svg class="genie-art" viewBox="24 0 280 364" aria-hidden="true"><g class="rise"><path d="M160 238c-14-14 16-22 8-38-10-18-58-22-60-66 0-20 24-32 52-32s54 12 54 34c-2 42-26 48-30 66-4 16-14 24-24 36z" fill="#D9EDBF"/><path d="M160 238c-8-10 20-24 14-40-4-10 36-22 40-60-2 42-26 48-30 64-4 16-14 24-24 36z" fill="#BEDD97"/>
<path d="M112 128c4 30 28 46 46 52V120zM210 128c-4 30-26 46-44 52V120z" fill="#D81E6A"/><path d="M116 130c-24 10-40-2-42-30" stroke="#D9EDBF" stroke-width="20" fill="none" stroke-linecap="round"/><g><ellipse cx="72" cy="92" rx="42" ry="10" fill="#8FA0A6"/><ellipse cx="72" cy="88" rx="42" ry="10" fill="#EEF3F4"/><circle cx="54" cy="76" r="13" fill="#FFC531"/><circle cx="88" cy="76" r="13" fill="#F2AE2E"/><circle cx="71" cy="61" r="13" fill="#FFD15C"/></g>
<path class="wave" d="M206 130c26 4 40-12 46-38" stroke="#BEDD97" stroke-width="20" fill="none" stroke-linecap="round"/>${FACE}</g>${COOKER}</svg>`;
