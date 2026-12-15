// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware

/* Translation of the web page. The English texts stay in the page code; this script replaces them using a catalog
 * "English text -> translation": i18n/index.json lists the languages, i18n/<code>.json holds one catalog each.
 * The choice is stored in localStorage: "auto", "en" or a language code.
 * Nothing goes through innerHTML: texts are set only with nodeValue/setAttribute. */
(function () {
    'use strict';
    var K_SEL = 'fc_lang';
    function ls(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
    function lsSet(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } }
    function own(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }

    function validCatalog(j) {
        if (!j || typeof j !== 'object' || Array.isArray(j)) return 'Not a JSON object';
        if (typeof j._name !== 'string' || !j._name.trim()) return 'Missing "_name" (language name)';
        var n = 0;
        for (var k in j) { if (own(j, k)) { if (typeof j[k] !== 'string') return 'Value of "' + k + '" is not text'; n++; } }
        return n > 1 ? '' : 'No translations';
    }

    /* Auto: the first browser language we have (exact code, then the language alone); none -> English */
    function pickAuto(codes, prefs) {
        var low = {}; codes.forEach(function (c) { low[c.toLowerCase()] = c; });
        for (var i = 0; i < prefs.length; i++) {
            var p = String(prefs[i]).toLowerCase();
            if (own(low, p)) return low[p];
            var base = p.split('-')[0];
            if (base === 'en') return 'en';
            for (var c in low) if (own(low, c) && c.split('-')[0] === base) return low[c];
        }
        return 'en';
    }
    var api = { validCatalog: validCatalog, pickAuto: pickAuto };
    if (typeof window === 'undefined') { module.exports = api; return; }

    var built = [];          // [{code,name}]
    var cat = null, busy = false, mo = null;
    /* fcT(key, arg0, arg1...): translates a template with {0},{1} (for texts built in JavaScript); without a catalog it returns the English text */
    window.fcT = function (key) {
        var args = Array.prototype.slice.call(arguments, 1), t = (cat && own(cat, key) && key !== '_name') ? cat[key] : key;
        return String(t).replace(/\{(\d+)\}/g, function (m, i) { return args[i] !== undefined ? args[i] : m; });
    };
    function tr(s) {
        if (!cat || !s) return s;
        if (own(cat, s) && s !== '_name') return cat[s];
        var t = s.trim();
        if (t && t !== s && own(cat, t) && t !== '_name') return s.replace(t, cat[t]);
        return s;
    }
    var ATTR = ['placeholder', 'title', 'aria-label'];
    function walk(n) {
        if (n.nodeType === 3) { var v = tr(n.nodeValue); if (v !== n.nodeValue) n.nodeValue = v; return; }
        if (n.nodeType !== 1 || n.tagName === 'SCRIPT' || n.tagName === 'STYLE' || n.tagName === 'PRE' || n.tagName === 'CODE' || n.hasAttribute('data-i18n-skip')) return;
        for (var i = 0; i < ATTR.length; i++) { var a = n.getAttribute(ATTR[i]); if (a) { var t = tr(a); if (t !== a) n.setAttribute(ATTR[i], t); } }
        for (var c = n.firstChild; c; c = c.nextSibling) walk(c);
    }
    function start() { mo.observe(document.documentElement, { childList: true, subtree: true, characterData: true }); }
    function initObserver() {
        mo = new MutationObserver(function (list) {
            if (!cat || busy) return; busy = true; mo.disconnect();
            try { list.forEach(function (m) { if (m.type === 'characterData') walk(m.target); else m.addedNodes.forEach(walk); }); } finally { start(); busy = false; }
        });
    }
    function allCodes() { return built.map(function (b) { return b.code; }); }
    /* Auto: first the language chosen for the printer touchscreen (gui_language) if we have a page catalog for it,
     * then the browser languages. The last known touchscreen language is kept in localStorage (start without waiting)
     * and refreshed in the background from api/settings; when it changes, the page reloads once. */
    var K_GUI = 'fc_gui_lang';
    function browserLangs() { return navigator.languages && navigator.languages.length ? Array.prototype.slice.call(navigator.languages) : [navigator.language || 'en']; }
    function resolve(sel) {
        if (sel === 'en') return 'en';
        if (sel && sel !== 'auto') return sel;
        var gui = ls(K_GUI), prefs = browserLangs();
        if (gui && gui !== 'stock' && /^[a-z]{2}-[A-Z]{2}$/.test(gui) && allCodes().indexOf(gui) !== -1) prefs.unshift(gui);
        return pickAuto(allCodes(), prefs);
    }
    function findGui(o) {
        if (o && typeof o === 'object') {
            if (o.id === 'gui_language' && typeof o.current === 'string') return o.current;
            for (var k in o) if (own(o, k)) { var r = findGui(o[k]); if (r) return r; }
        }
        return null;
    }
    function refreshGui(sel) {
        if (sel && sel !== 'auto') return;
        var h = {}; if (typeof getJWT === 'function') { var t = getJWT(); if (t) h.Authorization = 'Bearer ' + t; }
        fetch('api/settings', { headers: h }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
            var g = findGui(j); if (!g || g === ls(K_GUI)) return;
            var before = resolve('auto'); lsSet(K_GUI, g);
            if (resolve('auto') !== before) location.reload();
        }).catch(function () {});
    }
    function load(code, done) {
        if (code === 'en') { cat = null; return done(); }
        fetch('i18n/' + encodeURIComponent(code) + '.json', { cache: 'no-cache' })
            .then(function (r) { if (!r.ok) throw 0; return r.json(); })
            .then(function (j) { cat = validCatalog(j) ? null : j; done(); }).catch(function () { cat = null; done(); });
    }
    function opt(sel, value, text) { var o = document.createElement('option'); o.value = value; o.textContent = text; sel.appendChild(o); }
    function picker(cur) {
        var h = document.querySelector('h1') || document.body;
        var s = document.createElement('select'); s.setAttribute('data-i18n-skip', '1'); s.setAttribute('aria-label', 'Language');
        s.style.cssText = 'margin-left:12px;padding:6px 8px;border-radius:6px;background:#2d2d2d;color:#eee;border:1px solid #555;font-size:13px';
        /* Auto shows which language it really picks (touchscreen language, then browser, else English) */
        var ac = resolve('auto'), an = 'English';
        built.forEach(function (b) { if (b.code === ac) an = b.name; });
        opt(s, 'auto', 'Auto (' + an + ')'); opt(s, 'en', 'English');
        built.forEach(function (b) { opt(s, b.code, b.name); });
        s.value = cur; if (s.value !== cur) s.value = 'auto';
        s.onchange = function () {
            lsSet(K_SEL, s.value); location.reload();
        };
        h.appendChild(s);
    }
    function init() {
        var q = /[?&]lang=([A-Za-z0-9_-]+)/.exec(location.search); if (q) lsSet(K_SEL, q[1]);
        initObserver();
        fetch('i18n/index.json', { cache: 'no-cache' }).then(function (r) { return r.ok ? r.json() : { languages: [] }; })
            .catch(function () { return { languages: [] }; })
            .then(function (idx) {
                built = (idx.languages || []).filter(function (l) { return l && /^[A-Za-z0-9_-]+$/.test(l.code) && typeof l.name === 'string'; });
                var sel = ls(K_SEL) || 'auto';
                picker(sel);
                load(resolve(sel), function () { if (cat) walk(document.documentElement); start(); refreshGui(sel); });
            });
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
