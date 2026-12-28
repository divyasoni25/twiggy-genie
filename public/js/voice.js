import { toast } from './core.js';

const WAKE = /(?:hey|hi|hello|ok|okay|हे|हाय)[\s,]+(?:genie|jeanie|jini|jinny|ginny|gini|जीनी|जिनी)\b[\s,.!]*/i;
const WAKE_HI = /(?:हे|हाय)\s+(?:जीनी|जिनी)\s*/;
const MORE_TO_COME = /(?:^|\s)(?:i|i'm|im|i am|want|wanna|need|craving|like|to|for|a|an|the|some|something|and|or|but|with|without|under|below|within|of|from|in|get|give|me|is|have|mujhe|kuch|ke|aur|mein|और|मुझे|कुछ|के|में|या)$/i;
const SHORT_ANSWER = /^(?:yes|yeah|yep|no|nope|ok|okay|sure|haan|nahi|हाँ|हां|नहीं|yes please|place it|go ahead)[.!]?$/i;
const PAUSE = 1500, SURE_PAUSE = 900, LONG_PAUSE = 5000, SHORT_PAUSE = 600, NOTHING_HEARD = 9000;

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
export const canListen = Boolean(Recognition);

export function createVoice({ language, onText, onSend, onState }) {
  if (!canListen) return null;
  let mode = 'off', wake = false, running = false, speaking = false, viaWake = false;
  let kept = '', now = '', sure = false, timer;
  const rec = new Recognition();
  rec.continuous = true; rec.interimResults = true;

  const set = (m) => { mode = m; onState(m); };
  const text = () => `${kept} ${now}`.replace(/\s+/g, ' ').trim();
  const run = () => { if (running || speaking || mode === 'off') return; rec.lang = `${language()}-IN`; try { rec.start(); running = true; } catch { running = false; } };
  const rest = () => { clearTimeout(timer); kept = ''; now = ''; viaWake = false; set(wake ? 'wake' : 'off'); if (running) rec.abort(); else run(); };
  const wait = () => {
    clearTimeout(timer);
    const said = text();
    timer = setTimeout(() => finish(false), !said ? NOTHING_HEARD : SHORT_ANSWER.test(said) ? SHORT_PAUSE : MORE_TO_COME.test(said) ? LONG_PAUSE : sure ? SURE_PAUSE : PAUSE);
  };
  function finish(tapped) {
    const said = text();
    rest();
    if (!said) return;
    if (!tapped && MORE_TO_COME.test(said)) { onText(said); toast('Finish your sentence, then tap send'); } else onSend(said);
  }
  function listen(fromWake = false) { window.speechSynthesis?.cancel(); speaking = false; if (!fromWake) { kept = ''; now = ''; } viaWake = fromWake; sure = false; set('listen'); wait(); run(); }

  rec.onresult = (e) => {
    const heard = [...e.results].map((r) => r[0].transcript).join(' ');
    if (mode === 'wake') {
      if (!WAKE.test(heard) && !WAKE_HI.test(heard)) return;
      listen(true);
    }
    if (mode !== 'listen') return;
    now = viaWake ? heard.split(WAKE_HI).pop().split(WAKE).pop() : heard;
    sure = Boolean(e.results[e.results.length - 1].isFinal);
    onText(text()); wait();
  };
  rec.onerror = (e) => {
    if (e.error !== 'not-allowed' && e.error !== 'service-not-allowed') return;
    wake = false; clearTimeout(timer); set('off');
    toast('Allow the microphone in your browser to talk to Genie');
  };
  rec.onend = () => {
    running = false;
    if (mode === 'listen') { kept = text(); now = ''; viaWake = false; }
    setTimeout(run, 250);
  };
  return {
    toggle: () => (mode === 'listen' ? finish(true) : listen()),
    listen, cancel: () => { onText(''); rest(); },
    listening: () => mode === 'listen',
    setWake: (on) => { wake = on; if (mode !== 'listen') rest(); },
    pause: () => { speaking = true; if (running) rec.abort(); },
    resume: () => { speaking = false; run(); },
  };
}
