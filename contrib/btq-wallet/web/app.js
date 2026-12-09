// Bitcoin Quantum web wallet. The key lives only in this browser (localStorage);
// the node sees the public key, the unsigned transaction and the signatures.
'use strict';
(function () {
  const $ = (id) => document.getElementById(id);
  const show = (id, on) => $(id).classList.toggle('hidden', !on);
  const hex = (b) => Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
  const unhex = (s) => { const a = new Uint8Array(s.length / 2); for (let i = 0; i < a.length; i++) a[i] = parseInt(s.substr(i * 2, 2), 16); return a; };
  const msg = (id, text, cls) => { const el = $(id); el.textContent = text || ''; el.className = 'msg' + (cls ? ' ' + cls : ''); };

  let ml = null;      // WebAssembly exports
  let info = null;    // chain info from the node
  let pubkey = null;  // hex
  let address = null;
  let pending = null; // prepared transaction

  async function api(path, body) {
    const opts = body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    const res = await fetch('api/' + path, opts);
    let data;
    try { data = await res.json(); } catch (e) { throw new Error('Узел ответил не JSON (' + res.status + ')'); }
    if (!res.ok) throw new Error(data.error || ('Ошибка ' + res.status));
    return data;
  }

  async function loadWasm() {
    const res = await fetch('btq_mldsa.wasm');
    const bytes = await res.arrayBuffer();
    const { instance } = await WebAssembly.instantiate(bytes, {});
    ml = instance.exports;
  }
  const mem = () => new Uint8Array(ml.memory.buffer);

  function deriveKey(seedHex) {
    mem().set(unhex(seedHex), ml.seed_ptr());
    if (ml.keypair() !== 0) throw new Error('Не удалось вычислить ключ');
    return hex(mem().slice(ml.pk_ptr(), ml.pk_ptr() + 1312));
  }

  function signHash(seedHex, hashHex) {
    const m = mem();
    m.set(unhex(seedHex), ml.seed_ptr());
    m.set(crypto.getRandomValues(new Uint8Array(32)), ml.rnd_ptr());
    m.set(unhex(hashHex), ml.msg_ptr());
    if (ml.sign(32) !== 0) throw new Error('Подпись не удалась');
    if (ml.verify(32) !== 0) throw new Error('Подпись не прошла проверку');
    const sig = hex(mem().slice(ml.sig_ptr(), ml.sig_ptr() + 2420));
    mem().fill(0, ml.seed_ptr(), ml.seed_ptr() + 32);
    return sig;
  }

  const storeKey = () => 'btq-seed-' + info.chain;
  const getSeed = () => localStorage.getItem(storeKey());

  async function openWallet() {
    pubkey = deriveKey(getSeed());
    const a = await api('address', { pubkey });
    address = a.address;
    $('address').textContent = address;
    show('welcome', false); show('backup', false); show('wallet', true);
    await refresh();
  }

  async function refresh() {
    try {
      const b = await api('balance?address=' + encodeURIComponent(address));
      $('balance').textContent = b.spendable;
      $('immature').textContent = b.immature;
      $('incoming').textContent = b.incoming;
      $('outgoing').textContent = b.outgoing;
      $('height').textContent = b.height;
      $('net').textContent = (info.chain === 'main' ? 'основная сеть' : 'сеть ' + info.chain) + ' · блок ' + b.height;
      const ul = $('received'); ul.textContent = '';
      if (!b.received.length) { const li = document.createElement('li'); li.textContent = 'Пока пусто'; ul.appendChild(li); }
      for (const r of b.received.slice(0, 10)) {
        const li = document.createElement('li');
        const left = document.createElement('span');
        left.textContent = '+' + r.amount + ' BTQ' + (r.coinbase ? ' (майнинг)' : '');
        const right = document.createElement('span');
        right.textContent = r.confirmations ? r.confirmations + ' подтв.' : 'ждёт блока';
        li.append(left, right); ul.appendChild(li);
      }
    } catch (e) { $('balance').textContent = '?'; msg('sendMsg', e.message, 'bad'); }
  }

  function newSeed() { return hex(crypto.getRandomValues(new Uint8Array(32))); }

  async function start() {
    try {
      await loadWasm();
      info = await api('info');
      $('net').textContent = (info.chain === 'main' ? 'основная сеть' : 'сеть ' + info.chain) + ' · блок ' + info.height;
      if (getSeed()) await openWallet(); else show('welcome', true);
    } catch (e) {
      $('net').textContent = 'нет связи с узлом';
      show('welcome', true);
      msg('welcomeMsg', 'Не удалось подключиться к узлу: ' + e.message, 'bad');
    }
  }

  $('create').onclick = () => {
    const seed = newSeed();
    localStorage.setItem(storeKey(), seed);
    $('seedText').textContent = seed;
    show('welcome', false); show('backup', true);
  };
  $('backupDone').onclick = () => openWallet().catch((e) => alert(e.message));
  $('restore').onclick = async () => {
    const s = $('restoreSeed').value.trim().toLowerCase().replace(/\s+/g, '');
    if (!/^[0-9a-f]{64}$/.test(s)) { msg('welcomeMsg', 'Ключ должен состоять из 64 символов 0-9 и a-f', 'bad'); return; }
    localStorage.setItem(storeKey(), s);
    try { await openWallet(); } catch (e) { msg('welcomeMsg', e.message, 'bad'); }
  };
  $('refresh').onclick = refresh;
  $('copy').onclick = async () => {
    try { await navigator.clipboard.writeText(address); $('copy').textContent = 'Скопировано'; }
    catch (e) { const r = document.createRange(); r.selectNodeContents($('address')); const s = getSelection(); s.removeAllRanges(); s.addRange(r); $('copy').textContent = 'Выделено, скопируйте вручную'; }
    setTimeout(() => { $('copy').textContent = 'Скопировать адрес'; }, 2500);
  };
  $('all').onclick = () => { $('amount').value = 'всё'; };

  $('prepare').onclick = async () => {
    msg('sendMsg', ''); pending = null; show('confirm', false);
    const to = $('to').value.trim();
    let amount = $('amount').value.trim().replace(',', '.');
    if (amount === 'всё') amount = 'all';
    if (!to || !amount) { msg('sendMsg', 'Укажите адрес и сумму', 'bad'); return; }
    $('prepare').disabled = true;
    try {
      pending = await api('prepare', { from: address, to, amount });
      $('summary').textContent = 'Получатель: ' + pending.to + '\nСумма: ' + pending.amount + ' BTQ\nКомиссия: ' + pending.fee + ' BTQ';
      show('confirm', true);
    } catch (e) { msg('sendMsg', e.message, 'bad'); }
    $('prepare').disabled = false;
  };
  $('cancel').onclick = () => { pending = null; show('confirm', false); };
  $('sign').onclick = async () => {
    if (!pending) return;
    $('sign').disabled = true;
    try {
      const seed = getSeed();
      const signatures = pending.sighashes.map((h) => signHash(seed, h));
      const r = await api('send', { tx: pending.tx, signatures, pubkey });
      msg('sendMsg', 'Отправлено. Номер перевода:\n' + r.txid, 'ok');
      show('confirm', false); pending = null; $('amount').value = '';
      await refresh();
    } catch (e) { msg('sendMsg', e.message, 'bad'); }
    $('sign').disabled = false;
  };
  $('showSeed').onclick = () => {
    if (!confirm('Показать ключ восстановления? Убедитесь, что экран никто не видит.')) return;
    $('seedText').textContent = getSeed();
    show('backup', true); window.scrollTo(0, 0);
  };
  $('forget').onclick = () => {
    if (!confirm('Удалить кошелёк с этого устройства? Без записанного ключа монеты будут потеряны.')) return;
    if (prompt('Напишите УДАЛИТЬ для подтверждения') !== 'УДАЛИТЬ') return;
    localStorage.removeItem(storeKey());
    location.reload();
  };
  setInterval(() => { if (address && document.visibilityState === 'visible') refresh(); }, 30000);
  start();
})();
