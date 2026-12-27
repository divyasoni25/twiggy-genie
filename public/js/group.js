import { $, $$, ALLERGENS, DIETS, esc, genieArt, plate, rupees, SPICE, vegMark } from './core.js';

const code = new URLSearchParams(location.search).get('group');
const key = `twiggy_group_${code}`;
async function call(path, method = 'GET', body) {
  const res = await fetch(`/api/groups/${encodeURIComponent(code)}${path}`, { method, headers: { 'content-type': 'application/json', authorization: `Bearer ${sessionStorage.getItem(key) || ''}` }, body: body && JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.error?.message || 'Something went wrong. Try again.'), { status: res.status });
  return data;
}
let timer;
export function openGroup() {
  const el = $('#welcome');
  el.hidden = false;
  if (sessionStorage.getItem(key)) return refresh();
  el.innerHTML = `<section class="poster"><p class="logo">twiggy</p><h1>You're invited to a group order. Add the dishes you want.</h1><div class="showcase n3">${['Veg Thali', 'Pav Bhaji', 'Paneer Butter Masala'].map((n) => plate(n)).join('')}</div></section><section class="door"><form class="door-in" novalidate><h2>Join the group order</h2><label>Your name<input name="name" autocomplete="given-name" required></label>
    <fieldset class="diets"><legend>I eat</legend>${Object.entries(DIETS).map(([k, [n, d]], i) => `<label><input type="radio" name="diet" value="${k}" ${i ? '' : 'checked'}><span><b>${n}</b>${d}</span></label>`).join('')}</fieldset>
    <fieldset class="picks"><legend>Never give me</legend>${Object.entries(ALLERGENS).map(([k, n]) => `<label><input type="checkbox" name="allergens" value="${k}"><span>${n}</span></label>`).join('')}</fieldset><p class="error" role="alert" hidden></p><button class="btn wide" type="submit">Join and see the menu</button></form></section>`;
  $('form', el).onsubmit = async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    try { sessionStorage.setItem(key, (await call('/join', 'POST', { name: f.get('name'), diet: f.get('diet'), allergens: f.getAll('allergens') })).member_token); refresh(); } catch (x) { const p = $('.error', el); p.textContent = x.message; p.hidden = false; }
  };
}
async function refresh() {
  clearTimeout(timer);
  try { draw(await call('')); timer = setTimeout(refresh, 5000); } catch (e) {
    if (e.status === 401) { sessionStorage.removeItem(key); return openGroup(); }
    if (e.status === 410 || e.status === 404) $('#welcome').innerHTML = `<div class="nothing">${genieArt}<h1>${esc(e.message)}</h1></div>`;
    else timer = setTimeout(refresh, 5000);
  }
}
function draw(g) {
  const mine = g.dishes.filter((d) => d.yours), y = scrollY;
  $('#welcome').innerHTML = `<div class="guest"><header><p class="logo">twiggy</p><h1>${g.restaurant ? `${esc(g.host)} is ordering from ${esc(g.restaurant.name)}` : `Waiting for ${esc(g.host)} to choose a restaurant`}</h1><p>${mine.length ? `You added ${mine.map((d) => `${d.yours} × ${esc(d.name)}`).join(', ')}. ${esc(g.host)} places the order.` : `These dishes suit you and ${esc(g.host)}. Add what you want.`}</p><p class="error" role="alert" hidden></p></header>
    <ul class="menu">${g.dishes.map((d) => `<li class="dish"><div><h3>${vegMark(d.veg_type || 'veg')} ${esc(d.name)}</h3><p class="price">${rupees(d.price)}</p><p class="hint">${SPICE[d.spice_level]}</p></div><div class="dish-art">${plate(d.name)}<span class="step-slot">${d.yours ? `<span class="stepper"><button data-id="${d.id}" data-q="${d.yours - 1}" aria-label="Remove one ${esc(d.name)}">−</button><b>${d.yours}</b><button data-id="${d.id}" data-q="${d.yours + 1}" aria-label="Add one ${esc(d.name)}">+</button></span>` : `<button class="add" data-id="${d.id}" data-q="1" aria-label="Add ${esc(d.name)}">Add</button>`}</span></div></li>`).join('')}</ul></div>`;
  scrollTo(0, y);
  $$('[data-q]').forEach((b) => { b.onclick = async () => { try { draw(await call(`/items/${b.dataset.id}`, 'PUT', { quantity: Number(b.dataset.q) })); } catch (e) { const p = $('.error'); p.textContent = e.message; p.hidden = false; } }; });
}
export const groupCode = code;
