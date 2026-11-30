// Shared by index.html and admin.html: API calls, login gate, offline storage (IndexedDB), outbox sync.
// Offline model: plant data is cached by the service worker (sw.js); changes made offline go to an outbox and are
// sent as ordinary submissions when the server is reachable. Submissions are proposals, so replaying them later
// can't clobber anything: the server merges non-overlapping edits and flags real conflicts for an admin.
'use strict';
const K = {me: null, online: true, reauth: false, outbox: [], listeners: []};

// ---------- switches for changes waiting for the owner's check (the UI and UX policy's tier 2, its section 8.5) ----------
// A switched change stays off until a release lists it in K.UX_ON. To try one before that, open any page once with
// ?ux=NAME (several: ?ux=a,b); this browser keeps it until a page is opened with ?ux= and nothing after it. Only the
// names in K.UX_KNOWN are kept (a link can't switch on anything else).
// phone-header: the owner's check on #485, 2026-11-29 (its switch's code goes in the first release after that OK, #554)
K.UX_ON = ['phone-header'];
K.UX_KNOWN = ['offline-state'];
K.ux = name => {
  try {
    const q = new URLSearchParams(location.search);
    if (q.has('ux')) {
      localStorage.setItem('kks-ux', q.get('ux').split(',').filter(n => K.UX_KNOWN.includes(n)).join(','));
      q.delete('ux'); const rest = q.toString();
      history.replaceState(history.state, '', location.pathname + (rest ? '?' + rest : '') + location.hash);
    }
    return K.UX_ON.includes(name) || (localStorage.getItem('kks-ux') || '').split(',').includes(name);
  } catch { return K.UX_ON.includes(name) }
};
// Inside the Android app (window.KKSNative): API calls go to the app's own node through the bridge (the WebView can't
// hand POST bodies to the app); replies arrive via K.nativeReply. Everything else is the same as in a browser.
K.native = window.KKSNative || null;
K.nativeCalls = new Map(); K.nativeSeq = 0;
K.nativeReply = (id, status, text) => { const f = K.nativeCalls.get(id); K.nativeCalls.delete(id); if (f) f([status, text]) };
K.nativeCall = (method, url, body, base64) => new Promise(res => {
  const id = String(++K.nativeSeq); K.nativeCalls.set(id, res);
  if (base64 !== undefined) K.native.requestBytes(id, url, base64);
  else K.native.request(id, method, url, body === undefined ? null : JSON.stringify(body));
});
// ---------- errors in plain words (#371, F2 in docs/UI-UX-POLICY.md) ----------
// The core and the server send an error's kind ("code") with their own text. Their text is shown when it is already a
// sentence ("Wrong username or password."); a terse one ("not found", "admin only") becomes this client's sentence for
// its kind, the same words on every client. The raw text stays on the error as `detail` (and in the console).
K.errorWords = {
  sign_in: 'Your sign-in has ended. Sign in again.',
  not_allowed: "You don't have the right to do that here. Ask an admin if you need it.",
  not_found: "It isn't there any more: someone may have removed it. Open it again to see what is there now.",
  conflict: 'It was changed meanwhile, so this was not saved. Look at the current value and try again.',
  too_large: 'That is too large to send. Choose a smaller file or a shorter text.',
  too_many: 'Too many tries. Wait a few minutes, then try again.',
  invalid: 'That was not accepted. Check what you entered and try again.',
  server: 'The server had a problem, so this was not done. Try again in a moment.',
  unreachable: "Couldn't reach the server. Check the network and try again.",
};
// terse texts that have a sentence of their own
K.errorTerse = {
  'manager only': "Only the plant's manager can do that.",
  'admin only': 'Only an admin can do that.',
  'cross-origin request refused': 'The request came from another page and was refused. Open Walkdown from its own address.',
  'not saved on this device': "This isn't saved on this device for offline use. Connect to the server to see it.",
  'method not allowed': 'This needs a newer Walkdown here or on the server.',
};
K.errorCode = status => ({401: 'sign_in', 403: 'not_allowed', 404: 'not_found', 409: 'conflict', 413: 'too_large', 429: 'too_many'})[status]
  || (status >= 400 && status < 500 ? 'invalid' : 'server');
// a developer's text, not meant for people ("bad submission kind or payload", "action must be start or confirm")
K.devText = t => /^(bad|unknown) |^not a readable image| must be | is required/i.test(t);
K.isSentence = t => typeof t === 'string' && /^[A-Z]/.test(t.trim()) && /[.!?]$/.test(t.trim());
// what to say: a terse text's own sentence; the server's sentence; for a request that was refused (invalid, too large,
// too many, not allowed) its specific text of three words or more made a sentence ("Note: up to 500 characters.");
// else the sentence for the kind
K.errorText = (status, d) => {
  const raw = typeof d?.error === 'string' ? d.error.trim() : '', own = (o, k) => Object.hasOwn(o, k) ? o[k] : undefined;
  const code = own(K.errorWords, d?.code) ? d.code : K.errorCode(status);
  if (own(K.errorTerse, raw)) return K.errorTerse[raw];
  if (K.isSentence(raw)) return raw;
  if (['invalid', 'too_large', 'too_many', 'not_allowed', 'conflict'].includes(code) && raw.split(/\s+/).length >= 3 && !K.devText(raw))
    return raw[0].toUpperCase() + raw.slice(1) + (/[.!?]$/.test(raw) ? '' : '.');
  return K.errorWords[code];
};
K.apiError = (status, d) => {
  const e = new Error(K.errorText(status, d)); e.status = status; e.data = d; e.detail = d?.error || '';
  if (e.detail && e.detail !== e.message) console.info('the server said:', status, e.detail);
  return e;
};
K.nativeResult = ([status, text]) => {
  let d = null; try { d = JSON.parse(text) } catch (e) {}
  if (status >= 400) throw K.apiError(status, d);
  return d;
};

K.api = async (url, body) => {
  if (K.native && url.startsWith('/api/')) return K.nativeResult(await K.nativeCall(body === undefined ? 'GET' : 'POST', url, body));
  let r;
  try {
    r = await fetch(url, body === undefined ? {credentials: 'same-origin'} :
      {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  } catch (e) {
    K.setReauth(await K.accessExpired()); K.setOnline(false);
    e.detail = e.message; try { e.message = K.errorWords.unreachable } catch (x) {}   // (said in plain words; no status: K.isNetErr)
    throw e;  // either way the server can't be used right now: callers queue changes / use the offline copy
  }
  const cached = r.headers.get('X-KKS-From-Cache');  // set by sw.js when it answered from the saved copy
  K.setReauth(cached === 'reauth'); K.setOnline(!cached);
  let d = null; try { d = await r.json() } catch (e) {}
  if (!r.ok) throw K.apiError(r.status, d);
  return d;
};
K.isNetErr = e => !e.status;  // fetch rejects without a status when the server can't be reached
// Behind Cloudflare Access, an expired Access session turns every request into a redirect to the Cloudflare login
// page. fetch() reports that exactly like a network failure, so probe once without following redirects.
K.accessExpired = async () => {
  try { return (await fetch('/api/config', {redirect: 'manual', cache: 'no-store'})).type === 'opaqueredirect' }
  catch (e) { return false }
};
K.setReauth = on => { if (K.reauth !== on) { K.reauth = on; K.renderStatus() } };
// ---------- building elements without markup (no HTML sink takes data) ----------
// K.h(tag, props, ...children) -> a new element; K.svg the same in the SVG namespace. Children: strings and numbers
// become text nodes, nodes go in as they are, arrays are flattened; null, undefined and false are left out. props:
// attributes by name (true = present; false, null or undefined = left out); `on<event>` must be a function and is
// attached with addEventListener (a string is refused: no inline handlers). Attributes that take a URL are refused,
// except an image's or media element's src: a link's href is set on the element itself, through K.safeUrl, where the
// static check sees it. Elements that run or load code (script, iframe, object, ...) are refused.
K.build = (el, props, kids) => {
  const tag = el.localName.toLowerCase();
  if (/^(script|iframe|frame|frameset|object|embed|applet|base|link|meta|style|template|foreignobject|use|animate|set)$/.test(tag))
    throw new TypeError(`K.h: <${tag}> is not built here`);
  for (const [k, v] of Object.entries(props || {})) {
    const name = k.toLowerCase();
    if (name.startsWith('on')) {
      if (v == null || v === false) continue;   // no handler, like any other absent attribute
      if (typeof v !== 'function') throw new TypeError(`K.h: ${k} must be a function`);
      el.addEventListener(name.slice(2), v); continue;
    }
    if (/^(href|xlink:href|action|formaction|srcdoc|data|poster|background|ping|codebase|cite|longdesc|manifest|src|srcset)$/.test(name)
        && !(/^(src|srcset)$/.test(name) && /^(img|source|audio|video|track)$/.test(tag)))
      throw new TypeError(`K.h: set ${k} on the element itself`);
    if (v == null || v === false) continue;
    el.setAttribute(k, v === true ? '' : String(v));
  }
  // a text field takes its direction from what is typed in it (an Arabic note reads right to left), unless told
  if ((tag === 'textarea' || tag === 'input' && (el.type === 'text' || el.type === 'search')) && !el.hasAttribute('dir'))
    el.setAttribute('dir', 'auto');
  el.append(...kids.flat(Infinity).filter(c => c != null && c !== false).map(c => c instanceof Node ? c : String(c)));
  return el;
};
K.h = (tag, props, ...kids) => K.build(document.createElement(tag), props, kids);
// A short code shown as two groups for reading (123 456): the gap is a margin, not a space, so the code copies as
// one (123456).
K.codeGroups = c => { c = String(c ?? ''); return [K.h('span', null, c.slice(0, 3)), K.h('span', {style: 'margin-left:.5em'}, c.slice(3))] };
// Text someone wrote (a note, a name, a description, a custom field): in its own direction (dir=auto: an Arabic note
// reads right to left), and each KKS code in it (also written with spaces, 11 LAB70 AA500) isolated left to right, so
// its digits stay with its letters whatever the text around it. -> a <bdi> (inline), or `tag` with `props` for a block of its own.
K.userText = (s, tag = 'bdi', props = null) => {
  s = String(s ?? '');
  const out = [];
  let i = 0;
  for (const m of s.matchAll(/\d{2} ?[A-Z]{3} ?\d{2} ?[A-Z]{2} ?\d{3}[A-Z0-9]*/gi)) {
    if (m.index > i) out.push(s.slice(i, m.index));
    out.push(K.h('bdi', {dir: 'ltr'}, m[0]));
    i = m.index + m[0].length;
  }
  if (i < s.length) out.push(s.slice(i));
  return K.h(tag, {dir: 'auto', ...props}, out);
};
K.svg = (tag, props, ...kids) => K.build(document.createElementNS('http://www.w3.org/2000/svg', tag), props, kids);
// A URL from data, checked before it becomes a link. Allowed: http and https (a relative URL resolves against
// this page). -> the URL as given, or 'about:blank' for anything else (javascript:, data:, blob:, a URL that doesn't
// parse, no URL at all).
K.safeUrl = (u, schemes = ['http:', 'https:']) => {
  try { if (u != null && schemes.includes(new URL(String(u), location.href).protocol)) return String(u) } catch (e) {}
  return 'about:blank';
};
K.uid = () => [...crypto.getRandomValues(new Uint8Array(16))].map(b => b.toString(16).padStart(2, '0')).join('');

// ---------- IndexedDB: kv (cached session info) + outbox (queued submissions) ----------
K.idb = (() => {
  let p;
  const open = () => p ??= new Promise((res, rej) => {
    const q = indexedDB.open('kks-explorer', 1);
    q.onupgradeneeded = () => { q.result.createObjectStore('kv'); q.result.createObjectStore('outbox', {keyPath: 'client_id'}) };
    q.onsuccess = () => res(q.result); q.onerror = () => rej(q.error);
  });
  const tx = async (store, mode, fn) => { const db = await open(); return new Promise((res, rej) => {
    const t = db.transaction(store, mode), r = fn(t.objectStore(store));
    t.oncomplete = () => res(r?.result); t.onerror = () => rej(t.error);
    t.onabort = () => rej(t.error || new Error('the browser did not keep it')) }) };   // (an abort at commit: quota, a Blob it can't store)
  return {
    get: k => tx('kv', 'readonly', s => s.get(k)), set: (k, v) => tx('kv', 'readwrite', s => s.put(v, k)),
    clear: () => tx('kv', 'readwrite', s => s.clear()),
    queue: it => tx('outbox', 'readwrite', s => s.put(it)), all: () => tx('outbox', 'readonly', s => s.getAll()),
    unqueue: id => tx('outbox', 'readwrite', s => s.delete(id)),
  };
})();

K.onChange = fn => K.listeners.push(fn);
// K.outbox: one item per code, as the pages show them (a queued submit-many stands for one submission per code). A
// refused one stays one item under its stored client_id, so Try again and Discard (and the "refused" count) reach it.
K.emit = async () => {
  K.outbox = (await K.idb.all()).filter(i => i.user === K.me?.user.id).flatMap(i => !i.many ? [i]
    : i.refused ? [{client_id: i.client_id, kind: i.kind, payload: {...i.payload, kks: i.kks.join(', ')}, refused: i.refused, ...(i.note ? {note: i.note} : {})}]
    : i.kks.map((k, n) => ({client_id: i.client_id + '-' + n, kind: i.kind, payload: {...i.payload, kks: k}, ...(i.note ? {note: i.note} : {})})));
  K.renderStatus(); K.listeners.forEach(f => f()) };

// ---------- overlay screens (login, setup, password link, offline lock) ----------
// (The form is centred by its margin, not by the flex box: a form taller than the window, at 200 % zoom on a phone,
// then scrolls from its top instead of losing its title and first fields above the window, #449.)
K.css = `#kov{position:fixed;inset:0;z-index:200;background:var(--chrome,#1c2730);color:var(--ink,#e9eef2);display:flex;overflow-y:auto;font:14px/1.45 system-ui,sans-serif;padding:16px}
#kov form,#kov .box{margin:auto;background:var(--chrome2,#243440);border:1px solid var(--line,#3a5061);border-radius:10px;padding:20px;width:100%;max-width:360px;display:flex;flex-direction:column;gap:10px}
#kov h1{font-size:18px;margin:0}#kov p{margin:0;color:var(--muted,#94a6b4)}#kov input{padding:9px 10px;border-radius:6px;border:1px solid var(--line,#3a5061);background:var(--chrome,#1c2730);color:inherit;font:inherit}
#kov button{background:var(--accent,#ff7a1a);color:#1c2730;border:0;border-radius:6px;padding:9px;font-weight:650;cursor:pointer;font:inherit}#kov button.back{background:none;border:1px solid var(--line,#3a5061);color:inherit;font-weight:400}#kov .err{color:var(--bad,#ff5a5a);min-height:1em}`;
// The overlay screen, holding these nodes (K.h).
K.overlay = (...nodes) => {
  if (!document.getElementById('kovcss')) { const s = document.createElement('style'); s.id = 'kovcss'; s.textContent = K.css; document.head.appendChild(s) }
  let o = document.getElementById('kov'); if (!o) { o = document.createElement('div'); o.id = 'kov'; document.body.appendChild(o) }
  o.replaceChildren(...nodes); return o;
};
// A box on the overlay: a title, a text, and optionally a button (its label, what it does).
K.box = (title, text, button, onclick) => K.overlay(K.h('div', {class: 'box'}, K.h('h1', null, title), K.h('p', null, text),
  button ? K.h('button', {onclick}, button) : null));
// back: optional; adds "← Back" (also Esc) for forms reached from a choice screen. more: optional nodes under the
// buttons. A field with `plain` is typed as it is (a username, a code): phones neither capitalise nor correct it.
K.form = (title, sub, fields, button, onsubmit, back, more) => {
  const h = K.h;
  const o = K.overlay(h('form', {autocomplete: 'on'}, h('h1', null, title), sub ? h('p', null, sub) : null,
    fields.map(f => h('input', {name: f.name, type: f.type || 'text', placeholder: f.label, 'aria-label': f.label || null, autocomplete: f.ac || 'off',
                                value: f.value || null, readonly: !!f.value, required: !f.optional,
                                autocapitalize: f.plain ? 'none' : null, autocorrect: f.plain ? 'off' : null, spellcheck: f.plain ? 'false' : null})),
    h('div', {class: 'err', role: 'alert'}), h('button', null, button), back ? h('button', {type: 'button', class: 'back'}, '← Back') : null, more));
  const f = o.querySelector('form'); f.querySelector('input:not([readonly])')?.focus();
  if (back) { f.querySelector('.back').onclick = back; f.onkeydown = e => { if (e.key === 'Escape') back() } }
  f.onsubmit = async e => { e.preventDefault(); const v = Object.fromEntries(new FormData(f)); f.querySelector('.err').textContent = '';
    try { await onsubmit(v) } catch (err) { f.querySelector('.err').textContent = K.isNetErr(err) ? 'Cannot reach the server.' : err.message } };
};
const pwFields = [{name: 'password', type: 'password', label: 'New password (10+ characters)', ac: 'new-password'},
                  {name: 'password2', type: 'password', label: 'Repeat password', ac: 'new-password'}];
// (a status, so the form shows these words: an error without one reads as "Cannot reach the server.")
const samePw = v => { if (v.password !== v.password2) throw Object.assign(new Error('Passwords differ.'), {status: 400}) };
const done = () => { history.replaceState(null, '', location.pathname); location.reload() };

// Resolves with /api/me when the app may proceed (online, or offline within the lease). Otherwise shows a screen.
K.start = async () => {
  K.renderStatus();
  const h = new URLSearchParams(location.hash.slice(1));
  const cfg = K.cfg = await K.api('/api/config').catch(() => null);
  if (cfg) document.title = (cfg.plant_name ? cfg.plant_name + ' — ' : '') + 'Walkdown';
  if (cfg?.mode === 'peer') document.documentElement.classList.add('peer');
  if (cfg?.app) document.documentElement.classList.add('app');   // inside the Android app: it has its own header and back
  if (cfg?.mode === 'peer' && !cfg.node.joined) {
    if (cfg.node.removed) await K.wipe();   // removed from the plant: nothing of it stays in this browser either
    return new Promise(() => K.joinScreen(cfg));
  }
  if (h.get('setup')) return new Promise(() => K.form('Create the manager account', 'One-time link from the server console. The manager is the top account: it promotes admins and can hand the role over later.',
    [{name: 'full_name', label: 'Your full name', ac: 'name'}, {name: 'position', label: 'Position at the company (job title)', ac: 'organization-title'},
     {name: 'username', label: 'Username', ac: 'username'}, ...pwFields], 'Create manager', async v => {
      samePw(v); await K.api('/api/setup', {token: h.get('setup'), username: v.username, password: v.password, full_name: v.full_name, position: v.position}); done() }));
  if (h.get('reset')) {
    const info = await K.api(`/api/token-info?kind=reset&token=${encodeURIComponent(h.get('reset'))}`).catch(e => ({error: e.message}));
    // (who can make a new one, as the sign-in screen's line says; and the way back to sign in, #462)
    if (info.error) { K.box('Link not valid', `${info.error} Ask your plant's manager for a new one (an admin can also make one for a member).`, 'Back to sign in', done); return new Promise(() => {}) }
    return new Promise(() => K.form('Set your password', '', [{name: 'u', label: '', value: info.username, ac: 'username'}, ...pwFields], 'Save password', async v => {
      samePw(v); await K.api('/api/password-reset', {token: h.get('reset'), password: v.password}); done() }));
  }
  try {
    const me = await K.api('/api/me');
    K.me = me; K.setOnline(true);
    await K.renewLease();
    await K.emit(); K.flushSoon(500); K.convertPhotos();   // (photos left converting by an earlier visit)
    K.watchChanges(); K.watchLease(); K.offline.auto();
    return me;
  } catch (e) {
    if (e.status === 401) {
      await K.wipe();
      return new Promise(() => K.signIn(cfg));
    }
    const c = await K.idb.get('me');
    if (c && c.lease_until > Date.now()) {
      K.me = c; K.lease = c.lease_until; K.setOnline(false); await K.emit(); K.convertPhotos();
      K.watchChanges(); K.watchLease(); K.offline.auto();   // (the poll notices the server again, and sends what waits)
      return c;
    }
    if (K.reauth) {  // remote access sign-in expired and no usable offline copy: send them through the login
      K.box('Sign in again', 'Your remote-access sign-in has expired.', 'Continue', () => location.reload());
      return new Promise(() => {});
    }
    K.box('Offline', c ? K.leaseOver(c) : 'Cannot reach the server, and this device has no offline copy yet.', 'Retry', () => location.reload());
    return new Promise(() => {});
  }
};
// Offline access lasts offline_days after the last time the server confirmed the session (the start of a page, and
// about hourly while a page is open and connected). Nothing else ends it: when the time is up the app says so and
// waits for the server; what was queued stays on the device and is sent after that.
K.leaseOver = c => `Offline access on this device expired (it lasts ${c.offline_days} days after the last sign-in check). Connect to the server to continue. Changes and photos you made offline are kept on this device and are sent then.`;
K.renewLease = async () => {
  K.lease = Date.now() + K.me.offline_days * 864e5; K.leaseAt = Date.now();
  const {lease_until, ...me} = K.me;
  await K.idb.set('me', {...me, lease_until: K.lease});
};
K.watchLease = () => {
  if (K.leaseTimer || K.cfg?.mode === 'peer') return;
  K.leaseTimer = setInterval(() => {
    if (K.online || !K.lease || Date.now() < K.lease || document.getElementById('kov')) return;
    K.box('Offline', K.leaseOver(K.me), 'Retry', () => location.reload());
  }, 20000);
};

// The way back in after a forgotten password (#449; the same words on every client's sign-in form, tests/test_forgot_password.py):
// the manager (or an admin, for a member) makes a one-time password link (admin.html → Users → Password link, /api/users/N/reset); the
// manager's own comes from the server's command line (kks-server reset-password, reset-manager).
K.forgotPassword = "Forgot your password? Ask your plant's manager for a password link (an admin can also make one for a member), and use it within 3 days to set a new one. If you are the manager, whoever runs the plant's server makes the link with kks-server reset-password --user NAME.";
// The sign-in screen. Where the manager has set a sign-up code (/api/config: signup), it also leads to "Request an
// account": the request waits for an admin (Manage → Users); until then signing in says so.
K.signIn = cfg => K.form(cfg?.plant_name || 'Walkdown', cfg?.setup_needed ? 'No manager account exists yet: use the setup link printed on the server console.' : 'Sign in to see plant data.',
  [{name: 'username', label: 'Username', ac: 'username', plain: true}, {name: 'password', type: 'password', label: 'Password', ac: 'current-password'}], 'Sign in',
  async v => { await K.api('/api/login', v); location.reload() }, null,
  [cfg?.setup_needed ? null : K.h('p', {id: 'forgotPw'}, K.forgotPassword),   // (no manager yet: nobody to ask)
   cfg?.signup ? K.h('button', {type: 'button', class: 'back', id: 'signup', onclick: () => K.signUp(cfg)}, 'No account yet? Request one') : null,
   K.h('button', {type: 'button', class: 'back', id: 'signinAbout', onclick: () => K.about()}, 'About Walkdown')]);
K.signUp = cfg => K.form('Request an account', 'You need the sign-up code your manager gives the team. An admin then approves the request before the account works.',
  [{name: 'code', label: 'Sign-up code', plain: true}, {name: 'full_name', label: 'Your full name', ac: 'name'},
   {name: 'position', label: 'Position at the company (job title)', ac: 'organization-title'},
   {name: 'username', label: 'Username (letters, digits, . _ - @)', ac: 'username', plain: true}, ...pwFields], 'Send the request',
  async v => { samePw(v);
    await K.api('/api/signup', {code: v.code, username: v.username.trim(), full_name: v.full_name, position: v.position, password: v.password});
    K.box('Request sent', `An admin has to approve it. After that, sign in as ${v.username.trim()} with the password you chose.`, 'Back to sign in', () => K.signIn(cfg)) },
  () => K.signIn(cfg));

// ---------- About: the main page's About button, Manage → About, the sign-in screen ----------
// What Walkdown is; this server's version and the commit it was built from, with a link to exactly that source (the
// AGPL's offer of the Corresponding Source to everyone who uses the server over the network, §13); the third-party
// parts of this web app and of the server with their licences; the course photos' credits. All from /api/about
// (public; the shared content is data/about.json, made by tools/about.py), which the service worker keeps for offline.
K.aboutView = a => {
  const h = K.h, d = a.about;
  const link = (text, url) => { const l = h('a', {target: '_blank', rel: 'noopener noreferrer'}, text); l.href = K.safeUrl(url); return l };
  const licence = id => d.licenses[id] || {name: id, url: '', text: ''};
  const text = t => h('pre', {class: 'kab-text'}, t);
  const part = (c, on) => h('li', null, link(c.name, c.url), c.platforms[on] === 'system' ? ' (the system\'s copy)' : c.version ? ' ' + (/^[0-9a-f]{40}$/.test(c.version) ? 'commit ' + c.version.slice(0, 12) : c.version) : '',
    ' · ', c.license_name, h('div', {class: 'kab-sub'}, c.use),
    c.notice ? h('details', null, h('summary', null, 'Copyright and licence notice'), text(c.notice)) : null);
  const parts = on => [h('h2', null, d.platforms[on].title), h('p', {class: 'kab-sub'}, d.platforms[on].note),
    h('ul', {class: 'kab-list'}, d.components.filter(c => c.platforms[on]).map(c => part(c, on)))];
  const used = [...new Set([d.license.id, ...d.components.filter(c => c.platforms.web || c.platforms.server).flatMap(c => c.license_ids)])].sort();
  return h('div', {class: 'kab'},
    h('h1', null, d.name), h('p', null, d.summary),
    // (a build with local changes: the link is the commit it started from, and says so)
    h('p', {class: 'kab-version'}, `Server version ${a.version}`,
      a.commit ? [', commit ', h('code', null, a.commit.slice(0, 12)), a.modified ? ' with local changes' : ''] : ' (commit unknown)', '. ',
      link(!a.commit ? 'Source code' : a.modified ? 'Source code of that commit, without this build\'s local changes (they are not published)'
                                                  : 'Source code of this version', a.source), '.'),
    h('p', null, `By ${d.developer}. Licence: `, link(d.license.name, d.license.url), '.'),
    h('p', {class: 'kab-sub'}, d.notice),
    h('p', {class: 'kab-links'}, link('Home page', d.links.homepage), link('Report a problem', d.links.issues), link('Help', d.links.help)),
    d.accessibility ? K.aboutAccessibility(d.accessibility, link) : null,
    parts('web'), parts('server'),
    h('h2', null, 'Course photos'),
    h('ul', {class: 'kab-list'}, d.photos.map(p => h('li', null, h('span', null, p.text), p.links.length ? h('div', {class: 'kab-sub'}, p.links.map((l, i) => [i ? ' · ' : '', link(l.text, l.url)])) : null))),
    h('h2', null, 'Licences'),
    used.map(id => licence(id).text ? h('details', null, h('summary', null, licence(id).name), text(licence(id).text))
                                    : h('p', {class: 'kab-licence'}, link(licence(id).name, licence(id).url))));
};
// the accessibility statement (the UI/UX policy's T11, #440; the README's "Accessibility" says the same): what works,
// the known gaps with their issues, how to report a barrier. Plain text from about.json; its issue numbers and its
// address become links.
K.aboutAccessibility = (a, link) => {
  const h = K.h, issues = 'https://github.com/5wHN28Dg/kks-explorer/issues';
  // (in the text's own colour, underlined: the accent is under 7:1 on phones, the profile's floor for a list's text)
  const plain = l => { l.classList.add('kab-plain'); return l };
  const linked = t => t.split(/(https:\/\/\S+|#\d+)/).map((x, i) => i % 2 === 0 ? x
    : plain(x.startsWith('#') ? link(x, issues + '/' + x.slice(1)) : link(x, x)));
  return [h('h2', null, 'Accessibility'), a.intro.map(p => h('p', null, linked(p))),
    h('p', null, 'Known gaps:'), h('ul', {class: 'kab-list'}, a.gaps.map(g => h('li', null, linked(g)))),
    h('p', null, linked(a.report)), h('p', null, link('The accessibility statement in the README', a.url))];
};
K.aboutCss = `#kabout{width:min(720px,94vw);max-height:88vh;padding:0;border:1px solid var(--line,#3a5061);border-radius:10px;background:var(--chrome2,#243440);color:var(--ink,#e9eef2);font:14px/1.45 system-ui,sans-serif}
#kabout::backdrop{background:rgba(0,0,0,.55)}#kabout .kab-close{position:sticky;top:8px;float:right;margin:8px;background:var(--chrome,#1c2730);color:inherit;border:1px solid var(--line,#3a5061);border-radius:6px;padding:4px 10px;cursor:pointer;font:inherit}
.kab{padding:4px 18px 18px}.kab h1{font-size:20px;margin:14px 0 4px}.kab h2{font-size:15px;margin:18px 0 4px}.kab p{margin:6px 0}.kab a{color:var(--accent,#ff7a1a)}
.kab .kab-plain{color:inherit;text-decoration:underline}.kab-sub{color:var(--muted,#94a6b4);font-size:12.5px}.kab-links{display:flex;gap:14px;flex-wrap:wrap}.kab-list{margin:4px 0;padding-left:20px}.kab-list li{margin:4px 0}
.kab details{margin:4px 0}.kab summary{cursor:pointer}.kab-text{white-space:pre-wrap;font-size:11.5px;max-height:40vh;overflow:auto;background:var(--chrome,#1c2730);padding:8px;border-radius:6px;border:1px solid var(--line,#3a5061)}`;
K.aboutStyle = () => {
  if (document.getElementById('kaboutcss')) return;
  const s = document.createElement('style'); s.id = 'kaboutcss'; s.textContent = K.aboutCss; document.head.appendChild(s);
};
// what is shown when /api/about can't be had: offline and never opened before on this device, or the server's error
K.aboutUnsaved = e => K.h('div', {class: 'kab'}, K.h('h1', null, 'Walkdown'),
  K.h('p', null, e?.status ? `The About page could not be loaded. ${e.message}`
                           : 'The About page is not saved on this device yet: open it once while the server can be reached.'));
// -> the About for a page of its own (Manage → About)
K.aboutPage = async () => {
  K.aboutStyle();
  let a, err;
  try { a = await K.api('/api/about') } catch (e) { err = e }
  return a?.about?.format === 'walkdown-about' ? K.aboutView(a) : K.aboutUnsaved(err || {status: 1, message: 'an answer this page does not know'});
};
// the About in a dialog over the page (Escape or Close ends it)
K.about = async () => {
  const body = await K.aboutPage();
  document.getElementById('kabout')?.remove();
  const dlg = K.h('dialog', {id: 'kabout', 'aria-label': 'About Walkdown'});
  const close = K.h('button', {type: 'button', class: 'kab-close', onclick: () => dlg.close ? dlg.close() : dlg.remove()}, 'Close');
  dlg.append(close, body);
  dlg.addEventListener('close', () => dlg.remove());
  document.body.appendChild(dlg);
  if (dlg.showModal) dlg.showModal();
  else { dlg.setAttribute('open', ''); dlg.addEventListener('keydown', e => { if (e.key === 'Escape') dlg.remove() }) }   // (Safari before 15.4)
  close.focus();
  return dlg;
};

// ---------- peer mode: this computer is one person's device; set it up before first use ----------
K.download = (data, name, type = 'application/json') => {
  if (K.native) return K.native.saveFile(name, type, data);   // Android: its own "save as" dialog
  // nosemgrep: web-10-dynamic-url-sink -- a download link to a blob: URL this function made; it saves, never navigates
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([data], {type})); a.download = name;
  document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove() }, 1000);
};
K.importBundle = async file => {
  if (K.native) {
    const b64 = await new Promise((res, rej) => { const fr = new FileReader(); fr.onload = () => res(fr.result.split(',')[1] || ''); fr.onerror = rej; fr.readAsDataURL(file) });
    return K.nativeResult(await K.nativeCall('POST', '/api/bundle/import', undefined, b64));
  }
  const r = await fetch('/api/bundle/import', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/octet-stream'}, body: file});
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw K.apiError(r.status, d);
  return d;
};
K.joinScreen = (cfg, note = '') => {
  const dev = cfg.app ? 'phone' : 'computer';
  const h = K.h;
  const o = K.overlay(h('div', {class: 'box'}, h('h1', null, `Set up this ${dev}`),
    h('p', null, `This ${dev} keeps its own copy of the plant data and syncs with the other devices on the same Wi-Fi.`),
    cfg.node.removed ? h('div', {class: 'err', style: 'margin-bottom:10px'}, `This ${dev} was removed from ${cfg.node.removed.plant || 'the plant'} by ${cfg.node.removed.by || 'an admin'}. Its plant data has been deleted from it. To use it again, join again.`) : null,
    cfg.node.has_plant ? h('p', null, 'It already holds a plant\'s data but is not certified in it yet: import the bundle an admin gave you, or join through the server.') : null,
    h('button', {'data-a': 'qr'}, 'Join with a QR code from an admin'),
    h('button', {'data-a': 'nearby'}, 'Ask an admin on this Wi-Fi (no camera, no files)'),
    h('button', {'data-a': 'server'}, 'Join through the plant server'),
    h('button', {'data-a': 'request'}, 'Join through an admin (no server)'),
    h('button', {'data-a': 'bundle'}, 'Import a bundle an admin gave you'),
    cfg.node.has_plant || cfg.node.can_create === false ? null
      : h('button', {'data-a': 'new', style: 'background:none;border:1px solid var(--line,#3a5061);color:inherit'}, 'Start a new plant (you become its manager)'),
    h('input', {type: 'file', accept: '.kksbundle', hidden: true}), h('div', {class: 'err'}, note),
    h('p', {style: 'font-size:12px;opacity:.7'}, `Device ${(cfg.node.device || 'not created yet').slice(0, 12)}…`)));
  const back = n => K.joinScreen(cfg, n);
  const choices = () => { if (history.state?.join) history.back(); else back() };   // ← Back = the browser's Back
  onpopstate = () => { const n = K.joinNote || ''; K.joinNote = ''; back(n) };
  const sub = (...a) => { history.pushState({join: 1}, ''); K.form(...a, choices); K.back = () => { choices(); return true } };
  K.back = null;   // on the choices themselves, the phone's Back leaves the app
  const file = o.querySelector('input[type=file]');
  file.onchange = async () => {
    try { const r = await K.importBundle(file.files[0]); if (r.joined) return location.reload();
      back(`Imported ${r.entries} entries, but this ${dev} is not certified in that bundle. Ask the admin to import your join request first.`) }
    catch (e) { back(e.message) }
  };
  o.querySelectorAll('button[data-a]').forEach(b => b.onclick = () => ({
    bundle: () => file.click(),
    qr: () => { const cam = K.canScan();
      sub('Join with a QR code', `For when an admin is next to you on the same network: they open Manage → Devices → “Add a device with a QR code”. `
        + (K.native ? 'Fill in your details, then scan their screen.' : cam ? 'Fill in your details, then scan their screen with this computer\'s camera, or paste the code they copied for you.'
                    : `This ${dev} has no camera: ask the admin to copy the code under the QR code for you and paste it here, or go back and choose “Ask an admin on this Wi-Fi”.`),
      [{name: 'full_name', label: 'Your full name', ac: 'name'}, {name: 'position', label: 'Position (job title)'},
       {name: 'username', label: 'Username (if you have an account already, the same one)', ac: 'username'},
       ...(K.native ? [] : [{name: 'invite', label: cam ? 'Invite code (leave empty to use the camera)' : 'Invite code (starts with {"kks_invite"…)', optional: cam}])],
      K.native || cam ? 'Scan the QR code' : 'Join',
      async v => { if (!v.invite) { v.invite = await K.scanQr(); if (!v.invite) return }
        await K.api('/api/node/join-invite', v); K.joinWait(cfg) }) },
    nearby: () => sub('Ask an admin on this Wi-Fi', `An admin's phone or computer on the same Wi-Fi gets your request; when they accept, the plant data comes over the Wi-Fi by itself.`,
      [{name: 'full_name', label: 'Your full name', ac: 'name'}, {name: 'position', label: 'Position (job title)'},
       {name: 'username', label: 'Username (if you have an account already, the same one)', ac: 'username'}], 'Find admins on this Wi-Fi',
      async v => K.pickNearby(cfg, v)),
    server: () => sub('Join through the plant server', `Your normal account on the plant server. The server certifies this ${dev} as yours; afterwards it syncs by itself on the same Wi-Fi.`,
      [{name: 'url', label: 'Server address, e.g. http://192.168.1.20:8420'}, {name: 'username', label: 'Username', ac: 'username'},
       {name: 'password', type: 'password', label: 'Password', ac: 'current-password'}], 'Join',
      async v => { await K.api('/api/node/join-server', v); location.reload() }),
    request: () => sub('Join through an admin', `You get a small file to give an admin (USB, WhatsApp, email). They certify this ${dev} and give you a bundle file back; import it here.`,
      [{name: 'full_name', label: 'Your full name', ac: 'name'}, {name: 'position', label: 'Position (job title)'},
       {name: 'username', label: 'Username (if you have an account already, the same one)', ac: 'username'}], 'Make the request file',
      async v => { const r = await K.api('/api/node/join-request', v);
        K.download(JSON.stringify(r.request, null, 1), `join-${v.username}.kksjoin`);
        cfg.node.device = r.request.device;
        K.joinNote = 'Request file saved. When the admin gives you a bundle, choose "Import a bundle".'; history.back() }),
    new: () => sub('Start a new plant', 'Only if no plant exists yet. This computer creates the plant\'s root key and you become the manager. Back the key up afterwards (Manage → Devices).',
      [{name: 'plant', label: 'Plant name'}, {name: 'full_name', label: 'Your full name', ac: 'name'}, {name: 'position', label: 'Position (job title)'},
       {name: 'username', label: 'Username', ac: 'username'}], 'Create the plant',
      async v => { await K.api('/api/node/new-plant', v); location.reload() }),
  })[b.dataset.a]());
};

// Scanning a QR code: only the Android app can (native scanner). -> the text, or null if cancelled.
K.scanQr = () => new Promise(res => {
  const id = String(++K.nativeSeq); K.nativeCalls.set(id, ([status, text]) => res(status === 200 ? text : null));
  K.native.scanQr(id);
});
// Scanning an invite without the app: this computer's camera, read by BarcodeDetector where the browser has it, else
// our zxing-cpp build (kks-wasm.js, decision 0037). -> the text, or null if cancelled.
K.canScan = () => !!(K.native ? K.native.scanQr : navigator.mediaDevices?.getUserMedia);
if (!K.native) K.scanQr = async () => {
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({video: {facingMode: 'environment'}}) }
  catch (e) { throw new Error(e.name === 'NotFoundError' ? 'No camera found on this computer. Paste the code instead, or choose “Ask an admin on this Wi-Fi”.'
                              : 'The camera could not be used: ' + (e.message || e.name)) }
  let detector = null, zx = null;
  try { if ('BarcodeDetector' in window && (await BarcodeDetector.getSupportedFormats()).includes('qr_code')) detector = new BarcodeDetector({formats: ['qr_code']}) } catch (e) {}
  if (!detector) zx = await import('/kks-wasm.js');
  const box = document.createElement('div');
  box.style.cssText = 'position:fixed;inset:0;z-index:300;background:#000d;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;color:#fff;font:14px system-ui';
  box.innerHTML = '<video playsinline muted style="max-width:90vw;max-height:70vh;border-radius:8px"></video><div>Hold the admin\'s QR code in front of the camera</div><button type="button" style="padding:8px 16px">Cancel</button>';
  document.body.appendChild(box);
  const video = box.querySelector('video'), cv = document.createElement('canvas'), g = cv.getContext('2d', {willReadFrequently: true});
  video.srcObject = stream; await video.play();
  return new Promise(res => {
    let done = false;
    const finish = v => { if (done) return; done = true; stream.getTracks().forEach(t => t.stop()); box.remove(); res(v) };
    box.querySelector('button').onclick = () => finish(null);
    const tick = async () => {
      if (done) return;
      if (video.videoWidth) {
        let text = null;
        try {
          if (detector) text = (await detector.detect(video))[0]?.rawValue || null;
          else {
            cv.width = video.videoWidth; cv.height = video.videoHeight; g.drawImage(video, 0, 0);
            const px = g.getImageData(0, 0, cv.width, cv.height).data, lum = new Uint8Array(cv.width * cv.height);
            for (let i = 0, j = 0; j < lum.length; i += 4, j++) lum[j] = (px[i] * 77 + px[i + 1] * 150 + px[i + 2] * 29) >> 8;
            text = await zx.qrRead(lum, cv.width, cv.height);
          }
        } catch (e) { /* a frame that couldn't be read */ }
        if (text && text.includes('kks_invite')) return finish(text);
      }
      setTimeout(tick, 150);
    };
    tick();
  });
};
// Ask an admin on this Wi-Fi: pick one of the admins' devices found by mDNS (the list refreshes itself).
K.pickNearby = (cfg, who) => {
  const h = K.h;
  const o = K.overlay(h('div', {class: 'box'}, h('h1', null, 'Admins on this Wi-Fi'), h('p', null, 'Pick the device of the admin who is adding you.'),
    h('div', {class: 'list'}, h('p', {style: 'opacity:.7'}, 'Looking…')), h('div', {class: 'err'}), h('button', {type: 'button', class: 'back'}, '← Back')));
  let stop = false;
  o.querySelector('.back').onclick = () => { stop = true; history.back() };
  K.back = () => { stop = true; history.back(); return true };
  const tick = async () => {
    if (stop) return;
    let r; try { r = await K.api('/api/node/nearby') } catch (e) { r = {devices: [], discovery: e.message} }
    const list = o.querySelector('.list');
    list.replaceChildren(...(r.devices.length ? r.devices.map((d, i) => h('button', {type: 'button', 'data-i': i}, `${d.plant || 'a plant'} — ${d.label || d.host}`))
      : [h('p', {style: 'opacity:.7'}, `No admin's device found yet. The admin needs the app open on the same Wi-Fi (finding devices: ${r.discovery || '?'}).`)]));
    list.querySelectorAll('button').forEach(b => b.onclick = async () => {
      stop = true;
      try { await K.api('/api/node/join-invite', {...who, nearby: r.devices[+b.dataset.i]}); K.joinWait(cfg) }
      catch (e) { o.querySelector('.err').textContent = e.message; stop = false; tick() }
    });
    setTimeout(tick, 2000);
  };
  tick();
};
// Join by invite, after the request went out: wait for the admin to accept, then for the first sync.
K.joinWait = cfg => {
  const h = K.h;
  const o = K.overlay(h('div', {class: 'box'}, h('h1', null, `Joining ${cfg.plant_name || 'the plant'}`), h('p', {class: 'st'}, 'Connecting to the admin\'s device…'),
    h('p', {class: 'code', style: 'display:none'}), h('button', {type: 'button', class: 'ok', style: 'display:none'}, 'Yes, the admin\'s screen shows this code'),
    h('div', {class: 'err'}), h('button', {type: 'button', class: 'back'}, 'Cancel')));
  o.querySelector('.ok').onclick = async () => { o.querySelector('.ok').disabled = true; await K.api('/api/node/join-invite', {confirm: true}) };
  let stop = false;
  const cancel = async () => { stop = true; try { await K.api('/api/node/join-invite', {cancel: true}) } catch (e) {} K.joinScreen(cfg) };
  o.querySelector('.back').onclick = cancel; K.back = () => { cancel(); return true };
  const tick = async () => {
    if (stop) return;
    let st; try { st = await K.api('/api/node/join-invite') } catch (e) { st = {state: 'connecting', error: e.message} }
    if (st.state === 'joined') return location.reload();
    const msg = {connecting: 'Connecting to the admin\'s device…', waiting: 'Waiting for the admin to accept on their screen…',
                 confirm: 'The admin accepted. Check the code on their screen first:', syncing: 'Accepted. Getting the plant data…'}[st.state];
    if (st.code) { const c = o.querySelector('.code'); c.style.display = '';
      // as text: the code comes from the local API (#16)
      c.replaceChildren('Code: ', h('b', {style: 'font-size:22px;letter-spacing:3px'}, K.codeGroups(st.code)),
        h('br'), h('span', {style: 'opacity:.7'}, 'The admin sees the same code next to your name. Only continue if it matches.'));
      o.querySelector('.ok').style.display = st.state === 'syncing' ? 'none' : '' }
    if (!msg) { o.querySelector('.st').textContent = st.state === 'cancelled' ? 'Cancelled.' : 'Could not join.';
      o.querySelector('.err').textContent = st.error || ''; o.querySelector('.back').textContent = '← Back'; return }
    o.querySelector('.st').textContent = msg;
    o.querySelector('.err').textContent = st.state === 'connecting' ? (st.error || '') : '';
    setTimeout(tick, 1000);
  };
  tick();
};

// Remove plant data from this device (logout, account revoked, session expired). Queued changes are kept per user.
K.wipe = async () => {
  try { for (const k of await caches.keys()) if (!k.startsWith('kks-shell-')) await caches.delete(k) } catch (e) {}   // all but the app shell
  try { await K.idb.clear() } catch (e) {}
  // a peer (own laptop / the app) that lost its plant: the courses' copies of the progress go too (on a plant server
  // they are the only copy, so logging out keeps them)
  if (K.cfg?.mode === 'peer') try { localStorage.clear() } catch (e) {}
};
K.logout = async () => {
  const n = K.outbox.length;
  if (n && !await K.confirm('Log out?', `${n === 1 ? '1 change is' : n + ' changes are'} not sent yet. They stay on this device and are sent the next time you sign in here.`, 'Log out')) return;
  try { await K.api('/api/logout', {}) } catch (e) {}
  await K.wipe(); location.href = '/';
};

// ---------- submissions + outbox ----------
K.submit = async (kind, payload, note, cid) => {
  const item = {client_id: cid || K.uid(), kind, payload, ...(note ? {note} : {})};   // note: words for the approver
  try { const r = await K.api('/api/submit', item); K.setOnline(true); return r }
  catch (e) {
    if (!K.isNetErr(e)) throw e;
    await K.idb.queue({...item, user: K.me.user.id, ts: Date.now()}); K.setOnline(false); await K.emit(); K.flushSoon();
    return {status: 'queued'};
  }
};
// One photo, or one change to the equipment fields ({changes} or {append}), for several codes: core api.submitMany
// makes an ordinary submission per code. The client_id is a prefix (code i goes as "<prefix>-<i>"), so a retry from the
// outbox duplicates nothing. -> {results: [{status, …} per code]}; offline it is queued like K.submit
// ({status: 'queued'}).
K.submitMany = async (kind, kks, payload, note) => {
  const item = {client_id: K.uid(), kind, kks, payload, ...(note ? {note} : {})};
  try { const r = await K.api('/api/submit-many', item); K.setOnline(true); return r }
  catch (e) {
    if (!K.isNetErr(e)) throw e;
    await K.idb.queue({...item, many: true, user: K.me.user.id, ts: Date.now()}); K.setOnline(false); await K.emit(); K.flushSoon();
    return {status: 'queued'};
  }
};
let flushing = false, flushAgain = false, flushTimer = null;
K.flushSoon = (ms = 20000) => { clearTimeout(flushTimer); flushTimer = setTimeout(K.flush, ms) };
K.flush = async () => {
  if (!K.me) return;
  if (flushing) { flushAgain = true; return }   // (a photo converted meanwhile: one more round once this one ends)
  flushing = true;
  const res = {approved: 0, pending: 0, conflict: 0, failed: 0}, photos = {approved: 0, pending: 0, conflict: 0};
  try {
    for (const it of (await K.idb.all()).filter(i => i.user === K.me.user.id).sort((a, b) => a.ts - b.ts)) {
      // a photo not converted yet: it and everything after it wait for it (sent in order); only one that keeps failing
      // to convert lets the others pass (it stays, and is tried again now and then)
      if (it.raw) { if ((it.tries || 0) >= 3) continue; break }
      if (it.refused) continue;   // a photo the server refused waits for the person (Try again or Discard): it is never dropped
      try {
        const note = it.note ? {note: it.note} : {};
        if (it.many) {   // a submit-many: a status per code
          const r = await K.api('/api/submit-many', {client_id: it.client_id, kind: it.kind, kks: it.kks, payload: it.payload, ...note});
          for (const x of r.results || []) res[x.status] = (res[x.status] || 0) + 1;
        } else {
          const r = await K.api('/api/submit', {client_id: it.client_id, kind: it.kind, payload: it.payload, ...note});
          (it.fresh ? photos : res)[r.status] = ((it.fresh ? photos : res)[r.status] || 0) + 1;
        }
        await K.idb.unqueue(it.client_id); K.setOnline(true);
      } catch (e) {
        if (K.isNetErr(e)) { K.setOnline(false); break }
        if (e.status === 401) { location.reload(); return }
        if (e.status >= 500 || e.status === 408 || e.status === 429) { K.flushSoon(); break }   // the server or a proxy, for now: later
        res.failed++;
        // rejected as invalid: retrying alone won't help. A photo is kept and shown (a proxy's 413 or 403 refuses a
        // good photo too, and the person may no longer have it); other changes can be made again and are dropped.
        if (it.kind === 'photo') await K.idb.queue({...it, refused: String(e.message || `error ${e.status}`).slice(0, 300)});
        else await K.idb.unqueue(it.client_id);
        console.warn('queued submission refused', it.kind, e.message);
      }
    }
  } finally { flushing = false }
  await K.emit();
  const sent = res.approved + res.pending + res.conflict, ph = photos.approved + photos.pending + photos.conflict;
  const msg = [];
  if (ph) msg.push(`${photos.approved ? 'Saved' : 'Sent'} ${ph} photo${ph === 1 ? '' : 's'}` + (photos.pending && photos.approved ? ` (${photos.pending} awaiting approval)` : photos.pending ? ' for approval' : ''));
  if (sent || res.failed) msg.push(`Synced ${sent} offline change(s)` + (res.pending ? ` · ${res.pending} awaiting approval` : '') +
    (res.conflict ? ` · ${res.conflict} conflict(s) for an admin` : '') + (res.failed ? ` · ${res.failed} refused` : ''));
  if (msg.length) K.toast?.(msg.join(' · '));
  if (K.outbox.some(i => !i.raw && !i.refused)) K.flushSoon();
  if (sent || ph) K.listeners.forEach(f => f('synced'));
  if (flushAgain) { flushAgain = false; return K.flush() }
};

// a refused photo (kept in the outbox, see K.flush): send it again, or let it go
K.retryRefused = async id => {
  const it = (await K.idb.all()).find(i => i.client_id === id); if (!it) return;
  const {refused, ...again} = it; await K.idb.queue(again); await K.emit(); return K.flush();
};
K.discardQueued = async id => { await K.idb.unqueue(id); await K.emit() };

// ---------- photos: converted one at a time in the background, sent in the order they were taken ----------
// A photo goes into the outbox at once, as a PNG (`raw`, a Blob, or a data: URL), before it is converted: closing the panel, or the page,
// loses nothing, and the next start carries on. One loop converts the photos oldest first (JPEG XL in the worker, or
// the type the server asks for) and puts the result in place of the PNG; the outbox is then sent as usual, in order
// (K.flush stops at a photo that is not converted yet). `fresh` marks a photo taken online, for the toast's words.
K.queuePhoto = async (canvas, payload, note) => {
  // `raw`: a PNG Blob (decision 0074: a 2560 px photo as a data: URL is a 13-20 MB string that IndexedDB copies on the
  // main thread at every read; a Blob is stored and read by reference, and toBlob encodes off the main thread).
  // Photos queued before are data: URLs, and so is a photo where IndexedDB refuses Blobs (Safari's private windows):
  // both are read below.
  const raw = !(canvas.width && canvas.height) ? null : await new Promise(ok => canvas.toBlob(ok, 'image/png'));
  if (!raw || raw.type !== 'image/png' || !raw.size) throw new Error('The photo could not be kept.');
  const it = {client_id: K.uid(), kind: 'photo', payload, ...(note ? {note} : {}), user: K.me.user.id, ts: Date.now(),
              raw, mp: canvas.width * canvas.height / 1e6, fresh: true};
  try { await K.idb.queue(it) }
  catch (e) { it.raw = canvas.toDataURL('image/png'); await K.idb.queue(it) }   // (made from the canvas: such a browser may not read the Blob back either)
  await K.emit();
  K.convertPhotos();
  return it.client_id;
};
K.converting = null;   // {n, of, kks} while the loop runs
K.convertPhotos = async () => {
  clearTimeout(K.retryPhotos);
  if (K.converting || !K.me) return;
  // one tab converts (two would do the same work twice); without Web Locks, each tab on its own
  if (navigator.locks && !K.photoLock) return navigator.locks.request('kks-photo-convert', {ifAvailable: true}, async l => {
    if (!l) { K.retryPhotos = setTimeout(K.convertPhotos, 30000); return }   // another tab has it
    K.photoLock = true; try { await K.convertPhotos() } finally { K.photoLock = false }
  });
  // what the server takes (/api/config): not known yet (offline at the start, no saved copy) = wait for it, never guess
  K.converting = {n: 0, of: 0, kks: ''};
  if (!K.cfg?.photo_upload) { K.cfg = await K.api('/api/config').catch(() => K.cfg);
    if (!K.cfg?.photo_upload) { K.converting = null; K.retryPhotos = setTimeout(K.convertPhotos, 30000); return } }
  const up = K.cfg.photo_upload;
  let bar = null;
  try {
    for (;;) {
      const L = (await K.idb.all()).filter(i => i.user === K.me.user.id && i.raw).sort((a, b) => a.ts - b.ts);
      if (!L.length) break;
      const it = L.find(i => (i.tries || 0) < 3) || L[0];   // (one that keeps failing goes last)
      K.converting = {n: K.converting.n + 1, of: K.converting.n + L.length, kks: it.payload.kks}; K.renderStatus();
      const est = (up.ms_per_mp || (up.type === 'image/jxl' ? 2500 : 0)) * (it.mp || 2);
      bar = K.progress(`Converting photo ${K.converting.n} of ${K.converting.of} (${it.payload.kks})…`, est, 'photoq');
      let dataUrl = null, failed = null, timer;
      try {
        const src = typeof it.raw === 'string' ? it.raw : URL.createObjectURL(it.raw);
        let c;
        try {
          const img = await new Promise((ok, no) => { const i = K.h('img', {onload: () => ok(i), onerror: () => no(new Error('the saved photo could not be read')), src}) });
          // JPEG XL from an ImageBitmap where the worker can read one (OffscreenCanvas): the pixels never pass the main thread
          const bmp = up.type === 'image/jxl' && typeof OffscreenCanvas === 'function' && typeof createImageBitmap === 'function'
            ? await img.decode().then(() => createImageBitmap(img)).catch(() => null) : null;   // (decode(): off the main thread)
          c = bmp || document.createElement('canvas');
          if (!bmp) { c.width = img.naturalWidth; c.height = img.naturalHeight; c.getContext('2d').drawImage(img, 0, 0) }
        } finally { if (src !== it.raw) URL.revokeObjectURL(src) }
        // a worker the browser stopped without a word (memory, on phones) never answers: give up on this round
        const late = new Promise((_, no) => { timer = setTimeout(() => no(new Error('the converter did not answer')), Math.max(120000, est * 20)) });
        dataUrl = up.type === 'image/jxl' ? await Promise.race([K.jxlEncode(c, up.distance || 1.9, up.effort || 7), late]) : c.toDataURL(up.type, up.q);
      } catch (e) { failed = e; console.warn('photo not converted', e); K.jxlWorker?.terminate(); K.jxlWorker = null }   // (a fresh one next time)
      finally { clearTimeout(timer) }
      bar.done(); bar = null;
      if (failed) {
        // offline before the converter was ever loaded, most likely. The photo is never dropped: it stays as taken and
        // is tried again; after three failures while online it stops holding up the rest and is retried less often.
        const tries = (it.tries || 0) + (K.online && navigator.onLine ? 1 : 0);
        await K.idb.queue({...it, tries}); await K.emit();
        if (tries === 3) K.toast?.(`A photo for ${it.payload.kks} could not be converted (${failed.message}). It stays on this device and is tried again.`);
        K.retryPhotos = setTimeout(K.convertPhotos, tries >= 3 ? 300000 : 30000);
        if (tries >= 3) K.flush();
        break;
      }
      const {raw, mp, tries, ...rest} = it;
      await K.idb.queue({...rest, payload: {...it.payload, dataUrl}});
      await K.emit();
      await K.flush();
    }
  } finally { bar?.done(); K.converting = null; K.renderStatus() }
};
// (the server is back: what waits is sent, whoever noticed first: the poll, or a change that went through)
K.setOnline = on => { if (K.online !== on) { K.online = on; K.renderStatus(); if (on && K.me) { K.flushSoon(500); K.convertPhotos(); K.offline.soon(3000, true) } } };
addEventListener('online', () => { K.flushSoon(500); K.convertPhotos() });
addEventListener('offline', () => K.setOnline(false));

// Changes made elsewhere (another device's edits arriving by sync, an admin's decision) reach an open page by polling
// /api/sync/status: its `rev` moves with every stored change; the page then reloads its data (K.onChange('synced')).
// On a peer (own laptop / the app) the same answer feeds the status line: devices reachable, last sync, internet.
K.watchChanges = () => {
  if (K.watching) return; K.watching = true;
  const every = K.cfg?.mode === 'peer' ? 3000 : 15000;
  const tick = async () => {
    try {
      const st = await K.api('/api/sync/status');
      K.syncStatus = st;
      if (K.cfg?.mode !== 'peer') {
        K.setOnline(true);
        // the server answered with this session: offline access counts from now (at most once an hour)
        if (K.me && Date.now() > (K.leaseAt || 0) + 3600e3) await K.renewLease().catch(() => {});
      } else K.renderStatus();
      if (K.rev != null && st.rev !== K.rev) { K.listeners.forEach(f => f('synced')); K.offline.soon() }
      K.rev = st.rev;
      // a new plant data version became complete on this device (PROTOCOL-v2.md §19): pages load the drawings again
      const pa = st.plant_data ? st.plant_data.active : undefined;
      if (K.plantActive !== undefined && pa !== undefined && pa !== K.plantActive) { K.listeners.forEach(f => f('plantdata')); K.offline.soon() }
      if (pa !== undefined) K.plantActive = pa;
    } catch (e) { if (e.status === 401) return location.reload(); if (K.isNetErr(e)) K.setOnline(false) }
  };
  tick();
  setInterval(() => { if (!document.hidden) tick() }, every);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) tick() });
  addEventListener('online', tick); addEventListener('offline', () => K.renderStatus());
};
K.ago = t => { if (!t) return 'never'; const s = Math.max(0, Date.now() / 1000 - t); return s < 60 ? 'just now' : s < 3600 ? `${Math.round(s / 60)} min ago` : s < 86400 ? `${Math.round(s / 3600)} h ago` : `${Math.round(s / 86400)} d ago` };

// The offline state and the changes waiting to be sent in the apps' words (#487; apps/common/syncwords.nim, Android's
// ui/Status.kt): behind the same switch as theirs, offline-state. Refused changes wait for the person, not to be sent.
K.syncWords = {
  online: 'Online', offline: 'Offline',
  waiting: n => n <= 0 ? '' : n === 1 ? '1 change waiting to be sent' : `${n.toLocaleString('en')} changes waiting to be sent`,
};
K.renderStatus = () => {
  const el = document.getElementById('syncStatus'); if (!el) return;
  const W = K.ux('offline-state') ? K.syncWords : null;
  const n = K.outbox.length, nr = K.outbox.filter(i => i.refused).length,
    q = W ? (n - nr > 0 ? ` · ${W.waiting(n - nr)}` : '') : n ? ` · ${n} queued` : '', cv = (nr ? ` · ${nr} refused` : '') + (K.converting?.of ? ` · converting photo ${K.converting.n} of ${K.converting.of}` : '');
  if (K.cfg?.mode === 'peer') {   // no server here: what matters is which devices this one can sync with
    const st = K.syncStatus; if (!st) { el.textContent = ''; return }
    const r = st.reachable || 0, net = st.internet ?? (navigator.onLine ? null : false);
    el.replaceChildren(K.h('span', {style: `color:${r ? 'var(--ok)' : 'var(--review)'}`}, '●'),
      ` ${r ? `${r} device${r === 1 ? '' : 's'} reachable` : 'No devices reachable'}` + ` · synced ${K.ago(st.last_sync)}`
      + (net === true ? ' · Internet ✓' : net === false ? ' · No internet' : '') + cv);
    el.title = `Devices of this plant found on this network or synced with in the last 3 minutes: ${r}. Your changes are kept on this device and go to the others when they are reachable.`
      + (net == null ? ' (Whether there is internet can\'t be told from here: the browser only knows it is on a network.)' : '');
    return;
  }
  if (K.reauth) {  // a top-level load of the page lets Cloudflare Access show its login, then comes back here
    const a = K.h('a', {style: 'color:var(--accent)'}, 'Sign in again'); a.href = K.safeUrl(location.pathname);
    el.replaceChildren(K.h('span', {style: 'color:var(--review)'}, '●'), ' ', a, q, cv);
    el.title = 'Your remote-access sign-in expired. Working from the copy on this device; ' +
      (W ? 'changes are kept on this device and sent when you have signed in again.' : 'changes are queued.');
    return;
  }
  // offline: how long it still works, said in the line itself once a week or less is left
  const days = K.lease ? Math.max(0, Math.floor((K.lease - Date.now()) / 864e5)) : null, R = K.offline.run;
  const left = !K.online && days != null && days <= 7 ? ` · ${days} day${days === 1 ? '' : 's'} left` : '';
  const dl = R ? ` · saving for offline ${R.of ? Math.floor(100 * R.n / R.of) : 0} %` : '';
  // (in the apps' words the count comes right after the state, as they say it: "Offline · 3 changes waiting to be sent")
  el.replaceChildren(K.h('span', {style: `color:${K.online ? 'var(--ok)' : 'var(--review)'}`}, '●'),
    ` ${K.syncWords[K.online ? 'online' : 'offline']}${W ? q + left : left + q}${cv}${dl}`);
  el.title = K.online ? 'Connected to the server' : 'Working from the copy on this device; ' +
    (W ? 'changes are kept on this device and sent when it reaches the server' : 'changes are queued')
    + (K.lease ? `. Offline access lasts until ${new Date(K.lease).toLocaleString()}.` : '');
};

// Human summary of a submission payload.
K.describe = (kind, p) => ({
  equipment: () => [...Object.entries(p.changes || {}).map(([f, v]) => `${f} → ${f === 'custom' ? v.map(c => c.k + ': ' + c.v).join('; ') || '(none)' : v || '(empty)'}`),
                     ...Object.entries(p.append || {}).map(([f, v]) => `${f} + ${v}`)].join(' · '),
  review: () => !p.data ? `tag ${p.tag_id}: clear the review decision` : p.data.status === 'rejected' ? `tag ${p.tag_id}: not a tag` : `tag ${p.tag_id}: confirm as ${p.data.kks}${p.data.suffix || ''}${p.data.isa ? ' (' + p.data.isa + ')' : ''}`,
  link: () => `${p.on === false ? 'unlink' : 'link'} ${p.kks} ${p.on === false ? 'from' : 'to'} procedure ${p.proc} step ${p.step}`,
  photo: () => `new ${String(p.caption || '').startsWith('Tag plate') ? 'tag plate photo' : 'photo'} for ${p.kks}${p.caption ? ': ' + p.caption : ''}${p.floor ? ` (floor ${p.floor})` : ''}`,
  photo_delete: () => `delete photo ${p.photo_id.slice(0, 8)}`,
  tag_add: () => `mark a missed tag on ${p.sheet}: ${p.kks ? (p.isa ? p.isa + ' ' : '') + p.kks + (p.suffix || '') : '(code not given)'}`,
  tag_remove: () => `remove hand-added tag ${p.id.slice(0, 8)}`,
}[kind] || (() => kind))();

// ---------- the whole plant on this device: "Download for offline" ----------
// Pages keep what they happen to open (sw.js). This keeps everything, so that after one download any drawing, tag,
// photo, procedure and course opens without the server: the list of the program's and the plant's files comes from
// the server (GET /api/offline), the person's state and every photo in it are added here, and the service worker
// fetches and stores each one (its `keep` message), answering only when the file is in its cache. Photos are kept as
// they are stored (the full picture: there are no thumbnails, and the panel shows the picture itself).
// - K.offline.state (IndexedDB 'offline'): {on, done, version, plant_data, files, bytes, at, error, quota, persisted}.
// - Resumable: a file that is already there is not fetched again (drawings and photos never; the rest only when the
//   server's list changed), so an interrupted download carries on where it stopped: by itself at the next start, when
//   the server is reachable again, and after plant data or anyone's changes arrive.
// - Honest: it is "ready" only when every file answered "saved". A full disk, a lost connection or a signed-out
//   session stop it, and the card says which.
K.offline = {
  state: null, run: null, listeners: [], timer: null, again: false, agains: 0, ranAt: 0,
  can: () => !K.native && K.cfg?.mode === 'server' && 'serviceWorker' in navigator && 'caches' in window,
  onChange(f) { this.listeners.push(f) },
  changed() { K.renderStatus(); this.draw?.(); this.listeners.forEach(f => f()) },
  // an iPhone or iPad (iPadOS says "Macintosh"), and whether the app runs from the Home Screen
  ios: () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1),
  installed: () => navigator.standalone === true || !!window.matchMedia?.('(display-mode: standalone)').matches,
  // one message to the service worker and its answer ({ok: false, …} when it does not answer in time: a worker the
  // phone stopped in the background, or none ready)
  sw(msg, ms = 180000) {
    return new Promise(res => {
      const t = setTimeout(() => res({ok: false, error: 'the app\'s background worker did not answer'}), ms);
      navigator.serviceWorker.ready.then(reg => {
        const ch = new MessageChannel();
        ch.port1.onmessage = e => { clearTimeout(t); res(e.data) };
        reg.active.postMessage(msg, [ch.port2]);
      }).catch(e => { clearTimeout(t); res({ok: false, error: String(e.message || e)}) });
    });
  },
  async load() { try { this.state = (await K.idb.get('offline')) || null } catch (e) { this.state = null } return this.state },
  async save(st) { this.state = st; try { await K.idb.set('offline', st) } catch (e) {} this.changed() },
  // at the start of a page: carry on, or bring the copy up to date
  async auto() { if (!this.can()) return; await this.load(); this.changed(); if (this.state?.on) this.soon(3000, true) },
  // by itself, later: at most one run a minute (every change anyone makes asks for one). A run that is going on
  // is followed by another, so nothing that arrived meanwhile is left out.
  soon(ms = 10000, now = false) {   // now: not held back by the last run (a page start, the server back)
    if (!this.can() || !this.state?.on) return;
    if (this.run) { this.again = true; return }
    clearTimeout(this.timer); this.timer = setTimeout(() => this.download(), now ? ms : Math.max(ms, this.ranAt + 60000 - Date.now()));
  },
  // the button: asks the browser to keep this site's data (it may only say yes after a tap), then downloads
  async start() {
    await this.save({...(this.state || {}), on: true, error: null});
    // (not waited for: Firefox asks the person, and answers only when they do)
    try { navigator.storage?.persist?.().then(async p => { const cur = await this.load(); if (cur?.on) this.save({...cur, persisted: p}) }, () => {}) } catch (e) {}
    return this.download(true);
  },
  async remove() {
    clearTimeout(this.timer); this.again = false;
    await this.save({on: false});
    await this.sw({t: 'prune', keep: []}, 30000);
  },
  // asked: by the button (it then says why it can't); by itself it waits for the server
  async download(asked) {
    if (this.run) { this.again = true; return }
    if (!this.can() || !K.me || !this.state?.on || (!asked && !K.online)) return;
    // one tab downloads (two would fetch everything twice); without Web Locks, each on its own
    if (navigator.locks) return navigator.locks.request('kks-offline', {ifAvailable: true}, l => {
      if (l) return this.fetchAll();
      if (asked) K.toast?.('Another Walkdown tab is saving the offline copy.') });
    return this.fetchAll();
  },
  async fetchAll() {
    const prev = this.state;
    this.run = {n: 0, of: 0, bytes: 0}; this.again = false; this.changed();
    let fail = null, bytes = 0, man = null, list = [], began = false;
    // the files of the server's list fetched anew for this version by an earlier, interrupted run: not again
    const got = new Set(prev.trying === undefined ? [] : prev.got || []);
    try {
      // (right after an update of the app the old worker may still be the active one for a moment: it knows no `keep`)
      let hello = null;
      for (let i = 0; i < 10 && !hello?.ok; i++) { hello = await this.sw({t: 'hello'}, 1500); if (!hello.ok) await new Promise(r => setTimeout(r, 500)) }
      if (!hello?.ok) throw Object.assign(new Error(hello?.error || 'no worker'), {status: 1});
      man = await K.api('/api/offline');
      if (prev.trying !== man.version) got.clear();
      // the state first, and the photos named by that very copy (so the saved state never names a photo not saved)
      const s0 = await this.sw({t: 'keep', url: '/api/state', fresh: true});
      if (!s0.ok) throw Object.assign(new Error(s0.error || 'state'), {status: s0.status, quota: s0.quota, net: !s0.status && !s0.quota});
      began = true;
      const st = await (await caches.match('/api/state')).json();
      const photos = [...(st.photos || []).map(p => p.file), ...(st.mine || []).filter(x => x.kind === 'photo' && x.payload?.file).map(x => x.payload.file)];
      const changed = man.version !== prev.version;
      // [url, bytes if known, fetch even if a copy is here]
      list = [...['/api/courses', '/api/config'].map(u => [u, 0, true]),
              ...man.files.map(([u, n]) => [u, n, changed && !u.includes('?v=') && !got.has(u)]),
              ...[...new Set(photos)].map(f => ['/photos/' + encodeURIComponent(f), 0, false])];
      this.run.of = list.length + 1; this.run.n = 1; this.changed();
      let i = 0, shown = 0, gone = [];
      const one = async () => {
        while (i < list.length && !fail && this.state?.on) {
          const [url, n, fresh] = list[i++];
          const r = await this.sw({t: 'keep', url, fresh});
          // a photo the server no longer has (deleted meanwhile), or does not have yet (its device has not sent it)
          if (!r.ok && r.status === 404 && url.startsWith('/photos/')) { gone.push(url); this.run.n++; continue }
          if (!r.ok) { fail = fail || {...r, net: !r.status && !r.quota}; break }
          if (fresh) got.add(url);
          bytes += r.bytes || n; this.run.n++; this.run.bytes = bytes;
          if (Date.now() - shown > 250) { shown = Date.now(); this.changed() }
        }
      };
      await Promise.all([one(), one(), one(), one()]);
      list = [['/api/state', 0, true], ...list.filter(x => !gone.includes(x[0]))];
      if (!fail && this.state?.on) {
        // "ready" only if the server's list is still the one that was fetched (plant data published meanwhile: again),
        // and the worker that will serve the files finds every one (it may have been replaced by an update meanwhile)
        const now = await K.api('/api/offline');
        const ck = now.version === man.version ? await this.sw({t: 'check', urls: list.map(x => x[0])}, 60000) : null;
        if (!ck) { this.again = true; fail = {again: true} }
        else if (!ck.ok || ck.missing.length) { this.again = true; fail = {again: true, error: ck.error || `${ck.missing.length} files were not kept`} }
        else await this.sw({t: 'prune', keep: list.map(x => x[0])}, 30000);
      }
    } catch (e) { fail = {error: e.message, status: e.status, quota: e.quota, net: e.net ?? K.isNetErr(e)} }
    this.run = null; this.ranAt = Date.now();
    // what is saved now (another tab may have removed the copy, or signed out, while this ran)
    const cur = await this.load();
    if (!cur?.on) { await this.sw({t: 'prune', keep: []}, 30000); return this.changed() }
    // (at once, three times at most in a row; after that at the usual pace)
    const again = () => { if (this.again) { this.again = false; this.soon(1000, ++this.agains <= 3) } };
    if (!fail) {
      const {trying, got: _g, ...rest} = cur;
      if (!this.again) this.agains = 0;
      await this.save({...rest, done: true, version: man.version, plant_data: man.plant_data, files: list.length, bytes, at: Date.now(), error: null, quota: false});
      return again();
    }
    if (fail.status === 401) { this.changed(); return location.reload() }
    // for now only (no connection, the server or its proxy busy, the worker asleep or being replaced, the list changed
    // under the run): it is tried again by itself
    const passing = fail.again || fail.net || fail.status === 1 || fail.status >= 500 || fail.status === 408 || fail.status === 429;
    const progress = man ? {trying: man.version, got: [...got]} : {};
    // nothing was touched yet: what is saved is as it was (a copy that was ready still is)
    if (passing && !began && cur.done) { this.changed(); again(); return this.soon(60000) }
    let error = fail.again ? (fail.error ? `Not everything was kept (${fail.error}). It is fetched again.` : 'The plant data changed while it was being saved. It is fetched again now.')
      : fail.status === 1 ? 'The app is updating itself. It carries on in a moment; if not, close Walkdown and open it again.'
      : fail.status > 1 && !passing ? `The server refused a file (${fail.error}).`
      : 'The connection was lost before everything was saved. It continues by itself when the server can be reached.';
    if (fail.quota) {
      let room = '';
      try { const q = await navigator.storage.estimate(); room = ` (${Math.round(q.usage / 1048576)} MB used of ${Math.round(q.quota / 1048576)} MB this browser allows)` } catch (e) {}
      error = `This device has no room left for the offline copy${room}. Free some storage, then try again.`;
    }
    await this.save({...cur, ...progress, done: false, error, quota: !!fail.quota});
    if (this.again) return again();
    if (passing) this.soon(60000);
  },
  // The card for Manage → Account: the button, the progress, "Ready for offline: N MB, updated <when>".
  card() {
    const h = K.h, box = h('div', {class: 'card server-only', id: 'offlineCard'}), mb = n => (n / 1048576).toFixed(n < 10485760 ? 1 : 0) + ' MB';
    const btn = (label, cls, fn) => h('button', {type: 'button', class: cls, onclick: async e => { e.currentTarget.disabled = true; try { await fn() } finally { draw() } }}, label);
    const draw = () => {
      const st = this.state, R = this.run, out = [h('h3', null, 'Offline copy')];
      if (!this.can()) out.push(h('div', {class: 'sub'}, 'serviceWorker' in navigator ? 'Not available right now.' : 'Not available here: it needs HTTPS (or localhost).'));
      else if (R) out.push(h('div', {id: 'offlineState', role: 'status'}, `Saving for offline: ${R.n} of ${R.of || '…'} files · ${mb(R.bytes)}`), h('div', {class: 'sub'}, 'Keep Walkdown open until it says ready. If it is interrupted, it carries on where it stopped.'),
        h('div', {style: 'height:6px;border-radius:3px;background:var(--line);margin:8px 0;overflow:hidden'}, h('i', {style: `display:block;height:100%;background:var(--accent);width:${R.of ? 100 * R.n / R.of : 0}%`})));
      else if (st?.on && st.done) out.push(h('div', {id: 'offlineState'}, h('b', null, 'Ready for offline'), `: ${mb(st.bytes)} in ${st.files} files, updated ${new Date(st.at).toLocaleString()}.`),
        h('div', {class: 'sub'}, `Every drawing, tag, description, procedure, course and photo is on this device. It is brought up to date by itself whenever this app is open and connected. Without the server it works for ${K.me?.offline_days ?? '?'} days after the last connection`
          + (K.lease ? ` (now: until ${new Date(K.lease).toLocaleString()})` : '') + '; what you change or photograph meanwhile is kept here and sent when you are connected again.'),
        h('div', {class: 'row', style: 'margin-top:8px'}, K.online ? btn('Update now', 'ghost', () => this.download(true)) : null, btn('Remove the offline copy', 'ghost', () => this.remove())));
      else if (st?.on) out.push(h('div', {id: 'offlineState', class: 'warn bad'}, h('b', null, 'Not ready for offline yet. '), st.error || 'The download has not finished.'),
        h('div', {class: 'row', style: 'margin-top:8px'}, K.online ? btn('Try again', 'primary', () => this.start()) : null, btn('Remove the offline copy', 'ghost', () => this.remove())));
      else out.push(h('div', {id: 'offlineState', class: 'sub'}, 'To work where there is no connection: save every drawing, tag, description, procedure, course and photo on this device. Until then only what you have opened works offline.'),
        h('div', {class: 'row', style: 'margin-top:8px'}, btn('Download for offline', 'primary', () => this.start())));
      if (this.can() && st?.on && st.persisted === false && !(this.ios() && !this.installed()))
        out.push(h('div', {class: 'sub', id: 'offlineEvict'}, 'This browser did not promise to keep the copy: it may delete it when the device runs short of storage.'));
      // Safari on an iPhone deletes a site's data after seven days without a visit; an app on the Home Screen is exempt
      if (this.can() && this.ios() && !this.installed())
        out.push(h('div', {class: 'warn', id: 'offlineIos'}, h('b', null, 'On an iPhone or iPad, add Walkdown to the Home Screen first. '),
          'In a Safari tab, iOS deletes a site\'s saved data after 7 days without a visit. Tap Share, then “Add to Home Screen”, open Walkdown from its icon, sign in there and download there: the Home Screen app keeps its own copy, and keeps it.'));
      box.replaceChildren(...out.flat(Infinity).filter(Boolean));
    };
    this.draw = () => { if (box.isConnected) draw() };
    draw();
    return box;
  },
};

// iPhone only: Safari zooms the page into a field whose text is smaller than 16 px, and does not zoom back
if (K.offline.ios()) { const s = document.createElement('style'); s.textContent = 'input,select,textarea{font-size:16px!important}'; document.head.appendChild(s) }

if ('serviceWorker' in navigator && !K.native) {
  navigator.serviceWorker.register('/sw.js').catch(e => console.warn('service worker not registered', e));
  // Before 2026-10-06 a stored photo could be served as a script (finding #25), and so registered as a service worker
  // under /photos/ (a script there can only take a scope under /photos/). Only /sw.js, for the whole site, belongs
  // here: any other registration goes. (Right after register() ours can have no worker yet: Firefox.)
  navigator.serviceWorker.getRegistrations().then(rs => rs.forEach(r => {
    const w = r.active || r.waiting || r.installing;
    if (new URL(r.scope).pathname !== '/' || (w && new URL(w.scriptURL).pathname !== '/sw.js')) r.unregister();
  })).catch(() => {});
}

// ---------- JPEG XL photos ----------
// Photos are stored as JXL. A browser that shows JXL itself gets the file as it is; any other decodes it here with
// our own libjxl build in WebAssembly (kks-wasm.js, decision 0037, loaded only then) into a BMP: plain pixels, no lossy
// re-encoding. (The Android app answers /photos/*.jxl with a BMP from its own libjxl instead.)
K.jxl = {
  probe: null, dec: null, done: new Map(),   // photo URL -> Promise of a blob: URL
  native() {
    return this.probe ??= new Promise(res => {
      const i = new Image(); i.onload = () => res(i.width === 1); i.onerror = () => res(false);
      i.src = 'data:image/jxl;base64,/woAEBAJCAABACgASxiLFcJJQU5/AA==';   // 1×1 px
    });
  },
  bmp(d) {   // ImageData -> 24-bit BMP blob (rows bottom-up, BGR, padded to 4 bytes)
    const w = d.width, h = d.height, row = (w * 3 + 3) & ~3, size = 54 + row * h;
    const buf = new Uint8Array(size), v = new DataView(buf.buffer);
    buf[0] = 66; buf[1] = 77; v.setUint32(2, size, true); v.setUint32(10, 54, true); v.setUint32(14, 40, true);
    v.setInt32(18, w, true); v.setInt32(22, h, true); v.setUint16(26, 1, true); v.setUint16(28, 24, true);
    v.setUint32(34, row * h, true);
    const px = d.data;
    for (let y = 0; y < h; y++) {
      let o = 54 + (h - 1 - y) * row, s = y * w * 4;
      for (let x = 0; x < w; x++, s += 4) { buf[o++] = px[s + 2]; buf[o++] = px[s + 1]; buf[o++] = px[s] }
    }
    return new Blob([buf], {type: 'image/bmp'});
  },
  url(src) {
    if (!this.done.has(src)) this.done.set(src, (async () => {
      this.dec ??= import('/kks-wasm.js');
      const [{jxlDecode}, r] = await Promise.all([this.dec, fetch(src, {credentials: 'same-origin'})]);
      if (!r.ok) throw new Error('photo ' + r.status);
      const d = await jxlDecode(new Uint8Array(await r.arrayBuffer()));
      return URL.createObjectURL(this.bmp({width: d.width, height: d.height, data: d.rgba}));
    })());
    return this.done.get(src);
  },
  async fix(img) {
    const src = img.getAttribute('src') || '';
    if (!/\.jxl(\?|$)/.test(src) || img.dataset.jxl === src) return;
    img.dataset.jxl = src;
    if (await this.native()) { img.style.visibility = 'visible'; return }
    // nosemgrep: web-10-dynamic-url-sink -- an <img> source (a blob: URL of the decoded photo) can't run script
    try { const u = await this.url(src); if (img.dataset.jxl === src) { img.src = u; img.dataset.jxl = u; img.style.visibility = 'visible' } }
    catch (e) { console.warn('JXL photo not shown', src, e); img.style.visibility = 'visible'; img.alt = 'photo could not be shown' }
  },
  watch() {
    if (K.native) return;
    const s = document.createElement('style');   // no broken-image flash while a JXL photo is decoded
    s.textContent = 'img[src$=".jxl"]{visibility:hidden}'; document.head.appendChild(s);
    const scan = n => { if (n.tagName === 'IMG') this.fix(n); else n.querySelectorAll?.('img[src$=".jxl"]').forEach(i => this.fix(i)) };
    new MutationObserver(ms => ms.forEach(m => m.type === 'attributes' ? scan(m.target) : m.addedNodes.forEach(scan)))
      .observe(document.documentElement, {subtree: true, childList: true, attributes: true, attributeFilter: ['src']});
    scan(document.documentElement);
  },
};
K.jxl.watch();

// A photo from this browser becomes JPEG XL here, before it is sent (decision 0018: no JPEG anywhere): our libjxl
// build in a worker, so the page stays responsive. canvas → a data: URL of the JXL codestream.
K.PHOTO_SIDE = 2560;   // the longest side a stored photo may have, on every client (decision 0074)
// a picture (Blob or image) decoded and scaled to w × h off the main thread (createImageBitmap's resize); null where the
// browser can't (no createImageBitmap or no resize: the caller scales on a canvas instead)
K.scaledBitmap = async (src, w, h) => {
  if (typeof createImageBitmap !== 'function') return null;
  try {
    const b = await createImageBitmap(src, {resizeWidth: w, resizeHeight: h, resizeQuality: 'high', imageOrientation: 'from-image'});
    if (b.width === w && b.height === h) return b;
    b.close(); return null;
  } catch (e) { return null }
};
// (an ImageBitmap goes to the worker as it is, which reads its pixels there: getImageData of a 2560 px canvas held the
// main thread for over a second on a slow phone; a canvas is read here)
K.jxlEncode = (canvas, distance = 1.9, effort = 7) => new Promise((res, rej) => {
  const bitmap = typeof ImageBitmap !== 'undefined' && canvas instanceof ImageBitmap;
  const d = bitmap ? null : canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height);
  if (!K.jxlWorker) {   // a worker whose module could not load (offline, before it was ever fetched) answers nothing: drop it
    const w = K.jxlWorker = new Worker('/kks-wasm-worker.js', {type: 'module'}); w.wait = new Map();
    w.addEventListener('error', e => { e.preventDefault?.(); if (K.jxlWorker === w) K.jxlWorker = null; w.terminate();
      for (const f of w.wait.values()) f(new Error('the photo converter could not be loaded')); w.wait.clear() });
  }
  const w = K.jxlWorker, id = (K.jxlSeq = (K.jxlSeq || 0) + 1);
  const on = e => {
    if (e.data.id !== id) return;
    w.removeEventListener('message', on); w.wait.delete(id);
    if (e.data.error) return rej(new Error(e.data.error));
    const b = e.data.jxl; let s = '';
    for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
    res('data:image/jxl;base64,' + btoa(s));
  };
  w.addEventListener('message', on); w.wait.set(id, e => { w.removeEventListener('message', on); rej(e) });
  if (bitmap) w.postMessage({id, bitmap: canvas, distance, effort}, [canvas]);
  else w.postMessage({id, rgba: d.data.buffer, width: d.width, height: d.height, distance, effort}, [d.data.buffer]);
});


// ---------- photo viewer: pinch / wheel to zoom, drag to pan, double tap to zoom in or back ----------
K.lightbox = src => {
  let box = document.getElementById('kzoom');
  if (!box) {
    box = document.createElement('div'); box.id = 'kzoom';
    box.style.cssText = 'position:fixed;inset:0;z-index:150;background:rgba(0,0,0,.92);display:none;overflow:hidden;touch-action:none';
    box.innerHTML = '<img alt="" draggable="false" style="position:absolute;left:0;top:0;transform-origin:0 0;user-select:none;max-width:none">'
      + '<button type="button" aria-label="Close" style="position:absolute;top:calc(10px + env(safe-area-inset-top,0px));right:12px;width:40px;height:40px;border-radius:20px;border:0;background:#000a;color:#fff;font-size:22px;cursor:pointer">×</button>';
    document.body.appendChild(box);
    const img = box.querySelector('img'), z = K.lightbox.z = {s: 1, x: 0, y: 0, min: 1};
    const apply = () => { img.style.transform = `translate(${z.x}px,${z.y}px) scale(${z.s})` };
    const clamp = () => {   // keep the photo on screen; centred while it is smaller than the screen
      const W = box.clientWidth, H = box.clientHeight, w = img.naturalWidth * z.s, h = img.naturalHeight * z.s;
      z.x = w <= W ? (W - w) / 2 : Math.min(0, Math.max(W - w, z.x));
      z.y = h <= H ? (H - h) / 2 : Math.min(0, Math.max(H - h, z.y));
    };
    const zoomAt = (f, cx, cy) => { const s2 = Math.min(Math.max(z.s * f, z.min), z.min * 8); z.x = cx - (cx - z.x) * s2 / z.s; z.y = cy - (cy - z.y) * s2 / z.s; z.s = s2; clamp(); apply() };
    K.lightbox.fit = () => { const W = box.clientWidth, H = box.clientHeight; z.min = z.s = Math.min(W / img.naturalWidth, H / img.naturalHeight, 1) * 0.96; z.x = z.y = 0; clamp(); apply() };
    img.onload = () => K.lightbox.fit();
    const close = () => { box.style.display = 'none'; img.removeAttribute('src') };
    K.lightbox.close = close;
    box.querySelector('button').onclick = close;
    box.addEventListener('wheel', e => { e.preventDefault(); zoomAt(Math.exp(-e.deltaY * 0.0015), e.clientX, e.clientY) }, {passive: false});
    const pts = new Map(); let moved = false, last = null, lastTap = 0;
    box.addEventListener('pointerdown', e => { if (e.target.tagName === 'BUTTON') return; box.setPointerCapture(e.pointerId); pts.set(e.pointerId, {x: e.clientX, y: e.clientY}); moved = false; last = null });
    box.addEventListener('pointermove', e => {
      if (!pts.has(e.pointerId)) return;
      const p = pts.get(e.pointerId), dx = e.clientX - p.x, dy = e.clientY - p.y;
      if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
      if (pts.size === 2) {   // pinch: scale by the change of distance, around the midpoint
        const [a, b] = [...pts.values()], d0 = Math.hypot(a.x - b.x, a.y - b.y);
        pts.set(e.pointerId, {x: e.clientX, y: e.clientY});
        const [c, d] = [...pts.values()], d1 = Math.hypot(c.x - d.x, c.y - d.y);
        if (d0 > 0) zoomAt(d1 / d0, (c.x + d.x) / 2, (c.y + d.y) / 2);
        return;
      }
      pts.set(e.pointerId, {x: e.clientX, y: e.clientY}); z.x += dx; z.y += dy; clamp(); apply();
    });
    const up = e => {
      if (!pts.delete(e.pointerId) || pts.size || moved) return;
      const now = Date.now();
      if (now - lastTap < 300) { lastTap = 0; if (z.s > z.min * 1.1) K.lightbox.fit(); else zoomAt(2.5, e.clientX, e.clientY); return }
      lastTap = now;
      if (e.target === box) setTimeout(() => { if (lastTap === now) close() }, 300);   // a single tap beside the photo closes
    };
    box.addEventListener('pointerup', up); box.addEventListener('pointercancel', e => pts.delete(e.pointerId));
    addEventListener('keydown', e => { if (e.key === 'Escape' && box.style.display !== 'none') close() });
    addEventListener('resize', () => { if (box.style.display !== 'none') K.lightbox.fit() });
  }
  box.style.display = 'block';
  // nosemgrep: web-10-dynamic-url-sink -- an <img> source can't run script
  const img = box.querySelector('img'); img.src = src;
  if (img.complete && img.naturalWidth) K.lightbox.fit();
};
K.lightbox.isOpen = () => document.getElementById('kzoom')?.style.display === 'block';

// ---------- marking a photo before it is sent: arrow, rectangle, circle ----------
// -> Promise of {canvas, note} with the marks drawn in, or null if cancelled. askNote: offer "note for the approver".
// The photo editor (R6): arrow, box or circle, four colours, three line sizes, undo; zoom (buttons, wheel, two-finger
// pinch and pan) and, while a finger draws, a loupe: the area under the finger magnified, above it (touch only).
K.annotate = (src, askNote, title = '') => new Promise(done => {
  const box = document.createElement('div');
  box.style.cssText = 'position:fixed;inset:0;z-index:160;background:#0b1116;display:flex;flex-direction:column;color:#e9eef2;font:14px system-ui,sans-serif;padding-top:env(safe-area-inset-top,0px)';
  const h = K.h, b = (t, a, extra = '', label = '') => h('button', {type: 'button', 'data-a': a, 'aria-label': label || null,
    style: 'padding:8px 12px;border-radius:6px;border:1px solid #3a5061;background:#1c2730;color:inherit;cursor:pointer;' + extra}, t);
  // what the photo is of, when the caller says ("Add a tag plate photo"): the same words as the apps' editors
  if (title) box.append(h('div', {class: 'atitle', role: 'heading', 'aria-level': '2', style: 'padding:8px 8px 0;font-weight:600;font-size:15px'}, title));
  box.append(h('div', {style: 'display:flex;gap:6px;flex-wrap:wrap;padding:8px;align-items:center'}, b('↗ Arrow', 'arrow'), b('▭ Box', 'rect'), b('◯ Circle', 'circle'),
      h('span', {style: 'display:inline-flex;gap:4px'}, ['#ff3b30', '#ffcc00', '#34c759', '#ffffff'].map(c => h('button', {type: 'button', 'data-c': c, 'aria-label': 'Colour',
        style: `width:30px;height:30px;border-radius:15px;border:2px solid #3a5061;background:${c};cursor:pointer`}))),
      h('span', {style: 'display:inline-flex;gap:4px', role: 'group', 'aria-label': 'Line size'}, [['S', 0.6, 'Thin lines'], ['M', 1, 'Medium lines'], ['L', 1.8, 'Thick lines']].map(([t, f, l]) =>
        h('button', {type: 'button', 'data-s': f, 'aria-label': l, style: 'width:34px;padding:6px 0;border-radius:6px;border:1px solid #3a5061;background:#1c2730;color:inherit;cursor:pointer'}, t))),
      h('span', {style: 'display:inline-flex;gap:4px'}, b('−', 'zout', '', 'Zoom out'), b('+', 'zin', '', 'Zoom in'), b('Fit', 'zfit', '', 'Fit the photo')),
      h('span', {style: 'opacity:.7;font-size:12.5px'}, 'Drag on the photo to point at what matters (optional) · two fingers zoom and move')),
    h('div', {class: 'vp', style: 'flex:1;min-height:0;position:relative;overflow:hidden;touch-action:none'},
      h('canvas', {class: 'view', style: 'position:absolute;inset:0;width:100%;height:100%;touch-action:none'}),
      h('canvas', {class: 'loupe', width: 180, height: 180, style: 'position:absolute;display:none;width:180px;height:180px;border-radius:90px;border:3px solid #ff7a1a;box-shadow:0 4px 16px #000a;pointer-events:none'})),
    h('div', {style: 'display:flex;gap:8px;padding:8px;padding-bottom:calc(8px + env(safe-area-inset-bottom,0px));align-items:center;flex-wrap:wrap'},
      askNote ? h('input', {class: 'note', maxlength: 500, placeholder: 'Note for the approver (optional)', style: 'flex:1;min-width:180px;padding:8px;border-radius:6px;border:1px solid #3a5061;background:#1c2730;color:inherit'})
              : h('span', {style: 'flex:1'}),
      b('Undo', 'undo'), b('Cancel', 'cancel'), b('Use photo', 'ok', 'background:#ff7a1a;color:#1c2730;border:0;font-weight:650')));
  document.body.appendChild(box);
  const vp = box.querySelector('.vp'), cv = box.querySelector('canvas.view'), g = cv.getContext('2d'), base = new Image();
  const lp = box.querySelector('canvas.loupe'), lg = lp.getContext('2d');
  let tool = 'arrow', color = '#ff3b30', size = 1, shapes = [], draft = null;
  let zoom = 1, cx = 0, cy = 0, fit = 1;           // the image point at the view's centre; view px per image px = fit · zoom
  const W0 = () => Math.max(3, Math.round(Math.max(base.naturalWidth, base.naturalHeight) * 0.006));
  const draw = (ctx, sh) => {
    const w = W0() * (sh.s || 1);
    ctx.lineWidth = w; ctx.strokeStyle = ctx.fillStyle = sh.c; ctx.lineCap = ctx.lineJoin = 'round';
    ctx.shadowColor = 'rgba(0,0,0,.6)'; ctx.shadowBlur = w;
    const [x0, y0, x1, y1] = sh.p;
    ctx.beginPath();
    if (sh.t === 'rect') ctx.strokeRect(Math.min(x0, x1), Math.min(y0, y1), Math.abs(x1 - x0), Math.abs(y1 - y0));
    else if (sh.t === 'circle') { ctx.ellipse((x0 + x1) / 2, (y0 + y1) / 2, Math.abs(x1 - x0) / 2, Math.abs(y1 - y0) / 2, 0, 0, 2 * Math.PI); ctx.stroke() }
    else {
      const a = Math.atan2(y1 - y0, x1 - x0), h = w * 4.5;
      ctx.moveTo(x0, y0); ctx.lineTo(x1 - Math.cos(a) * h * 0.6, y1 - Math.sin(a) * h * 0.6); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x1 - h * Math.cos(a - 0.45), y1 - h * Math.sin(a - 0.45));
      ctx.lineTo(x1 - h * Math.cos(a + 0.45), y1 - h * Math.sin(a + 0.45)); ctx.closePath(); ctx.fill();
    }
    ctx.shadowBlur = 0;
  };
  const scene = ctx => { ctx.drawImage(base, 0, 0); shapes.concat(draft ? [draft] : []).forEach(sh => draw(ctx, sh)) };
  const clampView = () => {
    const s = fit * zoom, hw = cv.width / 2 / s, hh = cv.height / 2 / s, iw = base.naturalWidth, ih = base.naturalHeight;
    cx = hw * 2 >= iw ? iw / 2 : Math.min(Math.max(cx, hw), iw - hw);
    cy = hh * 2 >= ih ? ih / 2 : Math.min(Math.max(cy, hh), ih - hh);
  };
  const paint = () => {
    const r = vp.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    if (cv.width !== Math.round(r.width * dpr) || cv.height !== Math.round(r.height * dpr)) { cv.width = Math.round(r.width * dpr); cv.height = Math.round(r.height * dpr) }
    fit = Math.min(cv.width / base.naturalWidth, cv.height / base.naturalHeight); clampView();
    const s = fit * zoom;
    g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = '#000'; g.fillRect(0, 0, cv.width, cv.height);
    g.setTransform(s, 0, 0, s, cv.width / 2 - cx * s, cv.height / 2 - cy * s); scene(g);
  };
  // view px (CSS) → image px
  const toImg = (px, py) => { const dpr = window.devicePixelRatio || 1, s = fit * zoom; return [cx + (px * dpr - cv.width / 2) / s, cy + (py * dpr - cv.height / 2) / s] };
  const zoomAt = (px, py, z) => { const [ix, iy] = toImg(px, py), dpr = window.devicePixelRatio || 1; zoom = Math.min(8, Math.max(1, z));
    const s = fit * zoom; cx = ix - (px * dpr - cv.width / 2) / s; cy = iy - (py * dpr - cv.height / 2) / s; paint() };
  const loupe = (px, py) => {                     // the area under the finger, 2.5× the view, above the finger
    const L = 180, k = 2.5, dpr = window.devicePixelRatio || 1, s = fit * zoom * k / dpr, [ix, iy] = toImg(px, py);
    lg.setTransform(1, 0, 0, 1, 0, 0); lg.fillStyle = '#000'; lg.fillRect(0, 0, L, L);
    lg.setTransform(s, 0, 0, s, L / 2 - ix * s, L / 2 - iy * s); scene(lg);
    lg.setTransform(1, 0, 0, 1, 0, 0); lg.strokeStyle = '#ff7a1a'; lg.lineWidth = 1.5;
    lg.beginPath(); lg.moveTo(L / 2 - 10, L / 2); lg.lineTo(L / 2 + 10, L / 2); lg.moveTo(L / 2, L / 2 - 10); lg.lineTo(L / 2, L / 2 + 10); lg.stroke();
    const r = vp.getBoundingClientRect(), above = py - 40 - L >= 0;
    lp.style.left = Math.min(Math.max(px - L / 2, 0), r.width - L) + 'px'; lp.style.top = (above ? py - 40 - L : py + 40) + 'px'; lp.style.display = 'block';
  };
  const pick = () => box.querySelectorAll('[data-a]').forEach(x => x.style.borderColor = x.dataset.a === tool ? '#ff7a1a' : '#3a5061');
  const pickC = () => box.querySelectorAll('[data-c]').forEach(x => x.style.borderColor = x.dataset.c === color ? '#ff7a1a' : '#3a5061');
  const pickS = () => box.querySelectorAll('[data-s]').forEach(x => { x.style.borderColor = +x.dataset.s === size ? '#ff7a1a' : '#3a5061'; x.setAttribute('aria-pressed', String(+x.dataset.s === size)) });
  base.onload = () => { cx = base.naturalWidth / 2; cy = base.naturalHeight / 2; paint(); pick(); pickC(); pickS() };
  base.src = src;
  const ro = new ResizeObserver(() => { if (base.naturalWidth) paint() }); ro.observe(vp);
  const at = e => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] };
  // repaint at most once a frame: redrawing the whole photo on every move is slow on phones, and then moves pile up
  let queued = false;
  const later = f => { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; paint(); f && f() }) } };
  const pts = new Map();     // touch points down: one draws, two zoom and pan
  let pinch = null;
  cv.addEventListener('pointerdown', e => {
    try { cv.setPointerCapture(e.pointerId) } catch (_) {}   // (a pointer the browser no longer knows: draw anyway)
    pts.set(e.pointerId, at(e));
    if (pts.size === 2) {   // a second finger: no drawing, zoom and pan instead
      draft = null; lp.style.display = 'none';
      const [a, c] = [...pts.values()]; pinch = {d: Math.hypot(a[0] - c[0], a[1] - c[1]), z: zoom, m: [(a[0] + c[0]) / 2, (a[1] + c[1]) / 2]}; paint(); return;
    }
    if (pts.size > 2 || e.button === 2 || e.button === 1) return;
    const [x, y] = toImg(...at(e)); draft = {t: tool, c: color, s: size, p: [x, y, x, y], touch: e.pointerType === 'touch'};
    if (draft.touch) loupe(...at(e));
  });
  cv.addEventListener('pointermove', e => {
    if (!pts.has(e.pointerId)) return;
    const q = at(e), prev = pts.get(e.pointerId); pts.set(e.pointerId, q);
    if (pinch && pts.size === 2) {
      const [a, c] = [...pts.values()], m = [(a[0] + c[0]) / 2, (a[1] + c[1]) / 2], dpr = window.devicePixelRatio || 1;
      zoom = Math.min(8, Math.max(1, pinch.z * Math.hypot(a[0] - c[0], a[1] - c[1]) / pinch.d));
      const s = fit * zoom; cx -= (m[0] - pinch.m[0]) * dpr / s; cy -= (m[1] - pinch.m[1]) * dpr / s; pinch.m = m; later(); return;
    }
    if ((e.buttons & 6) && !draft) { const dpr = window.devicePixelRatio || 1, s = fit * zoom; cx -= (q[0] - prev[0]) * dpr / s; cy -= (q[1] - prev[1]) * dpr / s; later(); return }   // right or middle button: pan
    if (!draft) return;
    // the loupe is drawn in the next frame: only if this finger still draws then, and where it is then (drawn after
    // the finger had lifted, it stayed up over the next mouse draw)
    const id = e.pointerId, [x, y] = toImg(...q); draft.p[2] = x; draft.p[3] = y;
    later(draft.touch ? () => { const p = draft && draft.touch && pts.get(id); if (p) loupe(...p) } : null);
  });
  const up = e => {          // (the end is where the finger left, even if moves were skipped)
    pts.delete(e.pointerId);
    if (pts.size < 2) pinch = null;
    lp.style.display = 'none';
    if (!draft) return;
    const [x, y] = toImg(...at(e)); draft.p[2] = x; draft.p[3] = y;
    if (Math.hypot(draft.p[2] - draft.p[0], draft.p[3] - draft.p[1]) > W0() * 2) shapes.push(draft);
    draft = null; paint();
  };
  cv.addEventListener('pointerup', up);
  cv.addEventListener('pointercancel', e => { pts.delete(e.pointerId); if (pts.size < 2) pinch = null; draft = null; lp.style.display = 'none'; paint() });
  cv.addEventListener('contextmenu', e => e.preventDefault());
  cv.addEventListener('wheel', e => { e.preventDefault(); zoomAt(...at(e), zoom * Math.exp(-e.deltaY / 400)) }, {passive: false});
  const finish = v => { ro.disconnect(); box.remove(); done(v) };
  box.querySelectorAll('[data-c]').forEach(x => x.onclick = () => { color = x.dataset.c; pickC() });
  box.querySelectorAll('[data-s]').forEach(x => x.onclick = () => { size = +x.dataset.s; pickS() });
  box.querySelectorAll('[data-a]').forEach(x => x.onclick = () => {
    const a = x.dataset.a, r = vp.getBoundingClientRect();
    if (a === 'undo') { shapes.pop(); paint() }
    else if (a === 'zin') zoomAt(r.width / 2, r.height / 2, zoom * 1.5);
    else if (a === 'zout') zoomAt(r.width / 2, r.height / 2, zoom / 1.5);
    else if (a === 'zfit') { zoom = 1; paint() }
    else if (a === 'cancel') finish(null);
    else if (a === 'ok') {   // the photo at its own size with the marks burned in
      const out = document.createElement('canvas'); out.width = base.naturalWidth; out.height = base.naturalHeight;
      scene(out.getContext('2d')); finish({canvas: out, note: box.querySelector('.note')?.value.trim() || ''});
    }
    else { tool = a; pick() }
  });
});

// ---------- a progress bar for work the device does without reporting progress (JPEG XL encoding) ----------
// The encoder gives no progress callback: the bar follows the time the last photos took per megapixel on this
// device (estimate), stops at 95 % until the work is done, then fills.
K.progress = (title, estimateMs, id) => {
  const box = document.createElement('div'); if (id) box.id = id; box.setAttribute('role', 'status');
  // (pointer-events none: it only tells; while it fades it must not take a tap meant for what is under it)
  box.style.cssText = 'pointer-events:none;position:fixed;left:50%;bottom:calc(24px + env(safe-area-inset-bottom,0px));transform:translateX(-50%);z-index:170;background:#243440;color:#e9eef2;border:1px solid #3a5061;border-radius:10px;padding:12px 14px;min-width:260px;max-width:90vw;font:14px system-ui,sans-serif;box-shadow:0 6px 24px #0008';
  const h = K.h, bar = h('i', {style: 'display:block;height:100%;width:0;background:#ff7a1a;transition:width .3s'}), t = h('div', {class: 't', style: 'font-size:12.5px;opacity:.75'});
  box.append(h('div', null, title), h('div', {style: 'height:6px;border-radius:3px;background:#3a5061;margin:8px 0 4px;overflow:hidden'}, bar), t);
  document.body.appendChild(box);
  const t0 = Date.now();
  const tick = () => {
    const el = Date.now() - t0, f = Math.min(0.95, el / Math.max(estimateMs, 500));
    bar.style.width = (f * 100).toFixed(0) + '%';
    const left = Math.max(0, (estimateMs - el) / 1000);
    t.textContent = `${Math.round(f * 100)} %` + (left > 1 ? ` · about ${Math.ceil(left)} s left` : el > estimateMs ? ' · almost done' : '');
  };
  tick(); const iv = setInterval(tick, 250);
  return {done() { clearInterval(iv); bar.style.width = '100%'; t.textContent = '100 %'; setTimeout(() => box.remove(), 500) }};
};

// ---------- a question before an action: the page's own dialog (never the browser's confirm()) ----------
// The browser's confirm() can't name its buttons ("OK") and confirms on Enter. Here the confirming button names the
// action ("Delete photo"); with `danger` (the default: it deletes, discards or can't be taken back) it is styled as
// destructive. The focus starts on the safe button (`keep`, "Cancel" unless named), which is what Enter presses;
// Escape keeps too. A modal <dialog>: the page under it takes no clicks or focus, and the focus goes back where it
// was when the dialog closes. With `note` (a placeholder): an optional text field, typed text offered again after a
// cancel (`draft`, a key). -> Promise of {note} (confirmed) or null (kept).
const confirmDrafts = {};
K.confirm = (title, text, action, {danger = true, keep = 'Cancel', note = '', draft = ''} = {}) => new Promise(done => {
  const h = K.h, was = document.activeElement, id = 'kq' + Math.random().toString(36).slice(2, 8);
  const btn = 'min-height:48px;min-width:88px;padding:8px 14px;border-radius:6px;cursor:pointer;font:inherit;font-weight:600;';
  const label = note ? h('label', {for: id + 'n', style: 'display:block;margin:0 0 4px;color:var(--muted,#94a6b4)'}, note) : null;
  const field = note ? h('input', {id: id + 'n', class: 'note', maxlength: 500,
    style: 'width:100%;min-height:48px;padding:8px;border-radius:6px;border:1px solid var(--muted,#94a6b4);background:var(--chrome,#1c2730);color:inherit;font-size:16px;margin:0 0 12px'}) : null;
  if (field && draft && confirmDrafts[draft]) field.value = confirmDrafts[draft];
  const no = h('button', {type: 'button', class: 'kq-keep', style: btn + 'background:none;border:1px solid var(--muted,#94a6b4);color:inherit', onclick: () => d.close('no')}, keep);
  const yes = h('button', {type: 'button', class: 'kq-yes' + (danger ? ' kq-danger' : ''), onclick: () => d.close('yes'),
    // (#ff8a80, not the pages' --bad: 5.6:1 on the dialog, where #ff5a5a gave 4.2)
    style: btn + (danger ? 'background:none;border:2px solid #ff8a80;color:#ff8a80'
                         : 'border:0;background:var(--accent,#ff7a1a);color:#1c2730')}, action);
  const d = h('dialog', {class: 'kconfirm', role: 'alertdialog', 'aria-modal': 'true', 'aria-labelledby': id + 't', 'aria-describedby': text ? id + 'x' : null,
    style: 'background:var(--chrome2,#243440);color:var(--ink,#e9eef2);border:1px solid var(--line,#3a5061);border-radius:10px;padding:16px;width:min(440px,94vw);max-height:90vh;flex-direction:column;overflow:hidden;font:14px/1.45 var(--sans,system-ui,sans-serif)'},
    h('h2', {id: id + 't', style: 'font-size:16px;margin:0 0 6px;overflow-wrap:anywhere'}, title),
    // (the question and its text scroll if they must; the buttons stay in view under them, R1)
    h('div', {style: 'overflow:auto;min-height:0;flex:1 1 auto'},
      text ? h('p', {id: id + 'x', style: 'margin:0 0 12px;opacity:.9;white-space:pre-line;overflow-wrap:anywhere'}, text) : null, label, field),
    h('div', {style: 'display:flex;gap:12px;justify-content:flex-end;flex-wrap:wrap;flex:none;padding-top:4px'}, no, yes));
  // Tab and Shift+Tab go round the dialog's own controls (a modal dialog alone lets them leave for the browser's)
  d.addEventListener('keydown', e => {
    if (e.key !== 'Tab') return;
    const f = [field, no, yes].filter(Boolean), i = f.indexOf(document.activeElement);
    e.preventDefault();
    f[(i < 0 ? 0 : i + (e.shiftKey ? f.length - 1 : 1)) % f.length].focus();
  });
  d.addEventListener('close', () => {
    const ok = d.returnValue === 'yes', v = field?.value.trim() || '';
    if (draft) confirmDrafts[draft] = ok ? '' : v;
    d.remove(); if (was?.isConnected) was.focus?.({preventScroll: true});
    done(ok ? {note: v} : null);
  });
  document.body.appendChild(d);
  try { d.showModal() } catch (e) { d.setAttribute('open', '') }
  d.style.display = 'flex';       // (set once open: a closed <dialog> must stay display:none)
  no.focus();
});

// ---------- Undo after something the server can take back (unlinking a step's code) ----------
// A bar at the bottom for `ms` (at least 4 s: D1 in docs/UI-UX-POLICY.md), its text read out by screen readers
// without moving the focus; Undo runs `undo` once. A new one replaces the last (whose undo is then gone).
K.undo = (text, undo, ms = 8000) => {
  document.getElementById('kundo')?.remove();
  const h = K.h, box = h('div', {id: 'kundo', role: 'status', 'aria-live': 'polite',
    // (above the pages' toasts, which sit 24 px from the bottom: a message said meanwhile stays in view)
    style: 'position:fixed;left:50%;bottom:calc(76px + env(safe-area-inset-bottom,0px));transform:translateX(-50%);z-index:45;display:flex;gap:12px;align-items:center;' +
           'background:var(--chrome3,#2f4352);color:var(--ink,#e9eef2);border:1px solid var(--line,#3a5061);border-radius:8px;padding:4px 4px 4px 14px;width:max-content;max-width:92vw;box-shadow:0 6px 24px #0008;font:14px/1.45 var(--sans,system-ui,sans-serif)'},
    h('span', {style: 'overflow-wrap:anywhere'}, text),
    h('button', {type: 'button', style: 'min-height:48px;min-width:72px;background:none;border:0;color:#ffa15c;font:inherit;font-weight:700;cursor:pointer',   // (5.1:1 on the bar; the accent gave 3.9)
      // (undo gets whether the bar had the focus: then it puts the focus somewhere sensible, the bar being gone)
      onclick: () => { const had = box.contains(document.activeElement); clearTimeout(box._t); box.remove(); undo(had) }}, 'Undo'));
  document.body.appendChild(box);
  // the time runs only while the bar is neither pointed at nor focused (a keyboard or slow hand reaches Undo)
  const run = () => { clearTimeout(box._t); box._t = setTimeout(() => box.remove(), Math.max(4000, ms)) };
  const hold = () => clearTimeout(box._t);
  box.addEventListener('mouseenter', hold); box.addEventListener('focusin', hold);
  box.addEventListener('mouseleave', run); box.addEventListener('focusout', run);
  run();
  return box;
};

// ---------- copy text to the clipboard ----------
// The Clipboard API where the page may use it (a secure context: https or localhost), else the old way that Safari and
// plain-http pages still allow: a selected text area and execCommand('copy'), done at once, inside the person's click
// (Safari refuses both outside a user gesture, so no await comes before either). -> Promise of true (copied) or false.
K.copyText = text => {
  const old = () => {
    const ta = document.createElement('textarea');
    ta.value = text; ta.setAttribute('readonly', ''); ta.setAttribute('aria-hidden', 'true');
    ta.style.cssText = 'position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;font-size:16px';   // 16px: iOS zooms on smaller
    const was = document.activeElement;
    document.body.appendChild(ta); ta.focus(); ta.select(); ta.setSelectionRange(0, text.length);
    let ok = false; try { ok = document.execCommand('copy') } catch (e) { ok = false }
    ta.remove(); was?.focus?.({preventScroll: true});
    return ok;
  };
  if (window.isSecureContext && navigator.clipboard?.writeText)
    return navigator.clipboard.writeText(text).then(() => true, () => old());
  return Promise.resolve(old());
};
// A small "Copy" button for a code: says "Copied" for a moment (and in the page's status line for screen readers).
K.copyButton = (text, label = 'Copy') => {
  const b = K.h('button', {type: 'button', class: 'copy', title: `Copy ${text}`, 'aria-label': `Copy ${text}`,
    onclick: async () => {
      const ok = await K.copyText(text);
      b.textContent = ok ? 'Copied' : 'Not copied'; clearTimeout(b._t); b._t = setTimeout(() => { b.textContent = label }, 1500);
      K.toast?.(ok ? `Copied ${text}` : 'Could not copy: select the code and copy it by hand');
    }}, label);
  return b;
};
