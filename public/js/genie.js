import { $, $$, allergenText, api, changed, confirmBox, esc, genieArt, genieFace, onChange, plate, me, orderPlaced, rupees, setCart, SPICE, STAGES, stepper, store, toast, vegMark, wide } from './core.js';
import { showPicks } from './explore.js';
import { canListen, createVoice } from './voice.js';

let conversation = crypto.randomUUID();
let busy = false, spoken = false, voice = null, lastSearch = {};
const DOING = { search_restaurants: 'Looking through menus', get_menu: 'Reading the menu', add_to_cart: 'Adding it to your cart', update_cart_item: 'Changing your cart', clear_cart: 'Clearing the cart', view_cart: 'Checking your cart', preview_order: 'Working out the total', place_order: 'Placing your order', track_order: 'Checking on your order', cancel_order: 'Cancelling the order', show_options: 'Picking a few for you' };

const md = (text) => esc(text).split(/\n{2,}/).map((b) => {
  const inline = (s) => s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  const lines = b.split('\n'), items = lines.filter((l) => /^[-*] /.test(l)), rest = lines.filter((l) => !/^[-*] /.test(l));
  return (rest.length ? `<p>${rest.map(inline).join('<br>')}</p>` : '') + (items.length ? `<ul>${items.map((l) => `<li>${inline(l.slice(2))}</li>`).join('')}</ul>` : '');
}).join('');
const list = () => $('#messages');
const scroll = () => { list().scrollTop = list().scrollHeight; };

function bubble(kind, html) {
  const li = document.createElement('li');
  li.className = `msg ${kind}`; li.innerHTML = html;
  list().append(li); scroll();
  return li;
}
export const note = (text) => bubble('note', esc(text));

const PHRASES = {
  en: { hint: 'Tell Genie what you feel like', chips: null },
  hi: { hint: 'जीनी को बताइए, क्या खाना है', chips: ['कुछ तीखा चाहिए 300 के अंदर', 'दो मसाला डोसा चाहिए', 'आज कुछ हल्का खाना है'] },
};
let lang = localStorage.getItem('twiggy_lang') || 'en', chosenChips = [];

function trail(name, args, r, ok) {
  if (!ok) return name === 'add_to_cart' ? `Left out a dish: ${r.error?.message || 'not safe for you'}` : `Tried again: ${(r.error?.message || 'no luck').toLowerCase()}`;
  if (name === 'search_restaurants') {
    const { diet, allergens, extra_allergens: extra } = r.applied_profile_filters, avoid = [...new Set([...allergens, ...extra])];
    const best = r.restaurants.slice(0, 3).map((x) => x.name);
    return [`Checked ${r.checked.dishes} dishes at ${r.checked.restaurants} open restaurants`,
      r.checked.not_for_you ? `Left out ${r.checked.not_for_you} that break your ${avoid.length ? `${allergenText(avoid)} ${avoid.length > 1 ? 'allergies' : 'allergy'}${diet === 'nonveg' ? '' : ' or diet'}` : 'diet'}` : '',
      best.length ? `${r.count} ${r.count === 1 ? 'restaurant fits' : 'restaurants fit'}, starting with ${best.join(', ')}` : 'Nothing fits those filters'];
  }
  if (name === 'get_menu') return `Read the menu at ${r.restaurant.name}: ${r.dishes.filter((d) => d.allowed_for_you).length} of ${r.dishes.length} dishes suit you`;
  if (name === 'add_to_cart') {
    const d = r.items.find((i) => i.dish_id === args.dish_id), u = me();
    return `Added ${d?.name || 'a dish'} from ${r.restaurant.name}${u.allergens.length ? `, checked for ${allergenText(u.allergens)}` : ''}`;
  }
  if (name === 'preview_order') return `Worked out the total, ${rupees(r.total)}, and the time to your address`;
  return { update_cart_item: 'Changed the quantity', place_order: 'Sent the order to the restaurant', track_order: 'Checked your order', cancel_order: 'Cancelled the order' }[name] || '';
}

function outcome(name, r, ok) {
  if (!ok) return (r.error?.code || 'error').replace(/_/g, ' ').toLowerCase();
  if (name === 'search_restaurants') return `${r.count} restaurants`;
  if (name === 'get_menu') return r.restaurant.name;
  if ('total' in r && 'item_count' in r) return r.item_count ? `${r.item_count} in cart, ${rupees(r.total)}` : 'cart is empty';
  if (name === 'preview_order') return rupees(r.total);
  return (r.status || 'done').replace(/_/g, ' ').toLowerCase();
}

const optionCard = (d) => `<li class="option"><div class="tint">${plate(d.name)}</div><div class="option-text"><b>${vegMark(d.veg_type)} ${esc(d.name)}</b><span>${esc(d.restaurant)}</span><span>${rupees(d.price)}, ${d.eta_minutes} min</span><span>${SPICE[d.spice_level]}, rated ${d.rating}</span></div><span class="step-slot" data-slot="${d.id}" data-name="${esc(d.name)}">${stepper(d.id, d.name)}</span></li>`;

export const bill = (p) => `<div class="bill"><h3>${esc(p.restaurant.name)}</h3><ul>${p.items.map((i) => `<li>${plate(i.name)}<span>${i.quantity} × ${esc(i.name)}</span><b>${rupees(i.line_total)}</b></li>`).join('')}</ul>
  <dl><dt>Delivery</dt><dd>Free</dd><dt>Total</dt><dd class="sum">${rupees(p.total)}</dd></dl><p>To ${esc(p.delivery_address)}<br>In about ${p.eta_minutes} minutes</p></div>`;

function dropReplies() { $$('.replies', $('#genie')).forEach((r) => r.remove()); }
function tick(li, lines) {
  const ol = $('.trail ol', li);
  for (const text of [lines].flat().filter(Boolean)) {
    if ([...ol.children].some((x) => x.textContent === text)) continue;
    ol.insertAdjacentHTML('beforeend', `<li>${esc(text)}</li>`);
    $('.trail', li).hidden = false;
  }
  scroll();
}

function finish(li, s) {
  const again = s.flags.asked_again;
  if (s.preview || again) {
    if (s.preview) li.insertAdjacentHTML('beforeend', bill(s.preview));
    const row = document.createElement('div'); row.className = 'replies';
    row.innerHTML = `<button class="btn" type="button">${again ? "Yes, I'm sure" : `Place order, ${rupees(s.preview.total)}`}</button><button class="btn quiet" type="button">${again ? 'No, go back' : 'Change something'}</button>`;
    const [yes, no] = row.children;
    yes.onclick = () => { row.remove(); send('yes'); };
    no.onclick = () => { row.remove(); if (again) send('no'); else $('#say').focus(); };
    li.append(row);
    if (s.preview && wide()) location.hash = '#/cart';
  }
  if (s.options?.length) {
    const ul = document.createElement('ul'); ul.className = 'options'; ul.innerHTML = s.options.map(optionCard).join('');
    if (s.preview) li.insertAdjacentHTML('beforeend', '<p class="or-these">Or one of these instead</p>');
    li.append(ul);
    if (!s.preview && wide()) showPicks(s.options, lastSearch);
  }
  if (s.flags.ordered) {
    store.live = s.flags.order; changed('order');
    if (wide()) location.hash = `#/order/${encodeURIComponent(s.flags.order.order_id)}`;
    li.insertAdjacentHTML('beforeend', `<a class="btn" href="#/order/${encodeURIComponent(s.flags.order.order_id)}">See your rider on the map</a>`);
  }
  setCart(s.cart);
  if (s.flags.ordered) orderPlaced(s.flags.order);
  speak(s.text);
  scroll();
}

export async function send(text) {
  text = text.trim();
  if (busy || !text) return;
  busy = true;
  $('#chips').innerHTML = '';
  $('#genie').classList.add('thinking');
  dropReplies();
  $$('.trail[open]').forEach((d) => { d.open = false; });
  bubble('mine', esc(text));
  const li = bubble('genie', '<details class="trail" open hidden><summary>What I checked</summary><ol></ol></details><p class="doing"><span class="steam"><i></i><i></i><i></i></span><span class="what">Thinking</span></p><div class="said"></div>');
  const steps = [], pending = [];
  lastSearch = {};
  let said = '';
  try {
    const res = await fetch('/api/genie/chat', { method: 'POST', headers: { 'content-type': 'application/json', accept: 'text/event-stream', authorization: `Bearer ${store.token}` }, body: JSON.stringify({ message: text, conversation_id: conversation }) });
    if (res.status === 401) { changed('signed-out'); return; }
    if (!res.ok) throw new Error((await res.json()).error?.message);
    const reader = res.body.getReader(), dec = new TextDecoder();
    for (let buf = ''; ;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      for (let i; (i = buf.indexOf('\n\n')) >= 0; buf = buf.slice(i + 2)) {
        const line = buf.slice(0, i).split('\n').find((l) => l.startsWith('data: '));
        if (!line) continue;
        const ev = JSON.parse(line.slice(6));
        if (ev.type === 'tool_call') { pending.push(ev.args); $('.what', li).textContent = DOING[ev.name] || 'Working on it'; }
        else if (ev.type === 'tool_result') { const args = pending.shift(); steps.push({ ...ev, args }); if (ev.name === 'search_restaurants' && ev.ok) lastSearch = args; tick(li, trail(ev.name, args, ev.result, ev.ok)); }
        else if (ev.type === 'cart') setCart(ev.cart);
        else if (ev.type === 'text') { $('.doing', li)?.remove(); said += ev.delta; $('.said', li).innerHTML = md(said); scroll(); }
        else if (ev.type === 'done') finish(li, ev.summary);
      }
    }
    if (steps.length) {
      const d = document.createElement('details'); d.className = 'trace';
      d.innerHTML = `<summary>See the ${steps.length} ${steps.length === 1 ? 'tool' : 'tools'} Genie used</summary><ol>${steps.map((s) => `<li class="${s.ok ? '' : 'bad'}"><details><summary><b>${esc(s.name)}</b> ${esc(outcome(s.name, s.result, s.ok))}</summary><pre>${esc(JSON.stringify({ sent: s.args, received: s.result }, null, 2))}</pre></details></li>`).join('')}</ol>`;
      li.append(d); scroll();
    }
  } catch (e) {
    $('.doing', li)?.remove();
    $('.said', li).innerHTML = md(`${e.message || 'I lost the connection.'} Check your orders, then send that again.`);
  } finally {
    busy = false;
    $('#genie').classList.remove('thinking');
  }
}

function setLanguage() {
  $('#lang').innerHTML = `<span class="${lang === 'en' ? 'on' : ''}">English</span><span lang="hi" class="${lang === 'hi' ? 'on' : ''}">हिंदी</span>`;
  $('#say').placeholder = PHRASES[lang].hint;
  if (!$('.mine', list())) chips(PHRASES[lang].chips || chosenChips);
}
function chips(items) {
  $('#chips').innerHTML = items.map((s) => `<button type="button">${esc(s)}</button>`).join('');
  $$('#chips button').forEach((b) => { b.onclick = () => send(b.textContent); });
}

export async function startGenie() {
  voice?.setWake(false);
  conversation = crypto.randomUUID();
  $('#genie').innerHTML = `<header><span class="face">${genieFace}</span><div><h2>Genie</h2><button type="button" class="link" id="new-chat">New chat</button></div><div class="voice"><button type="button" id="lang" aria-label="Switch language"></button><button type="button" id="speak" aria-pressed="false" aria-label="Read replies aloud"><svg viewBox="0 0 24 24"><path fill="currentColor" d="M4 9v6h4l5 4V5L8 9H4Zm11.5 3a4 4 0 0 0-2-3.4v6.8a4 4 0 0 0 2-3.4Zm-2-7v2.1a5.2 5.2 0 0 1 0 9.8V19a7.2 7.2 0 0 0 0-14Z"/></svg></button></div></header>
    <ol id="messages" aria-live="polite"></ol><div id="chips"></div>
    <p id="hearing" role="status" hidden><span class="steam"><i></i><i></i><i></i></span><span id="hearing-text"></span><button type="button" class="link" id="stop">Cancel</button></p>
    <form id="talk"><button type="button" id="mic" class="round" aria-label="Speak to Genie" hidden><svg viewBox="0 0 24 24"><path fill="currentColor" d="M12 14a3 3 0 0 0 3-3V5a3 3 0 1 0-6 0v6a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-3.08A7 7 0 0 0 19 11h-2Z"/></svg></button>
    <input id="say" autocomplete="off" placeholder="Tell Genie what you feel like" aria-label="Message Genie"><button class="round go" aria-label="Send"><svg viewBox="0 0 24 24"><path fill="currentColor" d="M3 20.5 21 12 3 3.5l2.2 7L14 12l-8.8 1.5z"/></svg></button></form>
    <label class="switch small" id="wake-row" hidden><input type="checkbox" id="wake"><span></span>Say “Hey Genie” to talk, hands free</label>`;
  $('#talk').onsubmit = (e) => { e.preventDefault(); const t = $('#say').value; if (!busy) { voice?.cancel(); $('#say').value = ''; send(t); } };
  startVoice();
  $('#new-chat').onclick = () => { if (!busy) { voice?.cancel(); window.speechSynthesis?.cancel(); startGenie(); } };
  $('#speak').onclick = () => { const on = $('#speak').getAttribute('aria-pressed') !== 'true'; $('#speak').setAttribute('aria-pressed', on); if (!on) { saying++; window.speechSynthesis?.cancel(); voice?.resume(); } };
  $('#lang').onclick = () => { lang = lang === 'en' ? 'hi' : 'en'; localStorage.setItem('twiggy_lang', lang); setLanguage(); };
  const hello = await api('/api/genie/hello');
  bubble('genie', `<div class="said">${md(hello.text)}</div>`);
  chosenChips = hello.suggestions;
  setLanguage();
  return hello;
}

const HEARING = { en: "Listening. Take your time, I'll wait until you finish.", hi: 'सुन रहा हूँ। आराम से पूरी बात बोलिए।' };
function startVoice() {
  if (!canListen) return;
  const mic = $('#mic'), wake = $('#wake');
  mic.hidden = false; $('#wake-row').hidden = false;
  voice = createVoice({
    language: () => lang,
    onText: (t) => { $('#say').value = t; },
    onSend: (t) => { if (busy) { $('#say').value = t; return; } $('#say').value = ''; spoken = true; send(t); },
    onState: (mode) => {
      const on = mode === 'listen';
      mic.classList.toggle('on', on); mic.setAttribute('aria-label', on ? 'Send what I said' : 'Speak to Genie');
      $('#hearing').hidden = !on; $('#hearing-text').textContent = HEARING[lang];
      if (mode === 'off') wake.checked = false;
    },
  });
  mic.onclick = () => { if (!busy) { saying++; voice.toggle(); } };
  $('#stop').onclick = () => { saying++; voice.cancel(); };
  wake.onchange = () => { voice.setWake(wake.checked); if (wake.checked) toast('Your browser now listens for “Hey Genie”. Chrome sends the sound to Google to turn it into text.'); };
}
let saying = 0, utterances = [];
const HINGLISH = /\b(?:hai|hain|kar doon|mein|aap|kya|chahiye|khana|dijiye|zaroor)\b/i;
window.speechSynthesis?.getVoices();
const voicesReady = () => new Promise((done) => {
  if (speechSynthesis.getVoices().length) return done();
  speechSynthesis.addEventListener('voiceschanged', done, { once: true });
  setTimeout(done, 700);
});
/** Whole sentences joined into pieces of up to 180 letters: few gaps, and short enough that Chrome does not cut them off. */
const pieces = (text) => (text.match(/[^.!?।]+(?:[.!?।]+|$)/g) || [text]).reduce((out, x) => {
  const last = out.at(-1);
  if (last && last.length + x.length < 180) out[out.length - 1] = last + x; else out.push(x);
  return out;
}, []).map((x) => x.trim()).filter(Boolean);
function bestVoice(hindi) {
  const all = speechSynthesis.getVoices(), is = (v, code) => v.lang.replace('_', '-').startsWith(code);
  const order = hindi
    ? [(v) => is(v, 'hi') && /natural|online/i.test(v.name), (v) => is(v, 'hi') && /google/i.test(v.name), (v) => is(v, 'hi')]
    : [(v) => is(v, 'en-IN') && /natural|online/i.test(v.name), (v) => is(v, 'en-GB') && /google.*female/i.test(v.name), (v) => is(v, 'en') && /natural|google|samantha/i.test(v.name), (v) => is(v, 'en-IN'), (v) => is(v, 'en')];
  for (const fits of order) { const v = all.find(fits); if (v) return v; }
  return null;
}
async function speak(text) {
  const aloud = spoken || $('#speak').getAttribute('aria-pressed') === 'true';
  const talking = spoken;
  spoken = false;
  if (!aloud || !window.speechSynthesis) return;
  const mine = ++saying;
  voice?.pause();
  await voicesReady();
  if (mine !== saying) return;
  const hindi = /[\u0900-\u097f]/.test(text) || HINGLISH.test(text), v = bestVoice(hindi);
  const said = text.replace(/\*\*/g, '').replace(/₹\s?([\d,]+)/g, /[\u0900-\u097f]/.test(text) ? '$1 रुपये' : '$1 rupees').replace(/\s*\n+\s*/g, ' ');
  let ended = false;
  const over = () => {
    if (ended || mine !== saying) return;
    ended = true;
    if (talking && voice && /[?？]\s*$/.test(said)) voice.listen(); else voice?.resume();
  };
  if (speechSynthesis.speaking) { speechSynthesis.cancel(); await new Promise((r) => setTimeout(r, 80)); }
  utterances = pieces(said).map((part, i, all) => {
    const u = new SpeechSynthesisUtterance(part);
    u.lang = v?.lang || (hindi ? 'hi-IN' : 'en-IN'); if (v) u.voice = v;
    u.rate = 1.05;
    if (i === all.length - 1) u.onend = u.onerror = over;
    return u;
  });
  utterances.forEach((u) => speechSynthesis.speak(u));
  setTimeout(over, 4000 + said.length * 110);
}

let lastStatus = {};
onChange((what) => {
  if (what !== 'order' || !store.live || !list()) return;
  dropReplies();
  const { order_id: id, status } = store.live;
  if (lastStatus[id] && lastStatus[id] !== status) note(status === 'CANCELLED' ? 'Your order was cancelled' : STAGES.find(([s]) => s === status)[1]);
  lastStatus[id] = status;
});
export { confirmBox, genieArt };
