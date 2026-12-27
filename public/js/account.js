import { $, $$, ALLERGENS, api, changed, DIETS, esc, genieArt, me, plate, rupees, setAccount, setToken, store, toast } from './core.js';

const values = (form) => { const f = new FormData(form); return { ...Object.fromEntries(f), allergens: f.getAll('allergens') }; };
function wire(form, submit) {
  form.onsubmit = async (e) => {
    e.preventDefault();
    const err = $('.error', form), btn = $('button[type=submit]', form);
    err.hidden = true; btn.disabled = true;
    try { await submit(values(form)); } catch (x) { err.textContent = x.message; err.hidden = false; } finally { btn.disabled = false; }
  };
}
const ERROR = '<p class="error" role="alert" hidden></p>';
const password = (name, label, auto) => `<label>${label}<span class="pw"><input name="${name}" type="password" autocomplete="${auto}" minlength="8" required><button type="button" class="show">Show</button></span></label>`;
const wireShow = (el) => $$('.show', el).forEach((b) => { b.onclick = () => { const i = b.previousElementSibling, on = i.type === 'password'; i.type = on ? 'text' : 'password'; b.textContent = on ? 'Hide' : 'Show'; }; });

let config;
export async function signIn(done, mode = 'login') {
  const el = $('#welcome'), up = mode === 'signup';
  config ??= await api('/api/auth/config').catch(() => ({}));
  el.hidden = false; $('#app').hidden = true;
  el.innerHTML = `<section class="poster"><p class="logo">twiggy</p><h1>Tell Genie what you feel like. Dinner sorts itself out.</h1><div class="showcase n3">${['Hyderabadi Chicken Biryani', 'Masala Dosa', 'Veg Thali'].map((n) => plate(n)).join('')}</div></section>
    <section class="door"><div class="door-in"><h2>${up ? 'Create your account' : 'Welcome back'}</h2>
      <div id="google"></div>${config.google_client_id ? '<p class="or"><span>or use your email</span></p>' : ''}
      <form novalidate>${up ? '<label>Your name<input name="name" autocomplete="name" required></label>' : ''}<label>Email<input name="email" type="email" autocomplete="email" required></label>
        ${password('password', 'Password', up ? 'new-password' : 'current-password')}${up ? '<p class="hint">At least 8 characters</p>' : ''}${ERROR}
        <button class="btn wide" type="submit">${up ? 'Create account' : 'Log in'}</button></form>
      ${!up && config.google_client_id ? '<p class="hint">Forgot your password? Continue with Google using the same email, then set a new one in your account.</p>' : ''}
      <p>${up ? 'Already have an account?' : 'New here?'} <button class="link" id="flip">${up ? 'Log in' : 'Create an account'}</button></p>
      <div class="demo"><button class="btn quiet wide" id="demo">Try a demo account</button><p class="hint">No sign-up. Vegetarian, peanut allergy, ₹500 budget, Bengaluru.</p></div></div></section>`;
  wireShow(el);
  $('#flip').onclick = () => signIn(done, up ? 'login' : 'signup');
  $('#demo').onclick = async () => { try { setToken((await api('/api/eval/token', 'POST', { diet: 'veg', allergens: ['peanut'], city: 'Bengaluru', budget: 500 })).token); done(); } catch (e) { toast(e.message); } };
  wire($('form', el), async (v) => {
    if (up && !v.name.trim()) throw new Error('Add your name');
    setToken((await api(`/api/auth/${mode}`, 'POST', { name: v.name, email: v.email, password: v.password })).token);
    await done();
  });
  if (config.google_client_id) google(done);
}

function google(done) {
  const draw = () => {
    if (!$('#google')) return;
    window.google.accounts.id.initialize({ client_id: config.google_client_id, callback: async ({ credential }) => {
      try { setToken((await api('/api/auth/google', 'POST', { credential })).token); await done(); } catch (e) { toast(e.message); }
    } });
    window.google.accounts.id.renderButton($('#google'), { theme: 'outline', size: 'large', shape: 'pill', text: 'continue_with', width: Math.min(360, $('.door-in').clientWidth) });
  };
  if (window.google?.accounts) return draw();
  const s = document.createElement('script'); s.src = 'https://accounts.google.com/gsi/client'; s.async = true; s.onload = draw;
  document.head.append(s);
}

const foodFields = (u) => `<fieldset class="diets"><legend>I eat</legend>${Object.entries(DIETS).map(([k, [n, d]]) => `<label><input type="radio" name="diet" value="${k}" ${u.diet === k ? 'checked' : ''}><span><b>${n}</b>${d}</span></label>`).join('')}</fieldset>
  <fieldset class="picks"><legend>Never give me</legend>${Object.entries(ALLERGENS).map(([k, n]) => `<label><input type="checkbox" name="allergens" value="${k}" ${u.allergens.includes(k) ? 'checked' : ''}><span>${n}</span></label>`).join('')}</fieldset>
  <label class="budget">Usual budget for an order <output>${rupees(u.budget)}</output><input type="range" name="budget" min="100" max="3000" step="50" value="${u.budget}"></label>`;
const wireBudget = (el) => { const r = $('[name=budget]', el); r.oninput = () => { $('output', el).textContent = rupees(r.value); }; };

function addressForm(a = {}) {
  const city = a.city || me().city, areas = store.account.areas;
  return `<button type="button" class="btn quiet wide locate">Use my current location</button>
    <input type="hidden" name="lat" value="${a.lat ?? ''}"><input type="hidden" name="lng" value="${a.lng ?? ''}">
    <div class="pair"><label>City<select name="city">${Object.keys(areas).map((c) => `<option ${c === city ? 'selected' : ''}>${c}</option>`).join('')}</select></label>
    <label>Area<input name="area" list="areas" autocomplete="address-level2" value="${esc(a.area)}" required><datalist id="areas"></datalist></label></div>
    <label>Flat, house number, building<input name="line" autocomplete="address-line1" value="${esc(a.line)}" required></label>
    <label>Landmark (optional)<input name="landmark" value="${esc(a.landmark)}"></label>
    <div class="pair"><label>PIN code<input name="pincode" inputmode="numeric" maxlength="6" autocomplete="postal-code" value="${esc(a.pincode)}" required></label>
    <label>Mobile number<input name="phone" type="tel" autocomplete="tel" value="${esc(a.phone)}" required></label></div>
    <fieldset class="picks one"><legend>Save as</legend>${['Home', 'Work', 'Other'].map((l) => `<label><input type="radio" name="label" value="${l}" ${(a.label || 'Home') === l ? 'checked' : ''}><span>${l}</span></label>`).join('')}</fieldset>${ERROR}`;
}
const CENTRES = { Bengaluru: [12.97, 77.59], Mumbai: [19.08, 72.88], Delhi: [28.61, 77.21], Hyderabad: [17.39, 78.49], Chennai: [13.08, 80.27], Pune: [18.52, 73.86] };
function wireAddress(form) {
  const areas = () => { $('#areas', form).innerHTML = store.account.areas[form.city.value].map((x) => `<option value="${x}">`).join(''); };
  areas();
  const unpin = () => { form.lat.value = ''; form.lng.value = ''; $('.locate', form).textContent = 'Use my current location'; };
  form.city.onchange = () => { form.area.value = ''; unpin(); areas(); };
  form.area.onchange = unpin;
  $('.locate', form).onclick = () => {
    if (!navigator.geolocation) return toast('This browser cannot share your location. Type your address instead.');
    $('.locate', form).textContent = 'Finding you';
    navigator.geolocation.getCurrentPosition(({ coords: { latitude: a, longitude: b } }) => {
      const [city, d] = Object.entries(CENTRES).map(([c, [x, y]]) => [c, Math.hypot(a - x, (b - y) * Math.cos(a * Math.PI / 180)) * 111]).sort((x, y) => x[1] - y[1])[0];
      if (d > 45) { unpin(); return toast(`Twiggy delivers in ${Object.keys(CENTRES).join(', ')}. You seem to be outside these cities.`); }
      form.city.value = city; areas(); form.lat.value = a; form.lng.value = b;
      $('.locate', form).textContent = `Location set in ${city}. Now add your address`;
      form.area.focus();
    }, () => { unpin(); toast('Location is off for this site. Type your address instead.'); }, { timeout: 10000 });
  };
}
const addressBody = (v) => ({ ...v, lat: v.lat === '' ? null : Number(v.lat), lng: v.lng === '' ? null : Number(v.lng) });

export function onboard(done) {
  const el = $('#welcome'), first = me().name?.split(' ')[0];
  el.hidden = false; $('#app').hidden = true;
  const page = (title, text, plates, form) => { scrollTo(0, 0); el.innerHTML = `<section class="poster small"><p class="logo">twiggy</p><h1>${title}</h1><div class="table">${plates.map((p) => plate(p)).join('')}</div></section><section class="door"><form class="door-in" novalidate><p>${text}</p>${form}</form></section>`; };
  const where = () => {
    page('Where should we bring it?', 'We use this for delivery times and to show places near you.', ['Veg Thali', 'Pani Puri', 'Masala Dosa'], `${addressForm()}<button class="btn wide" type="submit">Save and start</button>`);
    wireAddress($('form', el));
    wire($('form', el), async (v) => { setAccount(await api('/api/account/addresses', 'POST', addressBody(v))); await done(); });
  };
  page(`${first ? `Hi ${esc(first)}. ` : ''}What do you eat?`, 'Every dish is checked against this, by Genie and by the server.', ['Paneer Butter Masala', 'Quinoa Salad', 'Gulab Jamun'], `${foodFields(me())}${ERROR}<button class="btn wide" type="submit">Next, your address</button>`);
  wireBudget(el);
  wire($('form', el), async (v) => { setAccount({ user: await api('/api/me', 'PUT', { diet: v.diet, allergens: v.allergens, budget: Number(v.budget) }) }); where(); });
}

export function addressSheet() {
  const d = $('#sheet'), a = store.account;
  const show = () => {
    d.innerHTML = `<header><h2>Deliver to</h2><button class="link close">Close</button></header><ul class="addresses">${store.account.addresses.map((x) => `<li><button class="pick ${x.id === store.account.current_address_id ? 'on' : ''}" data-id="${x.id}"><b>${esc(x.label)}</b><span>${esc(x.text)}</span><span>${esc(x.phone)}</span></button><button class="link" data-edit="${x.id}">Edit</button><button class="link" data-del="${x.id}">Remove</button></li>`).join('') || `<li class="hint">Right now we would deliver to ${esc(me().address)}. Add your own address.</li>`}</ul><button class="btn wide" id="new-address">Add an address</button>`;
    $('.close', d).onclick = () => d.close();
    $('#new-address').onclick = () => edit();
    $$('[data-id]', d).forEach((b) => { b.onclick = async () => { try { await use(await api(`/api/account/addresses/${b.dataset.id}/select`, 'POST')); } catch (e) { toast(e.message); } }; });
    $$('[data-edit]', d).forEach((b) => { b.onclick = () => edit(store.account.addresses.find((x) => x.id === b.dataset.edit)); });
    $$('[data-del]', d).forEach((b) => { b.onclick = async () => { try { setAccount(await api(`/api/account/addresses/${b.dataset.del}`, 'DELETE')); show(); } catch (e) { toast(e.message); } }; });
  };
  const use = async (acc) => { setAccount(acc); d.close(); toast(`Delivering to ${acc.user.address}`); changed('address'); };
  const edit = (x) => {
    d.innerHTML = `<header><h2>${x ? 'Edit address' : 'Add an address'}</h2><button class="link close">Back</button></header><form novalidate>${addressForm(x)}<button class="btn wide" type="submit">Save and deliver here</button></form>`;
    $('.close', d).onclick = show;
    wireAddress($('form', d));
    wire($('form', d), async (v) => use(await api(`/api/account/addresses${x ? `/${x.id}` : ''}`, x ? 'PUT' : 'POST', addressBody(v))));
  };
  if (a.addresses.length) show(); else edit();
  if (!d.open) d.showModal();
}

export function accountView(el) {
  const a = store.account, u = a.user;
  el.innerHTML = `<h1>Your account</h1><div class="account">
    <section><h2>You</h2>${a.demo ? '<p>You are using a demo account. Create your own to keep your orders and addresses.</p><button class="btn" id="join">Create an account</button>' : `<form id="who" novalidate><label>Name<input name="name" autocomplete="name" value="${esc(u.name)}" required></label><label>Email<input value="${esc(u.email)}" disabled></label>
      <p class="hint">You sign in with ${[a.google && 'Google', a.has_password && 'your email and password'].filter(Boolean).join(' or ')}. Member since ${new Date(a.member_since).toLocaleDateString('en-IN', { month: 'long', year: 'numeric' })}.</p>${ERROR}<button class="btn quiet" type="submit">Save name</button></form>`}</section>
    <section><h2>Delivery address</h2><p>${esc(u.address)}</p><button class="btn quiet" id="addresses">${a.addresses.length ? 'Change or add addresses' : 'Add your address'}</button></section>
    <section class="wide-card"><h2>What you eat</h2><form id="food" novalidate>${foodFields(u)}${ERROR}<button class="btn quiet" type="submit">Save food preferences</button></form></section>
    ${a.demo ? '' : `<section><h2>${a.has_password ? 'Change password' : 'Set a password'}</h2><form id="pass" novalidate>${a.has_password ? password('current', 'Current password', 'current-password') : ''}${password('new', 'New password', 'new-password')}<p class="hint">This signs you out on your other devices.</p>${ERROR}<button class="btn quiet" type="submit">Save password</button></form></section>`}
    <section><h2>Order from your own AI app</h2><p>Connect Claude, Cursor or any MCP app. It uses the same cart and the same safety checks.</p><a class="btn quiet" href="#/connect">See how to connect</a></section>
    <section><h2>Log out</h2><button class="btn quiet" id="logout">Log out</button></section></div>`;
  $('#addresses').onclick = addressSheet;
  $('#logout').onclick = async () => { await api('/api/auth/logout', 'POST').catch(() => {}); changed('signed-out'); };
  $('#join')?.addEventListener('click', () => changed('join'));
  wireShow(el); wireBudget(el);
  wire($('#food'), async (v) => { setAccount({ user: await api('/api/me', 'PUT', { diet: v.diet, allergens: v.allergens, budget: Number(v.budget) }) }); toast('Food preferences saved'); changed('address'); });
  if ($('#who')) wire($('#who'), async (v) => { if (!v.name.trim()) throw new Error('Add your name'); setAccount({ user: await api('/api/me', 'PUT', { name: v.name.trim() }) }); toast('Name saved'); });
  if ($('#pass')) wire($('#pass'), async (v) => { setAccount(await api('/api/account/password', 'POST', { current: v.current, new: v.new })); toast('Password saved'); accountView(el); });
}
