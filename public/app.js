import { $, api, changed, esc, me, onChange, rupees, setAccount, setCart, setToken, store, toast } from './js/core.js';
import { accountView, addressSheet, onboard, signIn } from './js/account.js';
import { startGenie } from './js/genie.js';
import { groupCode, openGroup } from './js/group.js';
import * as views from './js/views.js';
import { connect, explore, footer, places, planMeal } from './js/explore.js';

const view = () => $('#page');
const TAB = { order: 'orders', r: 'places' };
let route = [], drawn = 0;
async function draw({ keep = false } = {}) {
  if ($('#app').hidden) return;
  const [page, arg] = route = decodeURI(location.hash.slice(2) || 'home').split('/');
  const mine = ++drawn, y = scrollY, value = arg && decodeURIComponent(arg);
  document.body.dataset.page = page;
  document.querySelectorAll('[data-nav]').forEach((a) => a.toggleAttribute('aria-current', a.dataset.nav === (TAB[page] || page)));
  const el = document.createElement('div');
  el.className = 'page';
  const host = view();
  const pages = { home: () => views.home(el), explore: () => explore(el, value), places: () => places(el), plan: () => planMeal(el), connect: () => connect(el), r: () => views.restaurant(el, value), cart: () => views.cart(el), orders: () => views.orders(el), order: () => views.order(el, value), account: () => accountView(el), genie: () => {} };
  host.append(el); el.hidden = true;
  try { await (pages[page] || pages.home)(); } catch (e) { el.innerHTML = `<div class="nothing"><h1>That didn't load</h1><p>${esc(e.message)}</p><a class="btn" href="#/home">Go to home</a></div>`; }
  if (mine !== drawn) return el.remove();
  el.hidden = false; host.replaceChildren(el);
  scrollTo(0, keep ? y : 0);
}

function chrome() {
  if (!me()) return;
  const current = store.account.addresses?.find((a) => a.id === store.account.current_address_id);
  $('#where').innerHTML = `<b>${esc(current?.label || 'Deliver to')}</b><span>${esc(me().address)}</span>`;
  $('#avatar').textContent = (me().name && me().name !== 'Eval user' ? me().name : 'Guest')[0].toUpperCase();
  const n = store.cart?.item_count || 0;
  document.querySelectorAll('.count').forEach((c) => { c.textContent = n || ''; });
  $('#cart-total').textContent = n ? rupees(store.cart.total) : 'Cart';
  const live = store.live && !['DELIVERED', 'CANCELLED'].includes(store.live.status);
  $('#live').hidden = !live;
  if (live) { $('#live').href = `#/order/${encodeURIComponent(store.live.order_id)}`; $('#live').textContent = `${store.live.restaurant.name}: ${{ PLACED: 'order placed', ACCEPTED: 'accepted', PREPARING: 'cooking', OUT_FOR_DELIVERY: 'on the way' }[store.live.status]}`; }
}

let events;
function listen() {
  events?.close();
  events = new EventSource(`/api/events?token=${encodeURIComponent(store.token)}`);
  events.addEventListener('order', (e) => { store.live = JSON.parse(e.data); changed('order'); });
  events.addEventListener('cart', async (e) => { await views.loadGroup(); setCart(JSON.parse(e.data)); if (route[0] === 'plan') draw({ keep: true }); });
}

async function enter() {
  setAccount(await api('/api/account'));
  if (!store.account.demo && !store.account.addresses.length) return onboard(enter);
  $('#welcome').hidden = true; $('#welcome').innerHTML = ''; $('#app').hidden = false;
  const [cart, orders, hello] = await Promise.all([api('/api/cart'), api('/api/orders'), startGenie(), views.loadGroup()]);
  store.live = orders[0] && !['DELIVERED', 'CANCELLED'].includes(orders[0].status) ? orders[0] : null;
  views.setHello(hello); footer();
  setCart(cart); listen();
  await draw();
}
function leave(mode = 'login') {
  setToken(null); events?.close(); store.live = null; store.cart = null; store.account = null;
  document.querySelectorAll('dialog[open]').forEach((d) => d.close());
  history.replaceState(null, '', '#/home');
  signIn(enter, mode);
}

onChange((what) => {
  if (what === 'signed-out') return leave();
  if (what === 'join') return leave('signup');
  chrome();
  if (what === 'cart') { if (route[0] === 'cart') draw({ keep: true }); else views.refreshSteppers(); }
  if (what === 'order' && ['order', 'orders'].includes(route[0])) draw({ keep: true });
  if (what === 'explore' && route[0] === 'explore') draw();
  if (what === 'group' && ['cart', 'plan'].includes(route[0])) draw({ keep: true });
  if (what === 'address') { api('/api/cart').then(setCart); draw({ keep: true }); }
});
addEventListener('hashchange', () => draw());
$('#where').onclick = addressSheet;

if (groupCode) openGroup();
else if (store.token) enter().catch((e) => { if (store.token) { toast(e.message); signIn(enter); } });
else signIn(enter);
