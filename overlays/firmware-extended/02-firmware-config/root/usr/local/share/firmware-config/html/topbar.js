// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
// SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
//
// A "Firmware Config" link in the top bar of Fluidd and Mainsail, injected by
// nginx (firmware-config.conf) into every page. Placed before the app's menu, and
// before the Ask AI button when that is there.
(function () {
  if (window.__fwcfgTopbar) return;
  window.__fwcfgTopbar = true;
  var link = null;

  function slot() {
    return document.querySelector('header.v-app-bar .toolbar-supplemental') ||  // Fluidd
      document.querySelector('header.topbar .v-toolbar__content');             // Mainsail
  }

  // Moonraker URL of the printer Fluidd shows: its store, else the active entry of
  // its "appInstances" list. With neither, Fluidd uses this host. The link leads to
  // this host's Firmware Config, so it is hidden while another printer is selected.
  function hostOf(url) {
    var m = /^(?:[a-z][a-z0-9+.-]*:\/\/)?([^/?#]+)/i.exec(String(url || '').trim());
    return m ? m[1].toLowerCase().replace(/:(80|443)$/, '') : '';
  }

  function thisPrinter() {
    var api = null;
    try {
      var app = document.getElementById('app');
      api = app && app.__vue__ && app.__vue__.$store.state.config.apiUrl;
    } catch (e) { api = null; }
    if (!api) {
      try {
        var list = JSON.parse(localStorage.getItem('appInstances') || '[]');
        api = (list.find(function (i) { return i && i.active; }) || {}).apiUrl;
      } catch (e) { api = null; }
    }
    return !hostOf(api) || hostOf(api) === hostOf(location.host);
  }

  function style() {
    var css = document.createElement('link');
    css.rel = 'stylesheet';
    css.href = '/firmware-config/topbar.css';
    document.head.appendChild(css);
  }

  function mount() {
    var s = slot();
    if (!s) return;
    if (!thisPrinter()) {
      if (link && link.parentNode) link.remove();
      return;
    }
    if (!link) {
      link = document.createElement('a');
      link.className = 'fwcfg-tb';
      link.href = '/firmware-config/';
      link.title = 'Firmware Config: this firmware\'s settings';
      link.setAttribute('aria-label', 'Firmware Config');
      link.innerHTML = '<span aria-hidden="true">⚙</span><span class="t">Firmware Config</span>';
    }
    var before = s.querySelector(':scope > .ask-ai-tb') || s.lastElementChild;
    if (link.parentNode === s && link.nextElementSibling === before) return;
    s.insertBefore(link, before);
  }

  function start() {
    style();
    var queued = false;
    new MutationObserver(function () {  // the app redraws its bar
      if (queued) return;
      queued = true;
      requestAnimationFrame(function () { queued = false; mount(); });
    }).observe(document.body, { childList: true, subtree: true });
    mount();
  }

  if (document.body) start();
  else document.addEventListener('DOMContentLoaded', start);
})();
