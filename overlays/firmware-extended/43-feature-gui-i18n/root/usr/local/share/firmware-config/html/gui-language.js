/* "Touchscreen Language Files" card on the firmware-config page: the user picks two files on their computer
 * (<code>.json and exception_<code>.json), the browser joins them into one bundle and sends it to the printer (api/upload/gui-language).
 * The printer validates the files, saves them and selects the language. Text is inserted only via textContent. */
(function () {
    'use strict';
    function T(k) { var a = [].slice.call(arguments, 1); return window.fcT ? window.fcT.apply(null, arguments) : String(k).replace(/\{(\d+)\}/g, function (m, i) { return a[i] !== undefined ? a[i] : m; }); }
    var RE = /^(exception_)?([a-z]{2}-[A-Z]{2})\.json$/;
    /* translates printer output line by line (templates from the page catalog); unchanged without i18n.js */
    function LT(t) { return window.ttLog ? window.ttLog(t) : t; }
    function el(tag, text, cls) { var e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; }
    function build() {
        var anchor = document.getElementById('upgrade-card'); if (!anchor) return;
        var card = el('div', '', 'card'); card.id = 'gui-language-card';
        card.appendChild(el('div', 'Touchscreen Language Files', 'card-title'));
        var d = el('div', 'Add your own touchscreen language from this computer: select both files, e.g. cs-CZ.json and exception_cs-CZ.json (UI texts and error messages). The printer checks them against the stock files, saves them, and shows the language on the touchscreen in place of English.');
        d.style.cssText = 'color:#888;font-size:13px;margin:8px 0 12px';
        var inp = el('input'); inp.type = 'file'; inp.multiple = true; inp.accept = '.json,application/json'; inp.style.display = 'none';
        /* the browser draws its own file field in the browser's language, so the visible button and the label are ours */
        var pickBtn = el('button', T('Choose files'), 'btn btn-secondary'); pickBtn.style.marginRight = '12px';
        var pickLbl = el('span', T('No files selected')); pickLbl.style.cssText = 'color:#888;font-size:13px;margin-right:12px';
        pickBtn.onclick = function () { inp.click(); };
        var btn = el('button', 'Upload language', 'btn btn-primary'); btn.disabled = true;
        var log = el('pre'); log.style.cssText = 'margin-top:12px;white-space:pre-wrap;font-size:12px;color:#ccc;display:none';
        card.appendChild(d); card.appendChild(inp); card.appendChild(pickBtn); card.appendChild(pickLbl); card.appendChild(btn); card.appendChild(log);
        /* Result: status (language, source, mounted files and fonts) and the touchscreen preview (Remote Screen). */
        var sh = el('div', 'Result on the printer', 'card-title'); sh.style.marginTop = '16px';
        var st = el('pre', T('Loading status...')); st.style.cssText = 'margin-top:8px;white-space:pre-wrap;font-size:12px;color:#ccc;background:#262626;padding:10px;border-radius:6px';
        var rb = el('button', 'Refresh status', 'btn btn-secondary'); rb.style.marginRight = '8px';
        var pb = el('button', 'Show touchscreen preview', 'btn btn-secondary');
        var pv = el('div'); pv.style.cssText = 'display:none;margin-top:12px';
        var img = el('img'); img.alt = 'Touchscreen preview'; img.style.cssText = 'max-width:100%;border:1px solid #555;border-radius:6px;background:#000';
        var hint = el('div', 'Needs the Remote Screen setting (Web > Remote Screen: Enabled). In the wizard, select English on the touchscreen to see the translated language.');
        hint.style.cssText = 'color:#888;font-size:12px;margin-top:6px';
        var lnk = el('a', 'Open full remote screen (with touch)'); lnk.href = '/screen/'; lnk.target = '_blank'; lnk.rel = 'noopener'; lnk.style.cssText = 'display:inline-block;margin-top:6px;font-size:12px';
        pv.appendChild(img); pv.appendChild(hint); pv.appendChild(lnk);
        var list = el('div'); list.style.cssText = 'margin-top:14px';
        card.appendChild(list); card.appendChild(sh); card.appendChild(st); card.appendChild(rb); card.appendChild(pb); card.appendChild(pv);
        function authH() { var h = {}; if (typeof getJWT === 'function') { var t = getJWT(); if (t) h.Authorization = 'Bearer ' + t; } return h; }
        function status() {
            st.textContent = T('Loading status...');
            fetch('api/action/gui-language-status', { method: 'POST', headers: authH() }).then(function (r) { return r.text(); })
                .then(function (t) { st.textContent = LT(t.replace(/^=== .* ===\n+/, '').trim()) || T('No data'); uploaded(t); })
                .catch(function (e) { st.textContent = T('Status unavailable: {0}', e.message || e); });
        }
        /* Uploaded languages with an Enable and a Delete button each (the list comes from the status output). */
        function uploaded(t) {
            var part = (t.split('Uploaded languages:')[1] || '').split('\n\n')[0], items = [];
            part.split('\n').forEach(function (l) { var m = /^\s+([a-z]{2}-[A-Z]{2})\s+(.*)$/.exec(l); if (m) items.push({ code: m[1], name: m[2] }); });
            list.textContent = '';
            if (!items.length) return;
            list.appendChild(el('div', T('Uploaded languages'), 'card-title'));
            var active = (/Selected touchscreen language: (\S+)/.exec(t) || [])[1];
            items.forEach(function (x) {
                var row = el('div'); row.style.cssText = 'display:flex;justify-content:space-between;align-items:center;gap:12px;margin-top:6px';
                var b = el('button', T('Delete'), 'btn btn-secondary'); b.onclick = function () { remove(x.code, b); };
                var label = el('span', x.name + ' (' + x.code + ')'); label.style.marginRight = 'auto';
                row.appendChild(label);
                if (x.code === active) { var on = el('span', T('Enabled')); on.style.color = '#4fc3f7'; row.appendChild(on); }
                else { var s = el('button', T('Enable'), 'btn btn-primary'); s.onclick = function () { enable(x.code, s); }; row.appendChild(s); }
                row.appendChild(b); list.appendChild(row);
            });
        }
        function enable(code, s) {
            if (!confirm(T('Enable language {0} and restart the touchscreen UI?', code))) return;
            s.disabled = true; show(T('Restarting the touchscreen UI...'), false);
            var fd = new FormData(); fd.append('file', new Blob([JSON.stringify({ code: code })], { type: 'application/json' }), 'select.json');
            fetch('api/upload/gui-language-select', { method: 'POST', body: fd, headers: authH() })
                .then(function (r) { return r.text(); }).then(function (t) { show(t, /ERROR/.test(t)); if (!/ERROR/.test(t)) waitAndRefresh(code); else status(); })
                .catch(function (e) { show(String(e.message || e), true); s.disabled = false; });
        }
        function remove(code, b) {
            if (!confirm(T('Delete language {0} from the printer? If it is selected, the touchscreen goes back to the stock languages and restarts.', code))) return;
            b.disabled = true;
            var fd = new FormData(); fd.append('file', new Blob([JSON.stringify({ code: code })], { type: 'application/json' }), 'delete.json');
            fetch('api/upload/gui-language-delete', { method: 'POST', body: fd, headers: authH() })
                .then(function (r) { return r.text(); }).then(function (t) { show(t, /ERROR/.test(t)); status(); })
                .catch(function (e) { show(String(e.message || e), true); b.disabled = false; });
        }
        var timer = null;
        function frame() { img.src = '/screen/snapshot?t=' + Date.now(); }
        pb.onclick = function () {
            if (timer) { clearInterval(timer); timer = null; pv.style.display = 'none'; pb.textContent = T('Show touchscreen preview'); return; }
            pv.style.display = 'block'; pb.textContent = T('Hide touchscreen preview'); frame(); timer = setInterval(frame, 2000);
        };
        rb.onclick = status; status(); window.guiLanguageStatus = status;
        /* After upload the touchscreen UI restarts: wait until the printer confirms the new language, then until the preview works again,
         * and only then refresh the status and show the preview. Timeouts, so we never wait forever. */
        var prog = el('div'); prog.style.cssText = 'margin-top:10px;font-size:13px;color:#4fc3f7;display:none';
        card.insertBefore(prog, sh);
        function say(t, bad) { prog.style.display = t ? 'block' : 'none'; prog.style.color = bad ? '#e57373' : '#4fc3f7'; prog.textContent = t; }
        function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
        async function waitAndRefresh(code) {
            var t0 = Date.now(), ok = false;
            say(T('Waiting for the printer to apply {0}...', code));
            while (Date.now() - t0 < 60000) {
                try {
                    var r = await fetch('api/action/gui-language-status', { method: 'POST', headers: authH() });
                    var t = await r.text(); st.textContent = LT(t.replace(/^=== .* ===\n+/, '').trim());
                    if (t.indexOf('Selected touchscreen language: ' + code) !== -1 && /UI yes, errors yes/.test(t)) { ok = true; break; }
                } catch (e) {}
                await sleep(2000);
            }
            if (!ok) { say(T('The printer did not confirm {0} within 60 s. Check the status below.', code), true); return; }
            say(T('Language applied. Waiting for the touchscreen to come back...'));
            var up = false; t0 = Date.now();
            while (Date.now() - t0 < 45000) {
                try { var s = await fetch('/screen/snapshot?t=' + Date.now(), { headers: authH(), cache: 'no-store' }); if (s.ok) { up = true; break; } } catch (e) {}
                await sleep(2000);
            }
            status();
            if (!up) { say(T('{0} is applied, but the touchscreen preview is not available (enable Remote Screen to see it).', code), false); return; }
            if (!timer) pb.onclick();
            say(T('Done: {0} is applied. On the touchscreen select English to see it.', code));
        }
        anchor.parentNode.insertBefore(card, anchor);
        function show(t, bad) { log.style.display = 'block'; log.style.color = bad ? '#e57373' : '#ccc'; log.textContent = LT(t); }
        function pick() {
            var by = {};
            Array.prototype.forEach.call(inp.files, function (f) { var m = RE.exec(f.name); if (m) { (by[m[2]] = by[m[2]] || {})[m[1] ? 'err' : 'ui'] = f; } });
            var codes = Object.keys(by).filter(function (c) { return by[c].ui && by[c].err; });
            return codes.length === 1 && Object.keys(by).length === 1 ? { code: codes[0], ui: by[codes[0]].ui, err: by[codes[0]].err } : null;
        }
        inp.onchange = function () {
            var p = pick(); btn.disabled = !p;
            pickLbl.textContent = inp.files.length ? Array.prototype.map.call(inp.files, function (x) { return x.name; }).join(', ') : T('No files selected');
            if (!inp.files.length) log.style.display = 'none';
            else if (!p) show(T('Select exactly two files with the same language code: <code>.json and exception_<code>.json (e.g. cs-CZ).'), true);
            else show(T('Ready: {0}', p.code), false);
        };
        function readJson(f) { return new Promise(function (ok, no) { var r = new FileReader(); r.onload = function () { try { ok(JSON.parse(r.result)); } catch (e) { no(new Error(f.name + ': invalid JSON')); } }; r.onerror = function () { no(new Error(f.name + ': cannot read')); }; r.readAsText(f); }); }
        btn.onclick = function () {
            var p = pick(); if (!p) return;
            if (!confirm(T('Upload language {0} and restart the touchscreen UI?', p.code))) return;
            btn.disabled = true; show(T('Uploading...'), false);
            Promise.all([readJson(p.ui), readJson(p.err)]).then(function (j) {
                var fd = new FormData();
                fd.append('file', new Blob([JSON.stringify({ code: p.code, ui: j[0], err: j[1] })], { type: 'application/json' }), 'bundle.json');
                var h = {}; if (typeof getJWT === 'function') { var t = getJWT(); if (t) h.Authorization = 'Bearer ' + t; }
                return fetch('api/upload/gui-language', { method: 'POST', body: fd, headers: h });
            }).then(function (r) { return r.text().then(function (t) { show(t || ('HTTP ' + r.status), !r.ok || /ERROR/.test(t)); if (/^IMPORTED /m.test(t)) waitAndRefresh(p.code); }); })
              .catch(function (e) { show(String(e.message || e), true); })
              .then(function () { btn.disabled = !pick(); });
        };
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build); else build();
})();
