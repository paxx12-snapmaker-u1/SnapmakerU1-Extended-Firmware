// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
// SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
//
// Ask AI: injected by nginx (sub_filter) into every HTML page the printer
// serves: Fluidd, Mainsail, firmware-config, notifications, ... It adds a
// button and a side panel (an iframe of /assistant/), and tells the panel
// which page the user is on when they send a message.
(function () {
  'use strict';
  if (window.top !== window) return;
  if (location.pathname.indexOf('/assistant') === 0 || location.pathname.indexOf('/screen') === 0) return;
  if (window.__askAI) return;

  var initialTitle = document.title || '';
  var ROOT_ID = 'ask-ai-root';

  function appName() {
    var p = location.pathname;
    if (p.indexOf('/firmware-config') === 0) return 'firmware-config';
    if (p.indexOf('/notifications') === 0) return 'notifications (pushraker)';
    if (p.indexOf('/filament') === 0) return 'filament';
    // The SPA renames the tab; the app-title meta from index.html stays.
    var meta = document.querySelector('meta[name="apple-mobile-web-app-title"],meta[name="application-name"]');
    var t = ((meta && meta.content) + ' ' + initialTitle + ' ' + document.title).toLowerCase();
    if (t.indexOf('mainsail') >= 0) return 'mainsail';
    if (t.indexOf('fluidd') >= 0) return 'fluidd';
    return p.split('/')[1] || 'web';
  }

  function visible(el) {
    if (!el || !el.getClientRects().length) return false;
    var s = getComputedStyle(el);
    return s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0';
  }

  function clean(text, max) {
    text = (text || '').replace(/[ \t]+/g, ' ').replace(/\n\s*\n+/g, '\n').trim();
    return text.length > max ? text.slice(0, max) + ' …' : text;
  }

  function headings() {
    var sel = 'h1,h2,h3,.v-toolbar__title,.v-toolbar-title,.v-card__title,.v-card-title,' +
              '.v-tab--active,.v-tab--selected,.v-list-item--active,[aria-current="page"],legend';
    var seen = {}, out = [];
    document.querySelectorAll(sel).forEach(function (el) {
      if (out.length >= 15 || el.closest('#' + ROOT_ID) || !visible(el)) return;
      var t = clean(el.innerText, 80);
      if (t && !seen[t]) { seen[t] = 1; out.push(t); }
    });
    return out;
  }

  function dialog() {
    var sel = '.v-dialog--active,.v-overlay--active .v-card,[role="dialog"],dialog[open],.modal.show,.modal[open]';
    var found = Array.prototype.filter.call(document.querySelectorAll(sel), function (el) {
      return visible(el) && !el.closest('#' + ROOT_ID);
    });
    return found.length ? clean(found[found.length - 1].innerText, 800) : '';
  }

  function context() {
    var main = document.querySelector('main, .v-main, [role="main"]') || document.body;
    var sel = '';
    try { sel = String(window.getSelection() || ''); } catch (e) {}
    return {
      app: appName(),
      path: location.pathname,
      route: location.pathname + location.search + location.hash,
      url: location.href,
      title: document.title,
      headings: headings(),
      dialog: dialog(),
      selection: clean(sel, 2000),
      text: clean(main.innerText, 3000)
    };
  }

  var root, frame, button, handle, isOpen = false;
  var MIN_W = 360, DEFAULT_W = 440;

  // Panel width: dragged by the handle on its left edge or toggled by the
  // expand button; remembered for every page of this printer.
  function maxWidth() { return Math.max(MIN_W, window.innerWidth - 120); }
  function savedWidth() {
    var w = parseInt(localStorage.getItem('ask-ai-width') || '', 10);
    return w > 0 ? w : DEFAULT_W;
  }
  function narrow() { return window.innerWidth < 700; }
  function expandedWidth() { return Math.min(maxWidth(), Math.max(Math.round(window.innerWidth / 2), 900)); }
  function setWidth(w, save) {
    w = Math.round(Math.min(maxWidth(), Math.max(MIN_W, w)));
    if (save) localStorage.setItem('ask-ai-width', String(w));
    layout(w);
  }
  function layout(w) {
    if (!frame) return;
    var full = narrow();
    if (w === undefined) w = savedWidth();
    w = full ? window.innerWidth : Math.min(maxWidth(), Math.max(MIN_W, w));
    frame.style.width = w + 'px';
    frame.style.borderLeftWidth = full ? '0' : '1px';
    fitViewport();
    applyPin(w);
    handle.style.display = isOpen && !full ? 'block' : 'none';
    handle.style.right = (w - 4) + 'px';
    handle.setAttribute('aria-valuenow', String(w));
    handle.setAttribute('aria-valuemin', String(MIN_W));
    handle.setAttribute('aria-valuemax', String(maxWidth()));
  }
  // Phones: follow the visible part of the page, so the input stays above the on-screen
  // keyboard and below the browser's address bar.
  function fitViewport() {
    var vv = window.visualViewport;
    if (!frame || !vv) return;
    var full = Math.abs(vv.height - window.innerHeight) < 2 && vv.offsetTop < 1;
    frame.style.top = full ? '0' : Math.round(vv.offsetTop) + 'px';
    frame.style.height = full ? '100%' : Math.round(vv.height) + 'px';
  }
  // Pinned: the page shrinks to the space left of the panel instead of lying under it.
  // Pages such as Fluidd and Mainsail place their bars with position: fixed, which a
  // margin does not move: a transform makes the body their containing block, so they fit
  // the narrower body too. The panel itself hangs off <html>, outside the body.
  var pinStyle = null;
  function pinned() { return localStorage.getItem('ask-ai-pinned') === '1'; }
  function applyPin(w) {
    var on = isOpen && pinned() && !narrow();
    var h = document.documentElement;
    if (on && !h.classList.contains('ask-ai-pinned')) {
      // The page's own vertical scrollbar setting (Fluidd: always shown), so the body's
      // scrollbar looks the same as the page's did.
      var oy = getComputedStyle(h).overflowY;
      applyPin.overflowY = oy === 'scroll' ? 'scroll' : 'auto';
    }
    if (on) {
      if (!pinStyle) {
        pinStyle = document.createElement('style');
        pinStyle.id = 'ask-ai-pin';
        document.head.appendChild(pinStyle);
      }
      pinStyle.textContent = 'html.ask-ai-pinned{overflow:hidden!important}' +
        'html.ask-ai-pinned>body{transform:translateZ(0);width:calc(100% - ' + w + 'px)!important;' +
        'height:100vh!important;min-height:0!important;overflow-x:hidden!important;overflow-y:' + applyPin.overflowY +
        '!important;margin:0!important;box-sizing:border-box}';
    }
    h.classList.toggle('ask-ai-pinned', on);
    if (frame) frame.style.boxShadow = on || narrow() ? 'none' : '-6px 0 24px rgba(0,0,0,.35)';  // pinned: beside the page, not over it
    if (on !== applyPin.was) { applyPin.was = on; window.dispatchEvent(new Event('resize')); }  // charts and grids re-measure
  }
  function currentWidth() { return frame ? parseInt(frame.style.width, 10) : savedWidth(); }
  // What the panel's own expand button shows: the panel's window resizes when this changes.
  function state() {
    var w = currentWidth();
    return { expanded: w >= expandedWidth() - 8, width: w, narrow: narrow(), pinned: pinned() };
  }
  function buildSizer() {
    handle = css(document.createElement('div'), {
      position: 'fixed', top: '0', bottom: '0', width: '8px', cursor: 'ew-resize',
      zIndex: '2147483002', background: 'transparent', display: 'none', touchAction: 'none'
    });
    handle.tabIndex = 0;
    handle.setAttribute('role', 'separator');
    handle.setAttribute('aria-orientation', 'vertical');
    handle.setAttribute('aria-label', 'Resize Ask AI panel');
    handle.title = 'Drag to resize';
    var shield = null;
    handle.addEventListener('pointerdown', function (e) {
      e.preventDefault();
      handle.setPointerCapture(e.pointerId);
      // the iframe would swallow pointer events while dragging
      shield = css(document.createElement('div'), { position: 'fixed', inset: '0', zIndex: '2147483003', cursor: 'ew-resize' });
      root.appendChild(shield);
    });
    handle.addEventListener('pointermove', function (e) {
      if (shield) setWidth(window.innerWidth - e.clientX, false);
    });
    function end() {
      if (!shield) return;
      shield.remove(); shield = null;
      setWidth(currentWidth(), true);
    }
    handle.addEventListener('pointerup', end);
    handle.addEventListener('pointercancel', end);
    handle.addEventListener('keydown', function (e) {
      var step = e.shiftKey ? 100 : 20, w = currentWidth();
      if (e.key === 'ArrowLeft') { setWidth(w + step, true); e.preventDefault(); }
      if (e.key === 'ArrowRight') { setWidth(w - step, true); e.preventDefault(); }
    });
    root.appendChild(handle);
    window.addEventListener('resize', function () { layout(); });
    if (window.visualViewport) {
      window.visualViewport.addEventListener('resize', fitViewport);
      window.visualViewport.addEventListener('scroll', fitViewport);
    }
  }

  function css(el, styles) { for (var k in styles) el.style[k] = styles[k]; return el; }

  function build() {
    root = css(document.createElement('div'), { all: 'initial' });
    root.id = ROOT_ID;
    button = css(document.createElement('button'), {
      position: 'fixed', zIndex: '2147483000', touchAction: 'none',
      padding: '9px 14px', borderRadius: '20px', border: '1px solid rgba(255,255,255,.18)',
      background: '#2b5cd6', color: '#fff', font: '600 13px/1 system-ui,sans-serif',
      boxShadow: '0 4px 14px rgba(0,0,0,.35)', cursor: 'pointer', letterSpacing: '.2px'
    });
    button.type = 'button';
    button.title = 'Ask AI about this page or the current print. Drag to another corner.';
    button.textContent = '\u2726 Ask AI';
    placeButton();
    dragToCorner(button);
    button.addEventListener('click', function () { toggle(); });
    root.appendChild(button);
    topbarStyle();
    watchTopbar();
    document.documentElement.appendChild(root);  // not in <body>, which a pinned panel narrows
    if (localStorage.getItem('ask-ai-open') === '1') toggle(true);  // open or closed, as left
  }

  function toggle(force) {
    isOpen = typeof force === 'boolean' ? force : !isOpen;
    localStorage.setItem('ask-ai-open', isOpen ? '1' : '0');
    if (isOpen && !frame) {
      frame = css(document.createElement('iframe'), {
        position: 'fixed', top: '0', right: '0', height: '100%', width: 'min(440px, 100vw)', maxWidth: '100vw',
        border: '0', borderLeft: '1px solid rgba(127,127,127,.35)', boxSizing: 'border-box', zIndex: '2147483001',
        boxShadow: '-6px 0 24px rgba(0,0,0,.35)', background: '#1e1e1e', colorScheme: 'normal'
      });
      frame.src = '/assistant/?embed=1';
      frame.title = 'Ask AI';
      root.appendChild(frame);
      buildSizer();
    }
    if (frame) frame.style.display = isOpen ? 'block' : 'none';
    syncButtons();
    layout();
    if (isOpen && frame) setTimeout(function () { try { frame.contentWindow.postMessage({ askAI: 'focus' }, location.origin); } catch (e) {} }, 50);
  }

  // ---- where the Ask AI button sits ---------------------------------------------
  // Fluidd and Mainsail: a button in their top bar, pressed while the panel is open.
  // Other pages: a floating button in a corner (top right unless dragged elsewhere).
  var topBtn = null;
  function topbarSlot() {
    var bar = document.querySelector('header.v-app-bar .toolbar-supplemental');  // Fluidd
    if (bar) return bar;
    var ms = document.querySelector('header.topbar .v-toolbar__content');  // Mainsail
    return ms || null;
  }
  function topbarStyle() {
    var st = document.createElement('style');
    st.id = 'ask-ai-topbar-style';
    st.textContent =
      '.ask-ai-tb{all:unset;text-decoration:none;box-sizing:border-box;display:inline-flex;align-items:center;gap:6px;height:36px;' +
      'margin:0 4px;padding:0 12px;border-radius:18px;cursor:pointer;color:inherit;font:600 13px/1 system-ui,sans-serif;' +
      'letter-spacing:.2px;white-space:nowrap;flex:0 0 auto;border:1px solid rgba(127,127,127,.35)}' +
      '.ask-ai-tb:hover{background:rgba(127,127,127,.16)}' +
      '.ask-ai-tb:focus-visible{outline:2px solid #2b5cd6;outline-offset:1px}' +
      '.ask-ai-tb[aria-pressed="true"]{background:#2b5cd6;border-color:#2b5cd6;color:#fff;' +
      'box-shadow:inset 0 1px 3px rgba(0,0,0,.35)}' +
      '@media (max-width:600px){.ask-ai-tb .t{display:none}.ask-ai-tb{padding:0 11px}}';
    document.head.appendChild(st);
  }
  function mountTopbar() {
    var slot = topbarSlot();
    if (!slot) { if (topBtn && !topBtn.isConnected) topBtn = null; syncButtons(); return; }
    if (topBtn && topBtn.isConnected && topBtn.parentNode === slot) return;
    if (!topBtn) {
      topBtn = document.createElement('button');
      topBtn.type = 'button';
      topBtn.className = 'ask-ai-tb';
      topBtn.title = 'Ask AI about this page or the current print';
      topBtn.innerHTML = '<span aria-hidden="true">\u2726</span><span class="t">Ask AI</span>';
      topBtn.setAttribute('aria-label', 'Ask AI');
      topBtn.addEventListener('click', function () { toggle(); });
    }
    // before the last item (Fluidd's and Mainsail's menu), so the menu stays at the edge
    slot.insertBefore(topBtn, slot.lastElementChild);
    syncButtons();
  }
  function watchTopbar() {
    var queued = false;
    new MutationObserver(function () {
      if (queued) return;
      queued = true;
      requestAnimationFrame(function () { queued = false; mountTopbar(); });  // the app re-renders its bar
    }).observe(document.body, { childList: true, subtree: true });
    mountTopbar();
  }
  function syncButtons() {
    var inBar = topBtn && topBtn.isConnected;
    if (topBtn) topBtn.setAttribute('aria-pressed', isOpen ? 'true' : 'false');
    if (button) button.style.display = isOpen || inBar ? 'none' : 'block';
  }

  // The floating button: in one of the four corners, dragged there by the user.
  function corner() { var c = localStorage.getItem('ask-ai-corner'); return /^(t|b)(l|r)$/.test(c || '') ? c : 'tr'; }
  function placeButton() {
    var c = corner(), m = '16px';
    css(button, { top: '', bottom: '', left: '', right: '', transform: '' });
    if (c[0] === 't') button.style.top = 'calc(' + m + ' + env(safe-area-inset-top, 0px))';
    else button.style.bottom = 'calc(' + m + ' + env(safe-area-inset-bottom, 0px))';
    if (c[1] === 'l') button.style.left = 'calc(' + m + ' + env(safe-area-inset-left, 0px))';
    else button.style.right = 'calc(' + m + ' + env(safe-area-inset-right, 0px))';
  }
  function dragToCorner(el) {
    var start = null, moved = false;
    el.addEventListener('pointerdown', function (e) {
      if (e.button !== 0) return;
      start = { x: e.clientX, y: e.clientY };
      moved = false;
      el.setPointerCapture(e.pointerId);
    });
    el.addEventListener('pointermove', function (e) {
      if (!start) return;
      var dx = e.clientX - start.x, dy = e.clientY - start.y;
      if (!moved && Math.abs(dx) + Math.abs(dy) < 6) return;
      moved = true;
      el.style.transform = 'translate(' + dx + 'px,' + dy + 'px)';
      el.style.cursor = 'grabbing';
    });
    el.addEventListener('pointerup', function (e) {
      if (!start) return;
      start = null;
      el.style.cursor = 'pointer';
      if (!moved) return;
      var c = (e.clientY < window.innerHeight / 2 ? 't' : 'b') + (e.clientX < window.innerWidth / 2 ? 'l' : 'r');
      localStorage.setItem('ask-ai-corner', c);
      placeButton();
    });
    el.addEventListener('pointercancel', function () { start = null; el.style.transform = ''; });
    // a drag is not a click
    el.addEventListener('click', function (e) { if (moved) { e.stopImmediatePropagation(); moved = false; } }, true);
  }

  // While an answer runs, leaving or reloading the page asks first. The answer would
  // carry on (Web Chat: the reloaded panel takes it over), but the user may not know.
  var answering = false;
  window.addEventListener('beforeunload', function (e) {
    if (!answering) return;
    e.preventDefault();
    e.returnValue = '';  // older browsers need a value to ask
  });

  window.__askAI = {
    busy: function (b) { answering = !!b; },
    context: context, open: function () { toggle(true); }, close: function () { toggle(false); },
    expand: function (on) { if (frame) setWidth(on ? expandedWidth() : DEFAULT_W, true); },
    pin: function (on) { localStorage.setItem('ask-ai-pinned', on ? '1' : '0'); layout(); },
    state: state
  };

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && isOpen) toggle(false);
  });

  if (document.body) build();
  else document.addEventListener('DOMContentLoaded', build);
})();
