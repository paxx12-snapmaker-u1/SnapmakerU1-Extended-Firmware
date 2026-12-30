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
  // this host's Firmware Config, so compare hostnames and ignore the port.
  function hostOf(address) {
    address = String(address || '').trim();
    if (!address || (address.charAt(0) === '/' && address.slice(0, 2) !== '//')) return '';
    try {
      var url = address.slice(0, 2) === '//'
        ? new URL(location.protocol + address)
        : new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(address) ? address : 'http://' + address);
      return url.hostname.toLowerCase();
    } catch (e) {
      return '';
    }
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
    return !hostOf(api) || hostOf(api) === location.hostname.toLowerCase();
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
      link.target = '_blank';
      link.rel = 'noopener';
      link.title = 'Firmware Config: this firmware\'s settings (opens in a new tab)';
      link.setAttribute('aria-label', 'Firmware Config (opens in a new tab)');
      link.innerHTML = '<span aria-hidden="true">⚙</span><span class="t">Firmware Config <span aria-hidden="true">↗</span></span>';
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
