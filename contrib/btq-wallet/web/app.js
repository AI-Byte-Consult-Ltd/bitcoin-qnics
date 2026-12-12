// Bitcoin Qnics web wallet: languages. Russian is the source text; English is
// looked up by the Russian string. Language: saved choice, else the browser's.
'use strict';
(function () {
  const EN = {
    'подключение к узлу…': 'connecting to the node…',
    'Новый кошелёк': 'New wallet',
    'Кошелёк хранит ключ только на этом устройстве. Узел никогда не видит ключ: подпись делается здесь, квантово-устойчивой подписью ML-DSA-44.': 'The wallet keeps the key only on this device. The node never sees it: signing happens here, with the quantum-resistant ML-DSA-44 signature.',
    'Создать кошелёк': 'Create wallet',
    'Или восстановить: 24 слова (в том числе из оригами-кошелька) или ключ из 64 символов': 'Or restore: 24 words (also from an origami paper wallet) or a 64-character key',
    'Восстановить': 'Restore',
    'Кошелёк закрыт': 'Wallet locked',
    'Ключ на этом устройстве зашифрован. Введите пароль кошелька.': 'The key on this device is encrypted. Enter the wallet password.',
    'Пароль': 'Password',
    'Открыть': 'Unlock',
    'Забыли пароль? Монеты не пропали: удалите кошелёк с устройства и восстановите его по 24 словам, затем задайте новый пароль.': 'Forgot the password? The coins are not lost: delete the wallet from this device, restore it from the 24 words and set a new password.',
    'Удалить кошелёк с этого устройства': 'Delete the wallet from this device',
    'Пароль кошелька': 'Wallet password',
    'Задайте пароль. Ключ будет храниться на устройстве только в зашифрованном виде, и без пароля кошелёк не откроется.': 'Set a password. The key is stored on this device only encrypted, and the wallet does not open without the password.',
    'Новый пароль (не меньше 8 символов)': 'New password (at least 8 characters)',
    'Повторите пароль': 'Repeat the password',
    'Сохранить пароль': 'Save password',
    'Отмена': 'Cancel',
    'Пароль не заменяет 24 слова: если забудете пароль, кошелёк восстанавливается только по словам.': 'The password does not replace the 24 words: if you forget it, the wallet can only be restored from the words.',
    'Ключ восстановления': 'Recovery key',
    'Перепишите эти 24 слова на бумагу и храните в надёжном месте. Кто знает ключ, тот распоряжается монетами. Потеряли телефон без ключа, значит, потеряли монеты.': 'Write these 24 words on paper and keep them safe. Whoever knows the key controls the coins. Lose the phone without the words and the coins are lost.',
    'Я записал ключ': 'I wrote the words down',
    'Баланс': 'Balance',
    'Созревают (намайненные, 100 блоков)': 'Maturing (mined, 100 blocks)',
    'Входящие, без подтверждения': 'Incoming, unconfirmed',
    'Отправляются': 'Being sent',
    'Высота блока': 'Block height',
    'Обновить': 'Refresh',
    'Мой адрес (получение и майнинг)': 'My address (receiving and mining)',
    'Скопировать адрес': 'Copy address',
    'Перевод': 'Send',
    'Адрес получателя': 'Recipient address',
    'Сумма, BQN': 'Amount, BQN',
    'Всё': 'All',
    'Далее': 'Next',
    'Подписать и отправить': 'Sign and send',
    'Поступления': 'Received',
    'Настройки': 'Settings',
    'Закрыть кошелёк': 'Lock wallet',
    'Сменить пароль': 'Change password',
    'Показать ключ восстановления': 'Show recovery key',
    ' (майнинг)': ' (mining)',
    ' BQN\nКомиссия: ': ' BQN\nFee: ',
    ' · блок ': ' · block ',
    ' подтв.': ' conf.',
    '\n\nИли ключом: ': '\n\nOr as a key: ',
    '\nСумма: ': '\nAmount: ',
    'В словах ошибка: не сходится контрольная сумма': 'The words contain an error: the checksum does not match',
    'Введите 24 слова или ключ из 64 символов 0-9, a-f': 'Enter 24 words or a key of 64 characters 0-9, a-f',
    'Введите новый пароль. Старый перестанет подходить.': 'Enter the new password. The old one will stop working.',
    'Введите пароль кошелька, чтобы показать ключ восстановления. Убедитесь, что экран никто не видит.': 'Enter the wallet password to show the recovery key. Make sure nobody can see the screen.',
    'Введите текущий пароль кошелька': 'Enter the current wallet password',
    'Выделено, скопируйте вручную': 'Selected, copy it manually',
    'Задайте пароль для этого устройства. Ключ будет храниться только в зашифрованном виде.': 'Set a password for this device. The key is stored only encrypted.',
    'Защитите кошелёк паролем': 'Protect the wallet with a password',
    'Ключ этого кошелька хранится на устройстве без пароля. Задайте пароль: ключ будет зашифрован, и без пароля кошелёк больше не откроется.': 'This wallet\'s key is stored on the device without a password. Set one: the key will be encrypted, and the wallet will not open without it.',
    'Напишите УДАЛИТЬ для подтверждения': 'Type DELETE to confirm',
    'Не удалось вычислить ключ': 'Could not derive the key',
    'Не удалось подключиться к узлу: ': 'Could not connect to the node: ',
    'Не удалось сохранить зашифрованный ключ': 'Could not save the encrypted key',
    'Неверный пароль': 'Wrong password',
    'Неизвестное слово: ': 'Unknown word: ',
    'Отправлено. Номер перевода:\n': 'Sent. Transaction id:\n',
    'Ошибка ': 'Error ',
    'Пароли не совпадают': 'The passwords do not match',
    'Пароль изменён': 'Password changed',
    'Пароль слишком короткий: нужно не меньше 8 символов': 'The password is too short: at least 8 characters',
    'Подпись не прошла проверку': 'The signature failed its check',
    'Подпись не удалась': 'Signing failed',
    'Пока пусто': 'Nothing yet',
    'Получатель: ': 'Recipient: ',
    'Проверяю пароль…': 'Checking the password…',
    'Скопировано': 'Copied',
    'УДАЛИТЬ': 'DELETE',
    'Удалить кошелёк с этого устройства? Без записанных 24 слов монеты будут потеряны.': 'Delete the wallet from this device? Without the 24 words written down the coins are lost.',
    'Узел ответил не JSON (': 'The node did not answer with JSON (',
    'Укажите адрес и сумму': 'Enter an address and an amount',
    'Шифрую ключ…': 'Encrypting the key…',
    'всё': 'all',
    'ждёт блока': 'waiting for a block',
    'нет связи с узлом': 'no connection to the node',
    'основная сеть': 'mainnet',
    'сеть ': 'network ',
    'Кошелёк закрыт ': 'Wallet locked ',
    'Перенести BQN со старого адреса Bitcoin': 'Move BQN from an old Bitcoin address',
    'У каждого, у кого были биткоины на блоке 979 499, столько же BQN на тех же адресах. Введите ключ этого адреса (WIF: 5…, K…, L…) или сид-фразу Bitcoin-кошелька (12 или 24 слова). Кошелёк найдёт BQN и перенесёт их на ваш квантовый адрес. Ключ не покидает это устройство, биткоины в сети Bitcoin не двигаются.': 'Everyone who held bitcoin at block 979 499 has the same amount of BQN on the same addresses. Enter the key of that address (WIF: 5…, K…, L…) or the seed phrase of the Bitcoin wallet (12 or 24 words). The wallet finds the BQN and moves them to your quantum address. The key never leaves this device; your bitcoin on the Bitcoin network does not move.',
    'Ключ WIF или сид-фраза Bitcoin': 'WIF key or Bitcoin seed phrase',
    'Дополнительная фраза к сид-фразе (если была, обычно пусто)': 'Seed phrase passphrase (if you used one, usually empty)',
    'Найти монеты': 'Find coins',
    'Перенести на мой квантовый адрес': 'Move to my quantum address',
    'Вычисляю ключи…': 'Deriving keys…',
    'Ищу монеты по всем адресам, это занимает около 2 минут…': 'Searching all coins of these addresses, this takes about 2 minutes…',
    'На этих адресах BQN не найдено.': 'No BQN found on these addresses.',
    'Найдено: ': 'Found: ',
    ' BQN на ': ' BQN on ',
    ' адресах': ' addresses',
    'Ещё не созрело (награды майнинга): ': 'Not mature yet (mining rewards): ',
    'Перенос: ': 'Move: ',
    ' BQN, комиссия ': ' BQN, fee ',
    'Перенесено. Номер перевода:\n': 'Moved. Transaction id:\n',
    'Не похоже ни на ключ WIF, ни на сид-фразу из 12–24 слов': 'This is neither a WIF key nor a 12–24 word seed phrase',
    'Ключ WIF повреждён: не сходится контрольная сумма': 'The WIF key is damaged: the checksum does not match',
    'Это ключ другой сети': 'This key is for another network',
    'Узел назвал чужой адрес. Кошелёк остановлен.': 'The node named a different address. The wallet stopped.',
    'Неверная сумма': 'Invalid amount',
    'Неверный адрес получателя или адрес другой сети': 'Invalid recipient address or an address of another network',
    'Перевод не прошёл проверку кошелька, подпись отменена: ': 'The transaction failed the wallet check, signing cancelled: ',
    '\nСдача на ваш адрес: ': '\nChange to your address: ',
    '\n✓ Проверено кошельком': '\n✓ Checked by the wallet',
    'узел не описал тратимые монеты': 'the node did not describe the coins being spent',
    'перевод тратит монету, которая вам не принадлежит': 'the transaction spends a coin that is not yours',
    'неверный адрес получателя': 'invalid recipient address',
    'пустой выход': 'empty output',
    'перевод платит на адрес, которого вы не вводили': 'the transaction pays an address you did not enter',
    'введённый вами получатель не получает денег': 'the recipient you entered is not paid',
    'комиссия отрицательная или больше 0.01 BQN': 'the fee is negative or above 0.01 BQN',
    'сумма отличается от введённой': 'the amount differs from what you entered',
    'перевод заблокирован по времени': 'the transaction is time-locked',
    'узел просит подписать не этот перевод': 'the node asked to sign something other than this transaction',
    'В сид-фразе ошибка: не сходится контрольная сумма': 'The seed phrase contains an error: the checksum does not match',
  };
  const saved = localStorage.getItem('btq-lang');
  const lang = saved || ((navigator.language || '').toLowerCase().startsWith('ru') ? 'ru' : 'en');
  window.BTQ_LANG = lang;
  window.L = (ru) => (lang === 'en' && Object.prototype.hasOwnProperty.call(EN, ru)) ? EN[ru] : ru;
  function translateDom() {
    document.documentElement.lang = lang;
    if (lang !== 'en') return;
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walk.nextNode()) nodes.push(walk.currentNode);
    for (const n of nodes) {
      const t = n.nodeValue.trim();
      if (t && Object.prototype.hasOwnProperty.call(EN, t)) n.nodeValue = n.nodeValue.replace(t, EN[t]);
    }
  }
  function langSwitch() {
    const el = document.getElementById('lang');
    if (!el) return;
    el.textContent = lang === 'en' ? 'Русский' : 'English';
    el.onclick = (e) => { e.preventDefault(); localStorage.setItem('btq-lang', lang === 'en' ? 'ru' : 'en'); location.reload(); };
  }
  document.addEventListener('DOMContentLoaded', () => { translateDom(); langSwitch(); });
})();

// ---- BEGIN tx-verify (checked like a hardware wallet; also run by test-verify.mjs) ----
// The node prepares the transaction, but the wallet trusts nothing it says: it
// parses the transaction itself, checks that every input is its own coin, that
// the recipient and amount are exactly what was typed and that any other output
// is change to its own address, works out the fee, and computes the signature
// hashes itself. The hashes commit to all spent amounts, so a node that lies
// about them only gets an invalid signature.
globalThis.BTQVerify = (function () {
  'use strict';
  const unhex = (s) => { if (!/^([0-9a-f]{2})*$/i.test(s)) throw new Error('not hex'); const a = new Uint8Array(s.length / 2); for (let i = 0; i < a.length; i++) a[i] = parseInt(s.substr(i * 2, 2), 16); return a; };
  const hex = (b) => Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
  const cat = (...a) => { const o = new Uint8Array(a.reduce((n, x) => n + x.length, 0)); let i = 0; for (const x of a) { o.set(x, i); i += x.length; } return o; };
  const sha256 = async (b) => new Uint8Array(await crypto.subtle.digest('SHA-256', b));
  const u32 = (n) => { const b = new Uint8Array(4); new DataView(b.buffer).setUint32(0, n >>> 0, true); return b; };
  const i64 = (n) => { const b = new Uint8Array(8); new DataView(b.buffer).setBigInt64(0, BigInt(n), true); return b; };
  const varint = (n) => n < 0xfd ? Uint8Array.of(n) : n <= 0xffff ? Uint8Array.of(0xfd, n & 255, n >> 8) : cat(Uint8Array.of(0xfe), u32(n));

  // bech32 / bech32m (BIP173 / BIP350)
  const CS = 'qpzry9x8gf2tvdw0s3jn54khce6mua7l';
  function polymod(v) {
    const G = [0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3]; let c = 1;
    for (const x of v) { const b = c >>> 25; c = ((c & 0x1ffffff) << 5) ^ x; for (let i = 0; i < 5; i++) if ((b >>> i) & 1) c ^= G[i]; }
    return c >>> 0;
  }
  const hrpExpand = (h) => [...[...h].map((c) => c.charCodeAt(0) >> 5), 0, ...[...h].map((c) => c.charCodeAt(0) & 31)];
  function convert(data, from, to, pad) {
    let acc = 0, bits = 0; const out = [], max = (1 << to) - 1;
    for (const v of data) { acc = (acc << from) | v; bits += from; while (bits >= to) { bits -= to; out.push((acc >> bits) & max); } }
    if (pad) { if (bits) out.push((acc << (to - bits)) & max); } else if (bits >= from || ((acc << (to - bits)) & max)) return null;
    return out;
  }
  function segwitDecode(hrp, addr) {
    const a = addr.toLowerCase();
    if (addr !== a && addr !== addr.toUpperCase()) return null;
    const p = a.lastIndexOf('1');
    if (p < 1 || a.slice(0, p) !== hrp || a.length > 90) return null;
    const d = [...a.slice(p + 1)].map((c) => CS.indexOf(c));
    if (d.length < 7 || d.some((x) => x < 0)) return null;
    const ver = d[0], chk = polymod([...hrpExpand(hrp), ...d]);
    if (chk !== (ver === 0 ? 1 : 0x2bc830a3)) return null;
    const prog = convert(d.slice(1, -6), 5, 8, false);
    if (!prog || prog.length < 2 || prog.length > 40 || ver > 16) return null;
    if (ver === 0 && prog.length !== 20 && prog.length !== 32) return null;
    return { ver, prog: Uint8Array.from(prog) };
  }
  // Bitcoin Qnics: quantum (witness v2, 32-byte) addresses have their own prefix, bqn1z…;
  // the older Bitcoin-style spelling bc1z… of the same address is still accepted.
  const QHRP = { bc: 'bqn', tb: 'tbqn', tq: 'tqn', bcrt: 'bqnrt' };
  const qhrpOf = (hrp) => QHRP[hrp] || hrp;
  function segwitEncode(hrp, ver, prog) {
    const d = [ver, ...convert(prog, 8, 5, true)];
    const p = polymod([...hrpExpand(hrp), ...d, 0, 0, 0, 0, 0, 0]) ^ (ver === 0 ? 1 : 0x2bc830a3);
    return hrp + '1' + [...d, ...[0, 1, 2, 3, 4, 5].map((i) => (p >>> (5 * (5 - i))) & 31)].map((x) => CS[x]).join('');
  }
  const B58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
  async function b58check(s) {
    let n = 0n;
    for (const c of s) { const i = B58.indexOf(c); if (i < 0) return null; n = n * 58n + BigInt(i); }
    let h = n.toString(16); if (h.length % 2) h = '0' + h;
    const raw = cat(new Uint8Array(s.length - s.replace(/^1+/, '').length), h === '00' ? new Uint8Array(0) : unhex(h));
    if (raw.length !== 25) return null;
    const body = raw.slice(0, 21), chk = (await sha256(await sha256(body))).slice(0, 4);
    return chk.every((x, i) => x === raw[21 + i]) ? body : null;
  }
  // scriptPubKey of an address, computed here (not by the node)
  async function addressScript(addr, hrp) {
    let sw = segwitDecode(hrp, addr.trim());
    if (!sw) {
      const q = segwitDecode(qhrpOf(hrp), addr.trim());
      if (q && q.ver === 2 && q.prog.length === 32) sw = q;
    }
    if (sw) return hex(cat(Uint8Array.of(sw.ver ? 0x50 + sw.ver : 0, sw.prog.length), sw.prog));
    const b = await b58check(addr.trim());
    if (!b) return null;
    const main = hrp === 'bc';
    if (b[0] === (main ? 0x00 : 0x6f)) return '76a914' + hex(b.slice(1)) + '88ac';
    if (b[0] === (main ? 0x05 : 0xc4)) return 'a914' + hex(b.slice(1)) + '87';
    return null;
  }
  // own witness v2 output: OP_2 PUSH32 SHA256(ML-DSA-44 public key)
  async function ownScript(pubkeyHex) { return '5220' + hex(await sha256(unhex(pubkeyHex))); }
  async function ownAddress(pubkeyHex, hrp) { return segwitEncode(qhrpOf(hrp), 2, await sha256(unhex(pubkeyHex))); }

  function parseTx(h) {
    const b = unhex(h); let p = 0;
    const need = (n) => { if (p + n > b.length) throw new Error('short transaction'); };
    const take = (n) => { need(n); const r = b.slice(p, p + n); p += n; return r; };
    const rd32 = () => { need(4); const v = new DataView(b.buffer, p, 4).getUint32(0, true); p += 4; return v; };
    const rdvi = () => { const f = take(1)[0]; if (f < 0xfd) return f; if (f === 0xfd) { const r = take(2); return r[0] | (r[1] << 8); } if (f === 0xfe) return rd32(); throw new Error('bad size'); };
    const version = new DataView(take(4).buffer).getInt32(0, true);
    const nin = rdvi();
    if (nin === 0) throw new Error('no inputs (or witness data)');
    const vin = [];
    for (let i = 0; i < nin; i++) {
      const txid = take(32), vout = rd32(), ss = take(rdvi()), seq = rd32();
      if (ss.length) throw new Error('input has a scriptSig');
      vin.push({ prevout: cat(txid, u32(vout)), seq });
    }
    const nout = rdvi(), vout = [];
    for (let i = 0; i < nout; i++) {
      need(8); const value = new DataView(b.buffer, p, 8).getBigInt64(0, true); p += 8;
      vout.push({ value, script: hex(take(rdvi())) });
    }
    const locktime = rd32();
    if (p !== b.length) throw new Error('extra bytes after the transaction');
    return { version, vin, vout, locktime };
  }

  async function tagged(tag, msg) { const t = await sha256(new TextEncoder().encode(tag)); return sha256(cat(t, t, msg)); }
  // SignatureHashSchnorr(SIGHASH_DEFAULT | SIGHASH_FORKID, SigVersion::QUANTUM, forkid) of src/script/interpreter.cpp
  async function sighashes(tx, spent) {
    const sh = async (parts) => sha256(cat(...parts));
    const prevouts = await sh(tx.vin.map((x) => x.prevout));
    const amounts = await sh(spent.map((s) => i64(s.amount_sats)));
    const scripts = await sh(spent.map((s) => { const sc = unhex(s.script); return cat(varint(sc.length), sc); }));
    const seqs = await sh(tx.vin.map((x) => u32(x.seq)));
    const outs = await sh(tx.vout.map((o) => { const sc = unhex(o.script); return cat(i64(o.value), varint(sc.length), sc); }));
    const head = cat(Uint8Array.of(0x00, 0x40), u32(tx.version), u32(tx.locktime), prevouts, amounts, scripts, seqs, outs, Uint8Array.of(2 << 1));
    const res = [];
    for (let i = 0; i < tx.vin.length; i++) res.push(hex(await tagged('BTQ/TapSighash', cat(head, u32(i)))));
    return res;
  }

  const MAX_FEE = 1000000n;  // 0.01 BQN: a bigger fee is refused, whatever the node says
  // Returns { to, amount, fee, change, sighashes } checked here; throws on any mismatch.
  async function check(p, typed, pubkeyHex, hrp, tipHeight) {
    const tx = parseTx(p.tx);
    const own = await ownScript(pubkeyHex);
    if (!Array.isArray(p.spent) || p.spent.length !== tx.vin.length) throw new Error('узел не описал тратимые монеты');
    for (const s of p.spent) {
      if (s.script !== own) throw new Error('перевод тратит монету, которая вам не принадлежит');
      if (!Number.isSafeInteger(s.amount_sats) || s.amount_sats <= 0) throw new Error('узел не описал тратимые монеты');
    }
    const toScript = await addressScript(typed.to, hrp);
    if (!toScript) throw new Error('неверный адрес получателя');
    let paid = 0n, change = 0n, toCount = 0;
    for (const o of tx.vout) {
      if (o.value <= 0n) throw new Error('пустой выход');
      if (o.script === toScript && toCount === 0) { paid += o.value; toCount++; }
      else if (o.script === own) change += o.value;
      else throw new Error('перевод платит на адрес, которого вы не вводили');
    }
    if (toCount !== 1) throw new Error('введённый вами получатель не получает денег');
    const inSum = p.spent.reduce((n, s) => n + BigInt(s.amount_sats), 0n);
    const fee = inSum - paid - change;
    if (fee < 0n || fee > MAX_FEE) throw new Error('комиссия отрицательная или больше 0.01 BQN');
    if (typed.amountSats !== 'all' && paid !== BigInt(typed.amountSats)) throw new Error('сумма отличается от введённой');
    if (typed.amountSats === 'all' && change !== 0n) throw new Error('сумма отличается от введённой');
    if (tx.locktime >= 500000000 || (tipHeight !== undefined && tx.locktime > tipHeight + 1)) throw new Error('перевод заблокирован по времени');
    const hashes = await sighashes(tx, p.spent);
    if (!Array.isArray(p.sighashes) || p.sighashes.length !== hashes.length || p.sighashes.some((h, i) => h !== hashes[i])) throw new Error('узел просит подписать не этот перевод');
    return { to: typed.to.trim(), amount: paid, fee, change, sighashes: hashes };
  }
  // "1.5" -> 150000000n; null if not a valid amount
  function parseAmount(s) {
    const m = /^(\d{1,8})(?:\.(\d{1,8}))?$/.exec(s);
    if (!m) return null;
    const v = BigInt(m[1]) * 100000000n + BigInt((m[2] || '').padEnd(8, '0'));
    return v > 0n ? v : null;
  }
  const fmt = (sats) => { const s = sats.toString().padStart(9, '0'); return s.slice(0, -8) + '.' + s.slice(-8); };
  return { check, parseAmount, fmt, addressScript, ownAddress, ownScript, parseTx, sighashes };
})();
// ---- END tx-verify ----

// Bitcoin Qnics web wallet. The key lives only in this browser (localStorage,
// encrypted with the wallet password);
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
  let address = null, shownAddress = null;
  let pending = null; // prepared transaction

  async function api(path, body) {
    const opts = body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    const res = await fetch('api/' + path, opts);
    let data;
    try { data = await res.json(); } catch (e) { throw new Error(L('Узел ответил не JSON (') + res.status + ')'); }
    if (!res.ok) throw new Error(data.error || (L('Ошибка ') + res.status));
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
    if (ml.keypair() !== 0) throw new Error(L('Не удалось вычислить ключ'));
    return hex(mem().slice(ml.pk_ptr(), ml.pk_ptr() + 1312));
  }

  function signHash(seedHex, hashHex) {
    const m = mem();
    m.set(unhex(seedHex), ml.seed_ptr());
    m.set(crypto.getRandomValues(new Uint8Array(32)), ml.rnd_ptr());
    m.set(unhex(hashHex), ml.msg_ptr());
    if (ml.sign(32) !== 0) throw new Error(L('Подпись не удалась'));
    if (ml.verify(32) !== 0) throw new Error(L('Подпись не прошла проверку'));
    const sig = hex(mem().slice(ml.sig_ptr(), ml.sig_ptr() + 2420));
    mem().fill(0, ml.seed_ptr(), ml.seed_ptr() + 32);
    return sig;
  }

  // The key is stored only encrypted with the wallet password: PBKDF2-SHA256
  // (600 000 rounds, random salt) -> AES-256-GCM, both from the browser's Web Crypto.
  // Unlocked, it is held in memory only and dropped on lock or after 15 idle minutes.
  const storeKey = () => 'btq-seed-' + info.chain;    // old, unencrypted (v1 wallets)
  const vaultKey = () => 'btq-vault-' + info.chain;   // encrypted
  const PBKDF2_ROUNDS = 600000;
  const IDLE_LOCK_MS = 15 * 60 * 1000;
  let seed = null;     // hex, only while unlocked
  let afterPw = null;  // what to do once a password is set
  const getSeed = () => { if (!seed) throw new Error(L('Кошелёк закрыт')); return seed; };
  const b64 = (u) => btoa(String.fromCharCode(...u));
  const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));

  async function aesKey(password, salt, rounds) {
    const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(password), 'PBKDF2', false, ['deriveKey']);
    return crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations: rounds },
      base, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
  }
  async function saveVault(seedHex, password) {
    const salt = crypto.getRandomValues(new Uint8Array(16));
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const key = await aesKey(password, salt, PBKDF2_ROUNDS);
    const ct = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, unhex(seedHex)));
    localStorage.setItem(vaultKey(), JSON.stringify({ v: 1, kdf: 'PBKDF2-SHA256', rounds: PBKDF2_ROUNDS, salt: b64(salt), iv: b64(iv), ct: b64(ct) }));
    const back = await openVault(password);  // read back before the plain copy goes
    if (back !== seedHex) throw new Error(L('Не удалось сохранить зашифрованный ключ'));
    localStorage.removeItem(storeKey());
  }
  async function openVault(password) {
    const v = JSON.parse(localStorage.getItem(vaultKey()));
    const key = await aesKey(password, unb64(v.salt), v.rounds);
    try {
      return hex(new Uint8Array(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: unb64(v.iv) }, key, unb64(v.ct))));
    } catch (e) { throw new Error(L('Неверный пароль')); }
  }
  function screen(id) {
    for (const x of ['welcome', 'backup', 'wallet', 'unlock', 'setpw']) show(x, x === id);
  }
  function askPassword(title, text, then, cancellable) {
    $('setpwTitle').textContent = title; $('setpwText').textContent = text;
    $('pw1').value = ''; $('pw2').value = ''; msg('setpwMsg', '');
    show('setpwCancel', !!cancellable);
    afterPw = then; screen('setpw'); $('pw1').focus();
  }
  function lockWallet() {
    legacyReset();
    seed = null; pubkey = null; address = null; pending = null;
    $('unlockPw').value = ''; msg('unlockMsg', ''); screen('unlock');
  }
  let lastActive = Date.now();
  for (const ev of ['pointerdown', 'keydown', 'touchstart']) addEventListener(ev, () => { lastActive = Date.now(); }, { passive: true });
  setInterval(() => { if (seed && Date.now() - lastActive > IDLE_LOCK_MS) lockWallet(); }, 20000);

  async function openWallet() {
    pubkey = deriveKey(getSeed());
    const a = await api('address', { pubkey });
    // the address is computed here too: a node that names another address is refused
    if (await BTQVerify.addressScript(a.address, info.hrp) !== await BTQVerify.ownScript(pubkey)) throw new Error(L('Узел назвал чужой адрес. Кошелёк остановлен.'));
    address = a.address;  // as the node writes it (older nodes: bc1z…), for the node's API
    shownAddress = await BTQVerify.ownAddress(pubkey, info.hrp);  // bqn1z…
    $('address').textContent = shownAddress;
    screen('wallet');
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
      $('net').textContent = (info.chain === 'main' ? L('основная сеть') : L('сеть ') + info.chain) + L(' · блок ') + b.height;
      const ul = $('received'); ul.textContent = '';
      if (!b.received.length) { const li = document.createElement('li'); li.textContent = L('Пока пусто'); ul.appendChild(li); }
      for (const r of b.received.slice(0, 10)) {
        const li = document.createElement('li');
        const left = document.createElement('span');
        left.textContent = '+' + r.amount + ' BQN' + (r.coinbase ? L(' (майнинг)') : '');
        const right = document.createElement('span');
        right.textContent = r.confirmations ? r.confirmations + L(' подтв.') : L('ждёт блока');
        li.append(left, right); ul.appendChild(li);
      }
    } catch (e) { $('balance').textContent = '?'; msg('sendMsg', e.message, 'bad'); }
  }

  function newSeed() { return hex(crypto.getRandomValues(new Uint8Array(32))); }

  // The 32-byte key can also be written as 24 words (BIP39 English list and
  // checksum). The words ARE the key; they are not run through BIP39's PBKDF2,
  // so they do not open Bitcoin wallets and Bitcoin seed phrases do not open this one.
  const WORDS = 'abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve acid acoustic acquire across act action actor actress actual adapt add addict address adjust admit adult advance advice aerobic affair afford afraid again age agent agree ahead aim air airport aisle alarm album alcohol alert alien all alley allow almost alone alpha already also alter always amateur amazing among amount amused analyst anchor ancient anger angle angry animal ankle announce annual another answer antenna antique anxiety any apart apology appear apple approve april arch arctic area arena argue arm armed armor army around arrange arrest arrive arrow art artefact artist artwork ask aspect assault asset assist assume asthma athlete atom attack attend attitude attract auction audit august aunt author auto autumn average avocado avoid awake aware away awesome awful awkward axis baby bachelor bacon badge bag balance balcony ball bamboo banana banner bar barely bargain barrel base basic basket battle beach bean beauty because become beef before begin behave behind believe below belt bench benefit best betray better between beyond bicycle bid bike bind biology bird birth bitter black blade blame blanket blast bleak bless blind blood blossom blouse blue blur blush board boat body boil bomb bone bonus book boost border boring borrow boss bottom bounce box boy bracket brain brand brass brave bread breeze brick bridge brief bright bring brisk broccoli broken bronze broom brother brown brush bubble buddy budget buffalo build bulb bulk bullet bundle bunker burden burger burst bus business busy butter buyer buzz cabbage cabin cable cactus cage cake call calm camera camp can canal cancel candy cannon canoe canvas canyon capable capital captain car carbon card cargo carpet carry cart case cash casino castle casual cat catalog catch category cattle caught cause caution cave ceiling celery cement census century cereal certain chair chalk champion change chaos chapter charge chase chat cheap check cheese chef cherry chest chicken chief child chimney choice choose chronic chuckle chunk churn cigar cinnamon circle citizen city civil claim clap clarify claw clay clean clerk clever click client cliff climb clinic clip clock clog close cloth cloud clown club clump cluster clutch coach coast coconut code coffee coil coin collect color column combine come comfort comic common company concert conduct confirm congress connect consider control convince cook cool copper copy coral core corn correct cost cotton couch country couple course cousin cover coyote crack cradle craft cram crane crash crater crawl crazy cream credit creek crew cricket crime crisp critic crop cross crouch crowd crucial cruel cruise crumble crunch crush cry crystal cube culture cup cupboard curious current curtain curve cushion custom cute cycle dad damage damp dance danger daring dash daughter dawn day deal debate debris decade december decide decline decorate decrease deer defense define defy degree delay deliver demand demise denial dentist deny depart depend deposit depth deputy derive describe desert design desk despair destroy detail detect develop device devote diagram dial diamond diary dice diesel diet differ digital dignity dilemma dinner dinosaur direct dirt disagree discover disease dish dismiss disorder display distance divert divide divorce dizzy doctor document dog doll dolphin domain donate donkey donor door dose double dove draft dragon drama drastic draw dream dress drift drill drink drip drive drop drum dry duck dumb dune during dust dutch duty dwarf dynamic eager eagle early earn earth easily east easy echo ecology economy edge edit educate effort egg eight either elbow elder electric elegant element elephant elevator elite else embark embody embrace emerge emotion employ empower empty enable enact end endless endorse enemy energy enforce engage engine enhance enjoy enlist enough enrich enroll ensure enter entire entry envelope episode equal equip era erase erode erosion error erupt escape essay essence estate eternal ethics evidence evil evoke evolve exact example excess exchange excite exclude excuse execute exercise exhaust exhibit exile exist exit exotic expand expect expire explain expose express extend extra eye eyebrow fabric face faculty fade faint faith fall false fame family famous fan fancy fantasy farm fashion fat fatal father fatigue fault favorite feature february federal fee feed feel female fence festival fetch fever few fiber fiction field figure file film filter final find fine finger finish fire firm first fiscal fish fit fitness fix flag flame flash flat flavor flee flight flip float flock floor flower fluid flush fly foam focus fog foil fold follow food foot force forest forget fork fortune forum forward fossil foster found fox fragile frame frequent fresh friend fringe frog front frost frown frozen fruit fuel fun funny furnace fury future gadget gain galaxy gallery game gap garage garbage garden garlic garment gas gasp gate gather gauge gaze general genius genre gentle genuine gesture ghost giant gift giggle ginger giraffe girl give glad glance glare glass glide glimpse globe gloom glory glove glow glue goat goddess gold good goose gorilla gospel gossip govern gown grab grace grain grant grape grass gravity great green grid grief grit grocery group grow grunt guard guess guide guilt guitar gun gym habit hair half hammer hamster hand happy harbor hard harsh harvest hat have hawk hazard head health heart heavy hedgehog height hello helmet help hen hero hidden high hill hint hip hire history hobby hockey hold hole holiday hollow home honey hood hope horn horror horse hospital host hotel hour hover hub huge human humble humor hundred hungry hunt hurdle hurry hurt husband hybrid ice icon idea identify idle ignore ill illegal illness image imitate immense immune impact impose improve impulse inch include income increase index indicate indoor industry infant inflict inform inhale inherit initial inject injury inmate inner innocent input inquiry insane insect inside inspire install intact interest into invest invite involve iron island isolate issue item ivory jacket jaguar jar jazz jealous jeans jelly jewel job join joke journey joy judge juice jump jungle junior junk just kangaroo keen keep ketchup key kick kid kidney kind kingdom kiss kit kitchen kite kitten kiwi knee knife knock know lab label labor ladder lady lake lamp language laptop large later latin laugh laundry lava law lawn lawsuit layer lazy leader leaf learn leave lecture left leg legal legend leisure lemon lend length lens leopard lesson letter level liar liberty library license life lift light like limb limit link lion liquid list little live lizard load loan lobster local lock logic lonely long loop lottery loud lounge love loyal lucky luggage lumber lunar lunch luxury lyrics machine mad magic magnet maid mail main major make mammal man manage mandate mango mansion manual maple marble march margin marine market marriage mask mass master match material math matrix matter maximum maze meadow mean measure meat mechanic medal media melody melt member memory mention menu mercy merge merit merry mesh message metal method middle midnight milk million mimic mind minimum minor minute miracle mirror misery miss mistake mix mixed mixture mobile model modify mom moment monitor monkey monster month moon moral more morning mosquito mother motion motor mountain mouse move movie much muffin mule multiply muscle museum mushroom music must mutual myself mystery myth naive name napkin narrow nasty nation nature near neck need negative neglect neither nephew nerve nest net network neutral never news next nice night noble noise nominee noodle normal north nose notable note nothing notice novel now nuclear number nurse nut oak obey object oblige obscure observe obtain obvious occur ocean october odor off offer office often oil okay old olive olympic omit once one onion online only open opera opinion oppose option orange orbit orchard order ordinary organ orient original orphan ostrich other outdoor outer output outside oval oven over own owner oxygen oyster ozone pact paddle page pair palace palm panda panel panic panther paper parade parent park parrot party pass patch path patient patrol pattern pause pave payment peace peanut pear peasant pelican pen penalty pencil people pepper perfect permit person pet phone photo phrase physical piano picnic picture piece pig pigeon pill pilot pink pioneer pipe pistol pitch pizza place planet plastic plate play please pledge pluck plug plunge poem poet point polar pole police pond pony pool popular portion position possible post potato pottery poverty powder power practice praise predict prefer prepare present pretty prevent price pride primary print priority prison private prize problem process produce profit program project promote proof property prosper protect proud provide public pudding pull pulp pulse pumpkin punch pupil puppy purchase purity purpose purse push put puzzle pyramid quality quantum quarter question quick quit quiz quote rabbit raccoon race rack radar radio rail rain raise rally ramp ranch random range rapid rare rate rather raven raw razor ready real reason rebel rebuild recall receive recipe record recycle reduce reflect reform refuse region regret regular reject relax release relief rely remain remember remind remove render renew rent reopen repair repeat replace report require rescue resemble resist resource response result retire retreat return reunion reveal review reward rhythm rib ribbon rice rich ride ridge rifle right rigid ring riot ripple risk ritual rival river road roast robot robust rocket romance roof rookie room rose rotate rough round route royal rubber rude rug rule run runway rural sad saddle sadness safe sail salad salmon salon salt salute same sample sand satisfy satoshi sauce sausage save say scale scan scare scatter scene scheme school science scissors scorpion scout scrap screen script scrub sea search season seat second secret section security seed seek segment select sell seminar senior sense sentence series service session settle setup seven shadow shaft shallow share shed shell sheriff shield shift shine ship shiver shock shoe shoot shop short shoulder shove shrimp shrug shuffle shy sibling sick side siege sight sign silent silk silly silver similar simple since sing siren sister situate six size skate sketch ski skill skin skirt skull slab slam sleep slender slice slide slight slim slogan slot slow slush small smart smile smoke smooth snack snake snap sniff snow soap soccer social sock soda soft solar soldier solid solution solve someone song soon sorry sort soul sound soup source south space spare spatial spawn speak special speed spell spend sphere spice spider spike spin spirit split spoil sponsor spoon sport spot spray spread spring spy square squeeze squirrel stable stadium staff stage stairs stamp stand start state stay steak steel stem step stereo stick still sting stock stomach stone stool story stove strategy street strike strong struggle student stuff stumble style subject submit subway success such sudden suffer sugar suggest suit summer sun sunny sunset super supply supreme sure surface surge surprise surround survey suspect sustain swallow swamp swap swarm swear sweet swift swim swing switch sword symbol symptom syrup system table tackle tag tail talent talk tank tape target task taste tattoo taxi teach team tell ten tenant tennis tent term test text thank that theme then theory there they thing this thought three thrive throw thumb thunder ticket tide tiger tilt timber time tiny tip tired tissue title toast tobacco today toddler toe together toilet token tomato tomorrow tone tongue tonight tool tooth top topic topple torch tornado tortoise toss total tourist toward tower town toy track trade traffic tragic train transfer trap trash travel tray treat tree trend trial tribe trick trigger trim trip trophy trouble truck true truly trumpet trust truth try tube tuition tumble tuna tunnel turkey turn turtle twelve twenty twice twin twist two type typical ugly umbrella unable unaware uncle uncover under undo unfair unfold unhappy uniform unique unit universe unknown unlock until unusual unveil update upgrade uphold upon upper upset urban urge usage use used useful useless usual utility vacant vacuum vague valid valley valve van vanish vapor various vast vault vehicle velvet vendor venture venue verb verify version very vessel veteran viable vibrant vicious victory video view village vintage violin virtual virus visa visit visual vital vivid vocal voice void volcano volume vote voyage wage wagon wait walk wall walnut want warfare warm warrior wash wasp waste water wave way wealth weapon wear weasel weather web wedding weekend weird welcome west wet whale what wheat wheel when where whip whisper wide width wife wild will win window wine wing wink winner winter wire wisdom wise wish witness wolf woman wonder wood wool word work world worry worth wrap wreck wrestle wrist write wrong yard year yellow you young youth zebra zero zone zoo'.split(' ');
  async function seedWords(seedHex) {
    const seed = unhex(seedHex);
    const cs = new Uint8Array(await crypto.subtle.digest('SHA-256', seed))[0];
    let bits = ''; for (const b of seed) bits += b.toString(2).padStart(8, '0');
    bits += cs.toString(2).padStart(8, '0');
    const w = []; for (let i = 0; i < 24; i++) w.push(WORDS[parseInt(bits.slice(i * 11, i * 11 + 11), 2)]);
    return w;
  }
  async function parseSeed(text) {
    const t = text.trim().toLowerCase();
    const h = t.replace(/\s+/g, '');
    if (/^[0-9a-f]{64}$/.test(h)) return h;
    const words = t.split(/\s+/);
    if (words.length !== 24) throw new Error(L('Введите 24 слова или ключ из 64 символов 0-9, a-f'));
    let bits = '';
    for (const w of words) { const i = WORDS.indexOf(w); if (i < 0) throw new Error(L('Неизвестное слово: ') + w); bits += i.toString(2).padStart(11, '0'); }
    const seed = new Uint8Array(32); for (let i = 0; i < 32; i++) seed[i] = parseInt(bits.slice(i * 8, i * 8 + 8), 2);
    const cs = new Uint8Array(await crypto.subtle.digest('SHA-256', seed))[0];
    if (cs !== parseInt(bits.slice(256), 2)) throw new Error(L('В словах ошибка: не сходится контрольная сумма'));
    return hex(seed);
  }
  async function showBackup(seedHex) {
    const w = await seedWords(seedHex);
    $('seedText').textContent = w.map((x, i) => (i + 1) + '. ' + x).join('  ') + L('\n\nИли ключом: ') + seedHex;
  }

  async function start() {
    try {
      await loadWasm();
      info = await api('info');
      $('net').textContent = (info.chain === 'main' ? L('основная сеть') : L('сеть ') + info.chain) + L(' · блок ') + info.height;
      if (localStorage.getItem(vaultKey())) { screen('unlock'); $('unlockPw').focus(); }
      else if (localStorage.getItem(storeKey())) {
        seed = localStorage.getItem(storeKey());
        askPassword(L('Защитите кошелёк паролем'), L('Ключ этого кошелька хранится на устройстве без пароля. Задайте пароль: ключ будет зашифрован, и без пароля кошелёк больше не откроется.'), openWallet);
      } else screen('welcome');
    } catch (e) {
      $('net').textContent = L('нет связи с узлом');
      show('welcome', true);
      msg('welcomeMsg', L('Не удалось подключиться к узлу: ') + e.message, 'bad');
    }
  }

  let backupThen = null;
  $('create').onclick = () => {
    seed = newSeed();
    showBackup(seed).catch((e) => alert(e.message));
    backupThen = () => askPassword(L('Пароль кошелька'), L('Задайте пароль. Ключ будет храниться на устройстве только в зашифрованном виде, и без пароля кошелёк не откроется.'), openWallet);
    screen('backup');
  };
  $('backupDone').onclick = () => {
    $('seedText').textContent = '';
    if (backupThen) { const f = backupThen; backupThen = null; f(); } else screen('wallet');
  };
  $('restore').onclick = async () => {
    try { seed = await parseSeed($('restoreSeed').value); } catch (e) { msg('welcomeMsg', e.message, 'bad'); return; }
    $('restoreSeed').value = '';
    askPassword(L('Пароль кошелька'), L('Задайте пароль для этого устройства. Ключ будет храниться только в зашифрованном виде.'), openWallet);
  };
  $('setpwBtn').onclick = async () => {
    const a = $('pw1').value, b = $('pw2').value;
    if (a.length < 8) { msg('setpwMsg', L('Пароль слишком короткий: нужно не меньше 8 символов'), 'bad'); return; }
    if (a !== b) { msg('setpwMsg', L('Пароли не совпадают'), 'bad'); return; }
    $('setpwBtn').disabled = true; msg('setpwMsg', L('Шифрую ключ…'));
    try {
      await saveVault(getSeed(), a);
      $('pw1').value = ''; $('pw2').value = '';
      const f = afterPw; afterPw = null;
      if (f) await f(); else screen('wallet');
      if (f === null) msg('sendMsg', L('Пароль изменён'), 'ok');
    } catch (e) { msg('setpwMsg', e.message, 'bad'); }
    $('setpwBtn').disabled = false;
  };
  $('setpwCancel').onclick = () => { afterPw = null; screen('wallet'); };
  $('unlockBtn').onclick = async () => {
    $('unlockBtn').disabled = true; msg('unlockMsg', L('Проверяю пароль…'));
    try {
      seed = await openVault($('unlockPw').value);
      $('unlockPw').value = ''; msg('unlockMsg', '');
      await openWallet();
    } catch (e) { seed = null; msg('unlockMsg', e.message, 'bad'); }
    $('unlockBtn').disabled = false;
  };
  $('unlockPw').addEventListener('keydown', (e) => { if (e.key === 'Enter') $('unlockBtn').click(); });
  $('lock').onclick = lockWallet;
  $('changePw').onclick = async () => {
    const pw = prompt(L('Введите текущий пароль кошелька'));
    if (pw === null) return;
    try { if (await openVault(pw) !== getSeed()) throw new Error(L('Неверный пароль')); }
    catch (e) { msg('sendMsg', e.message, 'bad'); return; }
    askPassword(L('Сменить пароль'), L('Введите новый пароль. Старый перестанет подходить.'), null, true);
  };
  $('refresh').onclick = refresh;
  $('copy').onclick = async () => {
    try { await navigator.clipboard.writeText(shownAddress); $('copy').textContent = L('Скопировано'); }
    catch (e) { const r = document.createRange(); r.selectNodeContents($('address')); const s = getSelection(); s.removeAllRanges(); s.addRange(r); $('copy').textContent = L('Выделено, скопируйте вручную'); }
    setTimeout(() => { $('copy').textContent = L('Скопировать адрес'); }, 2500);
  };
  $('all').onclick = () => { $('amount').value = L('всё'); };

  $('prepare').onclick = async () => {
    msg('sendMsg', ''); pending = null; show('confirm', false);
    const to = $('to').value.trim();
    let amount = $('amount').value.trim().replace(',', '.');
    if (amount === L('всё')) amount = 'all';
    if (!to || !amount) { msg('sendMsg', L('Укажите адрес и сумму'), 'bad'); return; }
    const amountSats = amount === 'all' ? 'all' : BTQVerify.parseAmount(amount);
    if (amountSats === null) { msg('sendMsg', L('Неверная сумма'), 'bad'); return; }
    if (!await BTQVerify.addressScript(to, info.hrp)) { msg('sendMsg', L('Неверный адрес получателя или адрес другой сети'), 'bad'); return; }
    $('prepare').disabled = true;
    try {
      const p = await api('prepare', { from: address, to, amount });
      // checked here like a hardware wallet: what is shown and signed comes from
      // the transaction itself, never from the node's own description of it
      let c;
      try { c = await BTQVerify.check(p, { to, amountSats }, pubkey, info.hrp, Number($('height').textContent) || undefined); }
      catch (e) { throw new Error(L('Перевод не прошёл проверку кошелька, подпись отменена: ') + L(e.message)); }
      pending = { tx: p.tx, sighashes: c.sighashes };
      $('summary').textContent = L('Получатель: ') + c.to + L('\nСумма: ') + BTQVerify.fmt(c.amount) + L(' BQN\nКомиссия: ') + BTQVerify.fmt(c.fee) + ' BQN'
        + (c.change > 0n ? L('\nСдача на ваш адрес: ') + BTQVerify.fmt(c.change) + ' BQN' : '') + L('\n✓ Проверено кошельком');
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
      msg('sendMsg', L('Отправлено. Номер перевода:\n') + r.txid, 'ok');
      show('confirm', false); pending = null; $('amount').value = '';
      await refresh();
    } catch (e) { msg('sendMsg', e.message, 'bad'); }
    $('sign').disabled = false;
  };
  $('showSeed').onclick = async () => {
    const pw = prompt(L('Введите пароль кошелька, чтобы показать ключ восстановления. Убедитесь, что экран никто не видит.'));
    if (pw === null) return;
    try { if (await openVault(pw) !== getSeed()) throw new Error(L('Неверный пароль')); }
    catch (e) { msg('sendMsg', e.message, 'bad'); return; }
    showBackup(getSeed()).catch((e) => alert(e.message));
    backupThen = null; screen('backup'); window.scrollTo(0, 0);
  };
  function forgetWallet() {
    if (!confirm(L('Удалить кошелёк с этого устройства? Без записанных 24 слов монеты будут потеряны.'))) return;
    if (prompt(L('Напишите УДАЛИТЬ для подтверждения')) !== L('УДАЛИТЬ')) return;
    localStorage.removeItem(storeKey()); localStorage.removeItem(vaultKey());
    location.reload();
  }
  $('forget').onclick = forgetWallet;
  $('unlockForget').onclick = forgetWallet;
  // ---- Moving BQN from old Bitcoin addresses (secp256k1 in WebAssembly) ----
  const sha256 = async (b) => new Uint8Array(await crypto.subtle.digest('SHA-256', b));
  const cat = (...a) => { const o = new Uint8Array(a.reduce((n, x) => n + x.length, 0)); let i = 0; for (const x of a) { o.set(x, i); i += x.length; } return o; };
  async function hmac512(key, data) {
    const k = await crypto.subtle.importKey('raw', key, { name: 'HMAC', hash: 'SHA-512' }, false, ['sign']);
    return new Uint8Array(await crypto.subtle.sign('HMAC', k, data));
  }
  const B58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
  async function b58check(s) {
    let n = 0n;
    for (const c of s) { const i = B58.indexOf(c); if (i < 0) return null; n = n * 58n + BigInt(i); }
    let h = n.toString(16); if (h.length % 2) h = '0' + h;
    const raw = cat(new Uint8Array(s.length - s.replace(/^1+/, '').length), h === '00' ? new Uint8Array(0) : unhex(h));
    if (raw.length < 5) return null;
    const body = raw.slice(0, -4), chk = (await sha256(await sha256(body))).slice(0, 4);
    if (chk.some((x, i) => x !== raw[raw.length - 4 + i])) throw new Error(L('Ключ WIF повреждён: не сходится контрольная сумма'));
    return body;
  }
  function secpSet(ptr, bytes) { mem().set(bytes, ptr); }
  function secpOut() { return mem().slice(ml.secp_out_ptr(), ml.secp_out_ptr() + ml.secp_out_len()); }
  function pubOf(priv, compressed) {
    secpSet(ml.secp_key_ptr(), priv);
    const ok = ml.secp_pubkey(compressed ? 1 : 0);
    const out = secpOut(); ml.secp_wipe();
    if (!ok) throw new Error('secp256k1');
    return out;
  }
  async function bip32Child(k, c, index) {
    const hard = index >= 0x80000000;
    const ser = new Uint8Array([index >>> 24, (index >>> 16) & 255, (index >>> 8) & 255, index & 255]);
    const data = hard ? cat(new Uint8Array([0]), k, ser) : cat(pubOf(k, true), ser);
    const I = await hmac512(c, data);
    secpSet(ml.secp_key_ptr(), k); secpSet(ml.secp_msg_ptr(), I.slice(0, 32));
    if (!ml.secp_tweak_add()) throw new Error('BIP32');
    const child = mem().slice(ml.secp_key_ptr(), ml.secp_key_ptr() + 32); ml.secp_wipe();
    return [child, I.slice(32)];
  }
  // Keys to look at: [{priv, compressed, types}] from a WIF key or a BIP39 seed phrase.
  async function legacyKeys(text, pass) {
    const t = text.trim();
    const test = info.chain !== 'main';
    if (/^[1-9A-HJ-NP-Za-km-z]{50,53}$/.test(t)) {
      const b = await b58check(t);
      if (!b || (b[0] !== 0x80 && b[0] !== 0xef)) throw new Error(L('Не похоже ни на ключ WIF, ни на сид-фразу из 12–24 слов'));
      if ((b[0] === 0xef) !== test) throw new Error(L('Это ключ другой сети'));
      const compressed = b.length === 34 && b[33] === 1;
      if (b.length !== 33 && !compressed) throw new Error(L('Не похоже ни на ключ WIF, ни на сид-фразу из 12–24 слов'));
      return [{ priv: b.slice(1, 33), compressed, types: compressed ? ['p2pkh', 'p2wpkh', 'p2sh-p2wpkh', 'p2tr'] : ['p2pkh'] }];
    }
    const words = t.normalize('NFKD').toLowerCase().split(/\s+/);
    if (![12, 15, 18, 21, 24].includes(words.length)) throw new Error(L('Не похоже ни на ключ WIF, ни на сид-фразу из 12–24 слов'));
    let bits = '';
    for (const w of words) { const i = WORDS.indexOf(w); if (i < 0) throw new Error(L('Неизвестное слово: ') + w); bits += i.toString(2).padStart(11, '0'); }
    const ent = bits.length * 32 / 33, entropy = new Uint8Array(ent / 8);
    for (let i = 0; i < entropy.length; i++) entropy[i] = parseInt(bits.slice(i * 8, i * 8 + 8), 2);
    const cs = (await sha256(entropy))[0].toString(2).padStart(8, '0').slice(0, bits.length - ent);
    if (cs !== bits.slice(ent)) throw new Error(L('В сид-фразе ошибка: не сходится контрольная сумма'));
    const pw = await crypto.subtle.importKey('raw', new TextEncoder().encode(words.join(' ')), 'PBKDF2', false, ['deriveBits']);
    const seed = new Uint8Array(await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-512', iterations: 2048,
      salt: new TextEncoder().encode('mnemonic' + (pass || '').normalize('NFKD')) }, pw, 512));
    const I = await hmac512(new TextEncoder().encode('Bitcoin seed'), seed);
    const H = 0x80000000, coin = test ? 1 : 0, GAP = 20, keys = [];
    for (const [purpose, type] of [[44, 'p2pkh'], [49, 'p2sh-p2wpkh'], [84, 'p2wpkh'], [86, 'p2tr']]) {
      let [k, c] = [I.slice(0, 32), I.slice(32)];
      for (const i of [purpose + H, coin + H, 0 + H]) [k, c] = await bip32Child(k, c, i);
      for (const chain of [0, 1]) {
        const [ck, cc] = await bip32Child(k, c, chain);
        for (let i = 0; i < GAP; i++) keys.push({ priv: (await bip32Child(ck, cc, i))[0], compressed: true, types: [type] });
      }
    }
    return keys;
  }
  let legacy = null;  // {inputs, keys by address, prep}
  function legacyReset() {
    if (legacy) for (const k of legacy.keys.values()) k.priv.fill(0);
    legacy = null; show('legacyConfirm', false);
  }
  $('legacyScan').onclick = async () => {
    legacyReset(); msg('legacyMsg', ''); msg('legacyResult', L('Вычисляю ключи…'));
    $('legacyScan').disabled = true;
    try {
      const list = await legacyKeys($('legacyKey').value, $('legacyPass').value);
      const pubs = list.map((k) => hex(pubOf(k.priv, k.compressed)));
      const a = await api('legacy/addresses', { pubkeys: pubs });
      const keys = new Map();
      list.forEach((k, i) => { for (const t of k.types) { const ad = a.addresses[i][t]; if (ad) keys.set(ad, { priv: k.priv, pubkey: pubs[i], type: t, taptweak: a.addresses[i].taptweak }); } });
      msg('legacyResult', L('Ищу монеты по всем адресам, это занимает около 2 минут…'));
      const scan = await api('legacy/scan', { addresses: [...keys.keys()] });
      const mature = scan.coins.filter((c) => c.mature);
      if (!scan.coins.length) { msg('legacyResult', L('На этих адресах BQN не найдено.')); for (const k of keys.values()) k.priv.fill(0); return; }
      const nAddr = new Set(scan.coins.map((c) => c.address)).size;
      let text = L('Найдено: ') + scan.spendable + L(' BQN на ') + nAddr + L(' адресах');
      if (scan.immature_sats > 0) text += '\n' + L('Ещё не созрело (награды майнинга): ') + scan.immature + ' BQN';
      const inputs = mature.map((c) => ({ txid: c.txid, vout: c.vout, pubkey: keys.get(c.address).pubkey, type: keys.get(c.address).type, address: c.address }));
      legacy = { keys, inputs };
      if (inputs.length) {
        const prep = await api('legacy/prepare', { to: address, inputs: inputs.map(({ address: _, ...x }) => x) });
        legacy.prep = prep;
        text += '\n\n' + L('Перенос: ') + prep.amount + L(' BQN, комиссия ') + prep.fee + ' BQN\n→ ' + shownAddress;
        show('legacyConfirm', true);
      }
      msg('legacyResult', text);
    } catch (e) { legacyReset(); msg('legacyResult', ''); msg('legacyMsg', e.message, 'bad'); }
    $('legacyScan').disabled = false;
  };
  $('legacyCancel').onclick = () => { legacyReset(); msg('legacyResult', ''); };
  $('legacyMove').onclick = async () => {
    if (!legacy || !legacy.prep) return;
    $('legacyMove').disabled = true;
    try {
      const sigs = legacy.prep.sighashes.map((h, i) => {
        const k = legacy.keys.get(legacy.inputs[i].address);
        secpSet(ml.secp_key_ptr(), k.priv); secpSet(ml.secp_msg_ptr(), unhex(h.sighash));
        let ok;
        if (h.scheme === 'schnorr') {
          secpSet(ml.secp_out_ptr(), unhex(k.taptweak)); secpSet(ml.secp_aux_ptr(), crypto.getRandomValues(new Uint8Array(32)));
          ok = ml.secp_schnorr_sign_tweaked();
        } else ok = ml.secp_ecdsa_sign();
        const sig = secpOut(); ml.secp_wipe();
        if (!ok) throw new Error(L('Подпись не удалась'));
        return hex(sig) + h.hashtype.toString(16).padStart(2, '0');
      });
      const r = await api('legacy/send', { tx: legacy.prep.tx, inputs: legacy.inputs.map(({ address: _, ...x }) => x), signatures: sigs });
      legacyReset(); $('legacyKey').value = ''; $('legacyPass').value = ''; msg('legacyResult', '');
      msg('legacyMsg', L('Перенесено. Номер перевода:\n') + r.txid, 'ok');
      await refresh();
    } catch (e) { msg('legacyMsg', e.message, 'bad'); }
    $('legacyMove').disabled = false;
  };

  setInterval(() => { if (address && document.visibilityState === 'visible') refresh(); }, 30000);
  start();
})();
