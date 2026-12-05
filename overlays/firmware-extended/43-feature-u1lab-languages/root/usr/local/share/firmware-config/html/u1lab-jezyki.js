// U1LAB · Snapmaker U1 screen languages from a USB stick · (c) 2026 U1LAB
// U1LAB: the “Touchscreen Language” card on /firmware-config/. Uses functions of the paxx page.
(() => {
    const LIMIT = 2;
    const WARN = 'The printer reboots to apply the change. Do not do this during a print: the reboot stops it.';
    let state = null, open = false, retry = null, watching = false;

    const ADDED = 'u1lab-added';          // just added languages: show a hint on what to do next after reload
    const justAdded = () => (sessionStorage.getItem(ADDED) || '').split(',').filter(Boolean);
    if (justAdded().length) open = true;

    const el = (tag, css, text) => {
        const e = document.createElement(tag);
        if (css) e.style.cssText = css;
        if (text !== undefined) e.textContent = text;
        return e;
    };
    const button = (text, cls, onclick) => { const b = el('button', '', text); b.className = 'btn ' + cls; b.onclick = onclick; return b; };

    const card = el('div');
    card.className = 'card';
    card.id = 'u1lab-card';
    card.style.display = 'none';          // no empty bar before the data arrives (load() shows the card)
    $('quick-actions-card').after(card);

    function label(code) {
        const hit = [...state.added, ...state.factory].find(x => x[0] === code);
        return hit ? hit[1] : code;
    }

    // After a successful action the printer restarts: wait for a new boot id and reload the page.
    async function reloadAfterReboot(oldBoot) {
        if (watching) return;
        watching = true;
        const note = () => setMessage('Restarting the printer… the page reloads automatically. Please wait.', 'var(--warning)');
        note();
        for (const end = Date.now() + 10 * 60000; Date.now() < end;) {
            await new Promise(r => setTimeout(r, 5000));
            try {
                const resp = await fetch('api/status', { headers: getAuthHeaders(), cache: 'no-store', signal: AbortSignal.timeout(8000) });
                if (!resp.ok) continue;
                if (JSON.parse((await resp.json()).u1lab_languages.items[0].value).boot !== oldBoot) return location.reload();
            } catch (e) { /* printer still booting */ }
        }
        watching = false;
        setMessage('The printer has not come back yet. Reload the page manually.', 'var(--error)');
    }

    function afterOperation(oldBoot) {
        const log = $('action-log').textContent;
        if (/SUCCESS:|>> Rebooting/.test(log) && !/ERROR:/.test(log)) reloadAfterReboot(oldBoot);
    }

    const LOCKS = {
        printing: 'A print is in progress. Language changes are locked until it finishes.',
        unknown: 'The printer state cannot be checked. Language changes are locked.'
    };
    const open_ = () => state.ready && !state.busy;     // changes allowed: screen is up and nothing is printing

    function refuse(title, text) {
        showActionModal(title, 'Not changed'); $('action-log').classList.add('visible');
        appendLog(`ERROR: ${text}`); setMessage('Not changed', 'var(--error)'); enableCloseButton();
    }

    // The page state may be stale (a print started after opening): check right before asking.
    async function change(op, code) {
        await load();
        if (state.busy) return refuse('Touchscreen Language', LOCKS[state.busy]);
        sessionStorage.removeItem(ADDED);
        const title = op === 'remove-all' ? 'Remove all added languages' : op === 'retry' ? 'Try added languages again' : (op === 'use' ? 'Use ' : 'Remove ') + label(code);
        const gone = op === 'remove' ? code === state.current : op === 'remove-all' && state.added.some(x => x[0] === state.current);
        const extra = gone ? '\n\nThe screen goes back to English.' : '';
        const ask = op === 'remove-all'
            ? `Are you sure you want to remove all added languages (${state.added.map(x => x[1]).join(', ')})? Factory languages stay.`
            : op === 'retry'
            ? 'Turn the added languages on again?\n\nIf the screen fails again, they will be turned off automatically.'
            : op === 'use'
            ? `Are you sure you want to change the touchscreen language to ${label(code)}?`
            : `Are you sure you want to remove ${label(code)}?`;
        showConfirmModal(title, `${ask}\n\n${WARN}${extra}`, async () => {
            showActionModal(title, 'Applying changes...');
            $('action-log').classList.add('visible');
            const boot = state.boot;
            try {
                await streamResponse(await apiFetch(`api/settings/u1lab-language/${op}`, {
                    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(code ? { KOD: code } : {})
                }));
            } catch (e) {
                if (!$('action-log').textContent.includes('>> Rebooting')) { appendLog(`\nERROR: ${e.message}`); setMessage('Failed', 'var(--error)'); }
                enableCloseButton();
            }
            afterOperation(boot);
        });
    }

    // Language codes from a language file; error if it is not a language file (e.g. firmware).
    async function codesIn(file) {
        const bad = new Error('Wrong or damaged language file.');
        if (file.size > 9 << 20) throw bad;
        const data = new Uint8Array(await file.arrayBuffer());
        const text = (a, b) => new TextDecoder('latin1').decode(data.subarray(a, b));
        const at = text(0, 4096).indexOf('U1LANG1\n');
        if (at < 0) throw bad;
        const head = /^([0-9]{8}) [0-9a-f]{64}\n/.exec(text(at + 8, at + 82));
        if (!head) throw bad;
        const packed = data.subarray(at + 82, at + 82 + Number(head[1]));
        const tar = new Uint8Array(await new Response(new Blob([packed]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()
            .catch(() => { throw bad; }));     // damaged data: no raw browser error
        for (let p = 0; p + 512 <= tar.length;) {
            const field = (a, n) => new TextDecoder().decode(tar.subarray(p + a, p + a + n)).replace(/\0.*$/s, '').trim();
            const name = field(0, 100), size = parseInt(field(124, 12), 8) || 0;
            if (name === 'manifest.json') return JSON.parse(new TextDecoder().decode(tar.subarray(p + 512, p + 512 + size))).languages.map(x => x.code);
            p += 512 + Math.ceil(size / 512) * 512;
        }
        throw bad;
    }

    async function add(file) {
        const title = 'Add language';
        let codes;
        await load();
        if (state.busy) return refuse(title, LOCKS[state.busy]);
        try {
            const have = state.added.map(x => x[0]);
            codes = await codesIn(file);
            const total = new Set([...have, ...codes]).size;
            if (total > LIMIT) throw new Error(`Only ${LIMIT} added languages are allowed. Remove one first.`);
        } catch (e) {
            showActionModal(title, 'Not added'); $('action-log').classList.add('visible');
            appendLog(`ERROR: ${e.message}`); setMessage('Not added', 'var(--error)'); enableCloseButton();
            return;
        }
        showConfirmModal(title, `Add "${file.name}"?\n\n${WARN}`, async () => {
            showActionModal(title, 'Installing language...');
            $('action-log').classList.add('visible');
            const form = new FormData();
            form.append('file', file);
            const boot = state.boot;
            try { await streamResponse(await apiFetch('api/upgrade/upload', { method: 'POST', body: form })); }
            catch (e) {
                if (!$('action-log').textContent.includes('SUCCESS:')) { appendLog(`\nERROR: ${e.message}`); setMessage('Failed', 'var(--error)'); }
                enableCloseButton();
            }
            if ($('action-log').textContent.includes('SUCCESS:') && !$('action-log').textContent.includes('ERROR:')) {
                sessionStorage.setItem(ADDED, codes.join(','));
                appendLog('\nLanguage added. After the page reloads you can change the screen language.\n');
            }
            afterOperation(boot);
        });
    }

    // List row: a click sets the language; added ones also have “✕” to remove.
    function row(code, name, added) {
        const used = code === state.current;
        const off = added && state.failed;    // after a failure added ones are disabled: cannot be selected, can be removed
        const r = el('div', 'display:flex;align-items:center;gap:8px;padding:3px 10px;border-radius:4px;font-size:14px;line-height:22px;'
            + (used ? 'font-weight:700;color:var(--success);' : `color:${added ? 'var(--accent)' : 'var(--text)'};cursor:pointer;`));
        if (off) r.style.cssText += 'color:var(--muted);cursor:default;';
        r.dataset.code = code;
        r.append(el('span', (added ? '' : 'flex:1;') + (off ? 'opacity:.45' : ''), (used ? '✓ ' : '') + name));   // for added ones ✕ right after the name
        if (off) r.title = 'Turned off after an error';
        if (!used && !off && open_()) {
            r.onmouseenter = () => r.style.background = 'var(--hover)';
            r.onmouseleave = () => r.style.background = '';
            r.onclick = () => change('use', code);
        }
        if (!used && !open_()) r.style.cssText += 'opacity:.45;cursor:default;';
        if (added && open_()) {
            const x = el('button', 'background:none;border:none;color:var(--warning);cursor:pointer;font-size:14px;padding:0 4px;white-space:nowrap;margin-left:12px', '← ✕');
            x.title = `Remove ${name}`;
            x.onclick = e => { e.stopPropagation(); change('remove', code); };
            r.append(x);
        }
        return r;
    }

    function render() {
        const header = el('div', 'display:flex;justify-content:space-between;align-items:center;cursor:pointer');
        header.id = 'u1lab-header';
        const title = el('span', '', 'Touchscreen Language'); title.className = 'card-title';
        const now = el('span', 'display:flex;gap:10px;align-items:center');
        now.append(el('b', 'color:var(--success);font-size:18px;font-weight:800', label(state.current)), el('span', 'color:var(--muted)', open ? '▲' : '▼'));
        header.append(title, now);
        header.onclick = () => { open = !open; render(); };
        card.replaceChildren(header);
        if (!state.ready) card.append(el('div', 'margin-top:8px;font-size:13px;color:var(--warning)', 'The printer screen is starting. Buttons unlock in a moment.'));
        if (state.failed) {
            const warn = el('div', 'margin-top:8px;padding:8px 10px;border:1px solid var(--error);border-radius:6px;font-size:13px;color:var(--error)');
            warn.id = 'u1lab-failed';
            warn.append(el('b', 'display:block', '⚠ Added languages are turned off after an error.'),
                el('span', 'display:block', 'The screen did not start correctly, so only factory languages work.'));
            if (open_()) {
                const again = button('Try again', 'btn-warning', () => change('retry'));
                again.id = 'u1lab-retry';
                again.style.cssText = 'margin-top:6px;padding:5px 12px;font-size:12px';
                warn.append(again);
            }
            card.append(warn);
        }
        if (state.busy) {
            const lock = el('div', 'margin-top:8px;padding:8px 10px;border:1px solid var(--warning);border-radius:6px;font-size:13px;font-weight:600;color:var(--warning)', `🔒 ${LOCKS[state.busy]}`);
            lock.id = 'u1lab-locked';
            card.append(lock);
        }
        if (justAdded().includes(state.current)) sessionStorage.removeItem(ADDED);     // already selected (screen or page): hint disappears
        const fresh = state.failed ? [] : justAdded().filter(c => state.added.some(x => x[0] === c));
        if (fresh.length) card.append(el('div', 'margin-top:8px;font-size:14px;font-weight:600;color:var(--success)',
            `✓ ${fresh.map(label).join(', ')} added. To switch to it, pick it on the touchscreen (no restart) or click it in the list here (the printer restarts).`));
        if (!open) return;

        const list = el('div', 'margin-top:10px;background:var(--item);border-radius:6px;padding:6px;display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:2px');
        state.added.forEach(([c, n]) => list.append(row(c, n, true)));
        state.factory.forEach(([c, n]) => list.append(row(c, n, false)));

        const foot = el('div', 'display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin-top:8px;font-size:12px;color:var(--muted)');
        foot.append(el('span', 'color:var(--success);font-weight:700', '✓ current'), el('span', 'color:var(--accent)', `● added ${state.added.length}/${LIMIT}`), el('span', 'color:var(--text)', '● factory'));
        if (open_() && state.added.length) foot.append(el('span', 'color:var(--warning)', '← ✕ remove added language'));
        foot.append(el('span', 'flex:1'));
        if (!open_()) {
            /* no adding while the screen is starting or a print is running */
        } else if (state.added.length < LIMIT) {
            const input = el('input', 'display:none');
            input.type = 'file'; input.accept = '.bin'; input.id = 'u1lab-file';
            input.onchange = () => { if (input.files[0]) add(input.files[0]); input.value = ''; };
            const b = button('+ Add language file', 'btn-warning', () => input.click());
            b.style.cssText = 'padding:5px 12px;font-size:12px';
            foot.append(b, input);
        } else {
            foot.append(el('span', '', 'Limit reached. Remove one to add another.'));
        }
        if (open_() && state.added.length) {
            const all = button('Remove all added languages', 'btn-secondary', () => change('remove-all'));
            all.id = 'u1lab-remove-all';
            all.style.cssText = 'padding:5px 12px;font-size:12px';
            foot.append(all);
        }
        card.append(list, foot);
    }

    async function load() {
        try {
            const status = await (await apiFetch('api/status')).json();
            state = JSON.parse(status.u1lab_languages.items[0].value);
            card.style.display = '';
            render();
            clearTimeout(retry);
            if (!open_()) retry = setTimeout(load, 5000);     // unlocks by itself after the screen starts or the print ends
        } catch (e) { card.style.display = 'none'; }
    }

    // Language changed on the printer screen: every 3 s read only the screen settings file (small, via Moonraker);
    // full refresh only when the language differs. No checks in a background tab or during a restart.
    async function followScreen() {
        if (!state || document.hidden || watching) return;
        try {
            const resp = await fetch('/server/files/config/gui_config.json', { headers: getAuthHeaders(), cache: 'no-store', signal: AbortSignal.timeout(2500) });
            if (!resp.ok) return;
            const now = /"language"\s*:\s*"([^"]*)"/.exec(await resp.text());
            if (now && now[1] !== state.current) await load();
        } catch (e) { /* printer not responding for now: retry in 3 s */ }
    }
    setInterval(followScreen, 3000);
    document.addEventListener('visibilitychange', () => { if (!document.hidden && !watching) load(); });

    const refresh = window.refreshAll;
    window.refreshAll = () => Promise.all([refresh(), load()]);
    load();
})();
