import { $, $$, addDish, ALLERGENS, allergenText, api, baseName, changed, confirmBox, copy, CUISINES, esc, me, plate, rupees, setCart, SPICE, stepper, store, toast, vegMark } from './core.js';

const facts = (...xs) => `<p class="facts">${xs.filter(Boolean).map((x) => `<span>${x}</span>`).join('')}</p>`;
const star = (n) => `<b class="rate">${n.toFixed(1)}</b>`;
const PAGE = 24, TOP_PRICE = 700;

export function dishCard(d, badge) {
  const no = d.allowed_for_you === false;
  return `<li class="card ${no ? 'blocked' : ''}"><a class="shot" href="#/r/${d.restaurant_id}" aria-label="${esc(d.name)} from ${esc(d.restaurant || 'this restaurant')}">${plate(d.name)}${badge ? `<span class="badge">${badge}</span>` : ''}</a>
    <h3>${vegMark(d.veg_type)} ${esc(d.name)}</h3>${d.restaurant ? `<a class="from" href="#/r/${d.restaurant_id}">${esc(d.restaurant)}</a>` : ''}${facts(star(d.rating), `${d.eta_minutes} min`, d.spice_level > 2 && SPICE[d.spice_level], d.distance_km && `${d.distance_km} km`)}
    ${no ? `<p class="why">Not for you: ${esc(d.blocked_reasons.join('; '))}</p>` : d.allergens.length ? `<p class="hint">Contains ${esc(allergenText(d.allergens))}</p>` : ''}
    <div class="buy"><b class="price">${rupees(d.price)}</b>${no ? '' : `<span class="step-slot" data-slot="${d.id}" data-name="${esc(d.name)}">${stepper(d.id, d.name)}</span>`}</div></li>`;
}

export function restaurantCard(r) {
  const names = [...new Set(r.top_dishes.map((d) => baseName(d.name)))].slice(0, 3);
  return `<a class="place ${r.is_open ? '' : 'shut'}" href="#/r/${r.id}"><div class="cover n${names.length}">${names.map((n) => plate(n)).join('')}${r.is_open ? '' : '<span class="badge dark">Closed now</span>'}</div>
    <h3>${esc(r.name)}</h3>${facts(star(r.rating), r.cuisine, `${r.eta_minutes} min`, `${r.distance_km} km`)}<p class="fits">${r.matching_dish_count} dishes for you${r.lowest_price ? `, from ${rupees(r.lowest_price)}` : ''}</p></a>`;
}

const cuisineBar = (now, here) => `<div class="cuisines" role="group" aria-label="Cuisine">${Object.entries(CUISINES).filter(([c]) => here.includes(c)).map(([c, p]) => `<button type="button" data-cuisine="${c}" aria-pressed="${c === now}"><span class="round-shot"><img src="/photos/${p}.webp" alt="" width="560" height="560"></span>${c}</button>`).join('')}</div>`;
const chip = (key, value, text, on) => `<button type="button" class="chip" data-key="${key}" data-value="${value}" aria-pressed="${on}">${text}</button>`;
const kind = (now) => `<nav class="kind" aria-label="Browse"><a href="#/explore" ${now === 'dishes' ? 'aria-current="page"' : ''}>Dishes</a><a href="#/places" ${now === 'places' ? 'aria-current="page"' : ''}>Restaurants</a></nav>`;
const sorter = (options, now) => `<label class="sort">Sort by <select id="sort">${options.map(([v, l]) => `<option value="${v}" ${v === now ? 'selected' : ''}>${l}</option>`).join('')}</select></label>`;

const START = { q: '', dish: '', cuisine: '', sort: 'rating', max_price: '', min_rating: '', max_eta: '', veg_only: '', min_spice: '', max_spice: '', exclude_allergens: '' };
let filters = { ...START }, picks = [];
export function showPicks(options, args = {}) {
  filters = { ...START, q: args.query || '', dish: args.dish_query || '', cuisine: CUISINES[args.cuisine] ? args.cuisine : '', max_price: args.max_price || '', min_rating: args.min_rating || '', max_eta: args.max_eta_minutes || '',
    veg_only: args.veg_only ? '1' : '', min_spice: args.min_spice || '', max_spice: args.max_spice ?? '', exclude_allergens: (args.exclude_allergens || []).join(',') };
  picks = options;
  if (location.hash === '#/explore') changed('explore'); else location.hash = '#/explore';
}

export async function explore(el, cuisine) {
  if (cuisine !== undefined) { filters = { ...START, cuisine }; picks = []; history.replaceState(null, '', '#/explore'); }
  let shown = PAGE, last = 0, all = [];
  const u = me(), text = filters.dish || filters.q;
  el.innerHTML = `<div class="browse"><div class="heading"><h1>${picks.length ? 'Genie found these for you' : 'Explore dishes'}</h1>${kind('dishes')}</div>
    <form class="finder" role="search"><input type="search" name="q" value="${esc(text)}" placeholder="Search for a dish or a restaurant" aria-label="Search for a dish or a restaurant"><button class="btn">Search</button></form>
    <div id="bar"></div><div class="filters" id="filters"></div>
    <div class="heading"><p id="count" role="status"></p>${sorter([['rating', 'Top rated'], ['price', 'Price, low to high'], ['price_desc', 'Price, high to low'], ['eta', 'Fastest delivery']], filters.sort)}</div>
    <ul class="cards" id="cards"></ul><button class="btn quiet more" id="more" hidden>Show more dishes</button></div>`;
  const drawFilters = () => {
    const f = filters, spice = `${f.min_spice}-${f.max_spice}`;
    $('#filters', el).innerHTML = `<label class="slide">Price<input type="range" id="price" min="100" max="${TOP_PRICE}" step="50" value="${Math.min(f.max_price || TOP_PRICE, TOP_PRICE)}"><output>${f.max_price ? `Up to ${rupees(f.max_price)}` : 'Any price'}</output></label>
      ${u.diet === 'veg' || u.diet === 'jain' ? '' : chip('veg_only', '1', 'Veg only', f.veg_only === '1')}${chip('min_rating', '4', 'Rated 4 and up', Number(f.min_rating) === 4)}${chip('max_eta', '30', 'Under 30 min', Number(f.max_eta) === 30)}
      <select id="spice" aria-label="Spice level">${[['-', 'Any spice'], ['-2', 'Mild'], ['3-3', 'Medium'], ['4-', 'Spicy']].map(([v, l]) => `<option value="${v}" ${v === spice ? 'selected' : ''}>${l}</option>`).join('')}${['-', '-2', '3-3', '4-'].includes(spice) ? '' : '<option selected>As you asked</option>'}</select>
      <select id="without" aria-label="Leave out an allergen"><option value="">Also leave out</option>${Object.entries(ALLERGENS).filter(([k]) => !u.allergens.includes(k)).map(([k, n]) => `<option value="${k}" ${k === f.exclude_allergens ? 'selected' : ''}>No ${n.toLowerCase()}</option>`).join('')}</select>
      ${Object.entries(f).some(([k, v]) => k !== 'sort' && v) || picks.length ? '<button type="button" class="link" id="clear">Clear filters</button>' : ''}`;
    const slide = $('#price', el);
    slide.oninput = () => { slide.nextElementSibling.textContent = Number(slide.value) === TOP_PRICE ? 'Any price' : `Up to ${rupees(slide.value)}`; };
    slide.onchange = () => set({ max_price: Number(slide.value) === TOP_PRICE ? '' : slide.value });
    $('#spice', el).onchange = (e) => { const [min, max] = e.target.value.split('-'); set({ min_spice: min, max_spice: max }); };
    $('#without', el).onchange = (e) => set({ exclude_allergens: e.target.value });
    $$('.chip', el).forEach((b) => { b.onclick = () => set({ [b.dataset.key]: b.getAttribute('aria-pressed') === 'true' ? '' : b.dataset.value }); });
    $('#clear', el)?.addEventListener('click', () => { filters = { ...START, sort: filters.sort }; picks = []; $('.finder input', el).value = ''; $('h1', el).textContent = 'Explore dishes'; load(); });
  };
  const list = () => {
    const picked = new Set(picks.map((d) => d.id)), rest = all.filter((d) => !picked.has(d.id));
    const cheap = Math.min(...all.map((d) => d.price)), fast = Math.min(...all.map((d) => d.eta_minutes)), best = Math.max(...all.map((d) => d.rating));
    const used = new Set(), badge = (d) => { for (const [name, hit] of [['Lowest price', d.price === cheap], ['Fastest', d.eta_minutes === fast], ['Top rated', d.rating === best]]) if (hit && !used.has(name)) { used.add(name); return name; } return ''; };
    $('#cards', el).innerHTML = picks.map((d) => dishCard(d, "Genie's pick")).join('') + rest.slice(0, shown).map((d) => dishCard(d, badge(d))).join('');
    $('#more', el).hidden = rest.length <= shown;
  };
  async function load() {
    drawFilters();
    const mine = ++last;
    $('#cards', el).classList.add('loading');
    const q = new URLSearchParams(Object.entries(filters).filter(([, v]) => v !== '' && v !== undefined));
    try {
      const r = await api(`/api/dishes?${q}`);
      if (mine !== last) return;
      all = r.dishes; shown = PAGE;
      const at = $('.cuisines', el)?.scrollLeft || 0;
      $('#bar', el).innerHTML = cuisineBar(filters.cuisine, r.cuisines); $('.cuisines', el).scrollLeft = at;
      $$('[data-cuisine]', el).forEach((b) => { b.onclick = () => set({ cuisine: filters.cuisine === b.dataset.cuisine ? '' : b.dataset.cuisine }); });
      $('#count', el).innerHTML = r.count ? `<b>${r.count} ${r.count === 1 ? 'dish' : 'dishes'}</b> from ${r.places} open ${r.places === 1 ? 'restaurant' : 'restaurants'} in ${esc(r.city)}. All fit your diet and allergies.` : picks.length ? 'Nothing else matches those filters.' : 'No open restaurant has a dish that matches. Raise the price or clear a filter.';
      list();
    } catch (e) { $('#count', el).textContent = e.message; } finally { if (mine === last) $('#cards', el).classList.remove('loading'); }
  }
  const set = (change) => { Object.assign(filters, change); picks = []; $('h1', el).textContent = 'Explore dishes'; load(); };
  $('.finder', el).onsubmit = (e) => { e.preventDefault(); set({ q: e.target.q.value.trim(), dish: '' }); };
  $('.finder input', el).addEventListener('search', (e) => { if (!e.target.value && (filters.q || filters.dish)) set({ q: '', dish: '' }); });
  $('#sort', el).onchange = (e) => { filters.sort = e.target.value; load(); };
  $('#more', el).onclick = () => { shown += PAGE; list(); };
  await load();
}

const PLACE_START = { cuisine: '', q: '', sort: 'rating', open: true, good: false, quick: false, budget: false };
let placeFilters = { ...PLACE_START };
export async function places(el) {
  const { restaurants } = await api('/api/restaurants?limit=25&open_only=0');
  if (!restaurants.some((r) => r.cuisine === placeFilters.cuisine)) placeFilters.cuisine = '';
  const lowest = (r) => r.lowest_price || Infinity;
  el.innerHTML = `<div class="browse"><div class="heading"><h1>Restaurants in ${esc(me().city)}</h1>${kind('places')}</div>
    <input type="search" id="find" value="${esc(placeFilters.q)}" placeholder="Search for a restaurant" aria-label="Search for a restaurant">${cuisineBar(placeFilters.cuisine, restaurants.filter((r) => r.matching_dish_count).map((r) => r.cuisine))}
    <div class="filters" id="filters">${chip('open', '1', 'Open now', placeFilters.open)}${chip('good', '1', 'Rated 4 and up', placeFilters.good)}${chip('quick', '1', 'Under 35 min', placeFilters.quick)}${chip('budget', '1', 'Dishes under ₹200', placeFilters.budget)}</div>
    <div class="heading"><p id="count" role="status"></p>${sorter([['rating', 'Top rated'], ['eta', 'Fastest delivery'], ['near', 'Nearest'], ['price', 'Price, low to high'], ['fits', 'Most dishes for me']], placeFilters.sort)}</div><div class="places" id="places"></div></div>`;
  const draw = () => {
    const f = placeFilters;
    const show = restaurants.filter((r) => (!f.cuisine || r.cuisine === f.cuisine) && (!f.open || r.is_open) && (!f.good || r.rating >= 4) && (!f.quick || r.eta_minutes <= 35) && (!f.budget || lowest(r) <= 200) && r.name.toLowerCase().includes(f.q.toLowerCase()))
      .sort({ rating: (a, b) => b.rating - a.rating, eta: (a, b) => a.eta_minutes - b.eta_minutes, near: (a, b) => a.distance_km - b.distance_km, price: (a, b) => a.price_band - b.price_band || lowest(a) - lowest(b), fits: (a, b) => b.matching_dish_count - a.matching_dish_count }[f.sort]);
    $('#count', el).innerHTML = show.length ? `<b>${show.length} ${show.length === 1 ? 'restaurant' : 'restaurants'}</b> with dishes you can eat` : 'No restaurant matches. Clear a filter to see more.';
    $('#places', el).innerHTML = show.map(restaurantCard).join('');
    $$('[data-cuisine]', el).forEach((b) => b.setAttribute('aria-pressed', b.dataset.cuisine === f.cuisine));
    $$('.chip', el).forEach((b) => b.setAttribute('aria-pressed', f[b.dataset.key]));
  };
  $$('[data-cuisine]', el).forEach((b) => { b.onclick = () => { placeFilters.cuisine = placeFilters.cuisine === b.dataset.cuisine ? '' : b.dataset.cuisine; draw(); }; });
  $$('.chip', el).forEach((b) => { b.onclick = () => { placeFilters[b.dataset.key] = !placeFilters[b.dataset.key]; draw(); }; });
  $('#find', el).oninput = (e) => { placeFilters.q = e.target.value.trim(); draw(); };
  $('#sort', el).onchange = (e) => { placeFilters.sort = e.target.value; draw(); };
  draw();
}

export async function addAll(items) {
  if (store.cart?.items.length && !await confirmBox({ title: 'Replace your cart?', text: 'This clears the dishes in your cart now.', yes: 'Replace cart', no: 'Keep my cart' })) return;
  setCart(await api('/api/cart', 'DELETE'));
  for (const i of items) if (!await addDish(i.dish_id || i.id, i.quantity)) break;
  if (store.cart.items.length) location.hash = '#/cart';
}
export const reorder = (o) => addAll(o.items).catch((e) => toast(e.message));

const groupLink = () => `${location.origin}/?group=${store.group.code}`;
export const groupBox = () => store.group.code ? `<section class="friends"><h2>Your group order is open</h2><p>Share the link. Everyone picks their own dishes, and you place one order.</p><ul>${store.group.members.map((m) => `<li><b>${esc(m.name)}</b> ${m.items.length ? `added ${esc(m.items.join(', '))}` : 'is still choosing'}</li>`).join('') || '<li>Nobody has joined yet.</li>'}</ul><div class="replies"><button class="btn quiet" data-group="copy">Copy invite link</button><button class="link" data-group="end">Close the group order</button></div></section>`
  : `<section class="friends"><h2>Want to order with friends?</h2><p>Start a group order and share the link. Everyone adds their own dishes from their phone, checked against their own diet and allergies.</p>${store.cart?.items.length ? '<button class="btn quiet" data-group="start">Start a group order</button>' : '<p class="hint">Add your own dish first, so your friends see the right menu.</p><a class="btn quiet" href="#/places">Choose a restaurant</a>'}</section>`;
export function wireGroup(el) {
  $$('[data-group]', el).forEach((b) => { b.onclick = async () => {
    try {
      if (b.dataset.group === 'start') store.group = await api('/api/group', 'POST');
      if (b.dataset.group === 'end') store.group = await api('/api/group', 'DELETE'); else await copy(groupLink(), 'Invite link copied');
      changed('group');
    } catch (e) { toast(e.message); }
  }; });
}

let planned = { people: 4, budget: 1500 };
export async function planMeal(el) {
  el.innerHTML = `<div class="browse"><div><h1>Planning a group dinner?</h1><p class="lead">Tell us how many people are eating and what you want to spend. You get complete meals from one restaurant that fit your diet, allergies and budget.</p></div>
    <form id="plan"><label>How many people?<input type="number" name="people" min="1" max="20" value="${planned.people}" inputmode="numeric"></label><label>Total budget (₹)<input type="number" name="budget" min="100" step="50" value="${planned.budget}" inputmode="numeric"></label><button class="btn">Show meal ideas</button></form>
    <div id="plans" class="plans" aria-live="polite"></div></div>${groupBox()}`;
  const show = async () => {
    const out = $('#plans', el);
    try {
      const r = await api('/api/plan', 'POST', planned);
      out.innerHTML = r.plans.map((p, i) => `<article class="plan"><div class="cover n${Math.min(p.items.length, 3)}">${p.items.slice(0, 3).map((d) => plate(d.name)).join('')}</div><h3>${esc(p.restaurant.name)}</h3><ul>${p.items.map((d) => `<li>${d.quantity} × ${esc(d.name)}</li>`).join('')}</ul>${facts(`<b class="price">${rupees(p.total)}</b>`, `${rupees(p.per_person)} per person`, `${p.eta_minutes} min`)}<button class="btn" data-plan="${i}">Add this meal to cart</button></article>`).join('')
        || `<p>No restaurant has a meal for ${r.people} within ${rupees(r.budget)}. Try a higher budget.</p>`;
      $$('[data-plan]', out).forEach((b) => { b.onclick = () => addAll(r.plans[b.dataset.plan].items).catch((e) => toast(e.message)); });
    } catch (e) { out.innerHTML = `<p>${esc(e.message)}</p>`; }
  };
  $('#plan', el).onsubmit = (e) => { e.preventDefault(); planned = { people: e.target.people.value, budget: e.target.budget.value }; show(); };
  wireGroup(el);
  await show();
}

const mcpUrl = () => `${location.origin}/mcp`;
export const mcpSetup = () => JSON.stringify({ mcpServers: { twiggy: { command: 'npx', args: ['-y', 'mcp-remote', mcpUrl(), '--header', 'Authorization:${AUTH}'], env: { AUTH: `Bearer ${store.token}` } } } }, null, 2);
const TOOLS = [['search_restaurants', 'Find dishes by name, price, spice, time or cuisine'], ['get_menu', 'Read one restaurant\'s menu'], ['add_to_cart', 'Add a dish, after the diet and allergy check'], ['view_cart', 'See the cart and the total'], ['update_cart_item', 'Change a quantity or remove a dish'], ['preview_order', 'Get the final bill and a confirmation id'], ['place_order', 'Order, only with that confirmation id'], ['track_order', 'Follow the delivery']];
export function connect(el) {
  const command = `claude mcp add --transport http twiggy ${mcpUrl()} --header "Authorization: Bearer ${store.token}"`;
  const block = (title, how, shown, full, done) => `<section class="way"><h2>${title}</h2><p>${how}</p><pre tabindex="0">${esc(shown)}</pre><button class="btn quiet" data-copy="${esc(full)}" data-done="${done}">Copy</button></section>`;
  const hide = (t) => t.replaceAll(store.token, 'YOUR-PRIVATE-KEY');
  el.innerHTML = `<div class="browse"><div><h1>Order from your own AI app</h1><p class="lead">Twiggy is also an MCP server. Connect Claude, Cursor or any app that accepts an MCP link with a key, and it can search, fill this same cart and order after you say yes.</p></div>
    <div class="ways">${block('MCP link', 'The address of the server.', mcpUrl(), mcpUrl(), 'MCP link copied')}${block('Your private key', 'Send it as a bearer token. It opens your cart and orders, so keep it to yourself. Logging out cancels it.', '••••••••••••••••', store.token, 'Private key copied')}
    ${block('Claude Desktop or Cursor', 'Paste this into the MCP settings file.', hide(mcpSetup()), mcpSetup(), 'Setup copied, with your key in it')}${block('Claude Code', 'Run this once in your terminal.', hide(command), command, 'Command copied, with your key in it')}</div>
    <section><h2>What it can do</h2><dl class="tools-list">${TOOLS.map(([n, t]) => `<dt>${n}</dt><dd>${t}</dd>`).join('')}</dl></section></div>`;
}

export function footer() {
  $('#foot').innerHTML = `<div class="mcp-line"><div><h2>Order from Claude, Cursor or your own AI app</h2><p>Connect it to Twiggy with this MCP link.</p></div><div class="mcp-url"><code>${esc(mcpUrl())}</code><button class="btn" data-copy="${esc(mcpUrl())}" data-done="MCP link copied">Copy link</button><a class="link" href="#/connect">How to connect</a></div></div>
    <div class="foot-end"><p>Twiggy Genie is a demo. No real food is delivered and nothing is charged. Photos are illustrations of the kind of dish, so check the dish details for allergens.</p><nav aria-label="Footer"><a href="#/explore">Explore</a><a href="#/places">Restaurants</a><a href="#/plan">Plan a meal</a><a href="#/account">Your account</a></nav></div>`;
}
