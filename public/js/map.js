import { esc, store } from './core.js';

const ROUTE = 'M118 86H262Q276 86 276 100V178Q276 192 290 192H486Q500 192 500 206V270Q500 284 514 284H706Q720 284 720 270V226';
const block = (x, y, w, h, fill = '#EEF1EA') => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="10" fill="${fill}"/>`;
const tree = (x, y, s = 1) => `<g transform="translate(${x} ${y}) scale(${s})"><circle r="11" fill="#8CC27A"/><circle cx="-3" cy="-3" r="6" fill="#A8D696"/></g>`;
const house = (x, y, c) => `<g transform="translate(${x} ${y})"><rect width="34" height="26" rx="3" fill="${c}"/><path d="M0 13h34" stroke="#fff" stroke-width="2" opacity=".6"/></g>`;
const pin = (x, y, fill, icon, text, side) => {
  const w = Math.min(190, text.length * 8 + 26), lx = side === 'left' ? -w - 24 : 24;
  return `<g transform="translate(${x} ${y})"><ellipse cy="3" rx="12" ry="4" fill="#0F4A38" opacity=".25"/><path d="M0 2C-8-10-22-18-22-34a22 22 0 1 1 44 0C22-18 8-10 0 2Z" fill="${fill}"/><circle cy="-34" r="15" fill="#fff"/>${icon}
    <rect x="${lx}" y="-49" width="${w}" height="30" rx="9" fill="#fff"/><text x="${lx + w / 2}" y="-29" text-anchor="middle" font-size="15" font-weight="600" fill="#16261F">${esc(text)}</text></g>`;
};
const RIDER = `<g id="bike"><ellipse cy="17" rx="26" ry="5" fill="#0F4A38" opacity=".25"/><circle cx="-15" cy="11" r="8" fill="#16261F"/><circle cx="17" cy="11" r="8" fill="#16261F"/><circle cx="-15" cy="11" r="3.2" fill="#C9D3D6"/><circle cx="17" cy="11" r="3.2" fill="#C9D3D6"/>
  <path d="M-22 5h16l6 5h10l5-17h7" stroke="#D0175F" stroke-width="7" fill="none" stroke-linecap="round" stroke-linejoin="round"/><rect x="-28" y="-20" width="21" height="20" rx="4" fill="#FFC531"/><path d="M-28-12h21" stroke="#E0A512" stroke-width="2.5"/>
  <path d="M-4 0 0-19l13 8" stroke="#0F4A38" stroke-width="8" fill="none" stroke-linecap="round" stroke-linejoin="round"/><circle cx="1" cy="-30" r="9" fill="#C98A5E"/><path d="M-9-29a10 10 0 0 1 20 0z" fill="#0F4A38"/></g>`;

const SCENE = `<rect width="840" height="340" fill="#fff"/>
  ${block(-10, -10, 100, 76)}${block(112, -10, 144, 76)}${block(300, -10, 180, 76)}${block(520, -10, 180, 76, '#CFE8BE')}${block(742, -10, 110, 180)}
  ${block(-10, 108, 100, 66)}${block(112, 108, 144, 66)}${block(300, 108, 180, 66)}${block(520, 88, 180, 176)}${block(742, 190, 110, 74)}
  ${block(-10, 212, 266, 54)}${block(300, 212, 180, 54, '#CFE8BE')}${block(-10, 306, 266, 50)}${block(300, 306, 180, 50)}${block(520, 306, 180, 50)}${block(742, 306, 110, 50)}
  <path d="M-10 268C60 246 90 330 160 312s90-60 150-30 30 60 80 70H-10z" fill="#BFE3EC"/>
  <path d="M0 87H840M0 191H500M276 0V340M500 0V340M98 0V200M720 0V340M260 285H840" stroke="#DCE2DC" stroke-width="20" fill="none"/><path d="M0 87H840M0 191H500M276 0V340M500 0V340M720 0V340M260 285H840" stroke="#fff" stroke-width="2" stroke-dasharray="9 11" fill="none"/>
  ${[[540, 22], [572, 44, 1.2], [612, 20], [650, 46, 1.1], [682, 18], [326, 238, 1.1], [362, 232], [404, 242, 1.2], [448, 232]].map((t) => tree(...t)).join('')}
  ${[[126, 14, '#FFD9E5'], [172, 14, '#FFEDB8'], [212, 22, '#DDEBE6'], [316, 16, '#DDEBE6'], [364, 16, '#FFD9E5'], [424, 24, '#FFEDB8'], [126, 126, '#FFEDB8'], [178, 130, '#DDEBE6'], [316, 124, '#FFD9E5'], [372, 130, '#FFEDB8'], [428, 124, '#DDEBE6'], [540, 108, '#FFEDB8'], [592, 112, '#DDEBE6'], [644, 106, '#FFD9E5'], [540, 160, '#FFD9E5'], [596, 166, '#FFEDB8'], [540, 214, '#DDEBE6'], [600, 218, '#FFD9E5'], [756, 40, '#FFD9E5'], [756, 100, '#DDEBE6'], [756, 206, '#FFEDB8'], [16, 126, '#FFD9E5'], [16, 16, '#FFEDB8']].map((h) => house(...h)).join('')}`;

export function rideMap(el, o, minutes) {
  if (!el) return;
  const at = (stage) => Date.parse(o.timeline.find((s) => s.stage === stage).at);
  const end = at('DELIVERED'), length = end - at('PLACED'), ride = end - at('OUT_FOR_DELIVERY');
  const arrives = Date.now() + o.simulated_seconds_remaining * 1000, over = o.status === 'DELIVERED';
  const cook = '<path d="M-5-43v18M-8-43v5q0 3 3 3t3-3v-5M5-25v-18q-5 3-4 11h4" stroke="#D0175F" stroke-width="2.2" fill="none" stroke-linecap="round"/>';
  const saved = store.account?.addresses?.find((a) => a.text === o.delivery_address)?.label;
  const place = saved === 'Work' ? 'Your work' : saved === 'Other' ? 'Your address' : 'Your home';
  const home = '<path d="M-8-33 0-41l8 8v7H-8z" fill="#0F4A38"/>';
  el.innerHTML = `<svg viewBox="0 0 840 340" role="img" aria-label="Map of your delivery from ${esc(o.restaurant.name)} to your address">${SCENE}
    <path d="${ROUTE}" stroke="#fff" stroke-width="11" fill="none" stroke-linecap="round"/><path class="road" d="${ROUTE}" stroke="#D0175F" stroke-width="6" fill="none" stroke-linecap="round" opacity=".28"/><path class="gone" d="${ROUTE}" stroke="#D0175F" stroke-width="6" fill="none" stroke-linecap="round"/>
    ${pin(118, 82, '#D0175F', cook, o.restaurant.name.slice(0, 20), 'right')}${pin(720, 222, '#0F4A38', home, place, 'left')}${RIDER}</svg><p class="hint">Simulated delivery on a drawn map, with time sped up.</p>`;
  const road = el.querySelector('.gone'), bike = el.querySelector('#bike'), total = road.getTotalLength();
  road.style.strokeDasharray = total;
  const draw = () => {
    const left = over ? 0 : Math.max(0, arrives - Date.now());
    const done = over ? 1 : Math.min(1, Math.max(0, 1 - left / ride));
    const p = road.getPointAtLength(total * done), q = road.getPointAtLength(Math.min(total, total * done + 2));
    road.style.strokeDashoffset = total * (1 - done);
    bike.setAttribute('transform', `translate(${p.x} ${p.y - 8})${q.x < p.x - .5 ? ' scale(-1 1)' : ''}`);
    const map = el.firstElementChild, spare = map.clientWidth - el.clientWidth;
    map.style.marginLeft = `${-Math.min(spare, Math.max(0, p.x / 840 * map.clientWidth - el.clientWidth / 2))}px`;
    if (minutes) minutes.textContent = Math.max(1, Math.ceil(o.eta_minutes * left / length));
  };
  const step = () => { if (!el.isConnected) return; draw(); if (!over) setTimeout(() => requestAnimationFrame(step), 40); };
  setTimeout(step, 0); draw();
}
