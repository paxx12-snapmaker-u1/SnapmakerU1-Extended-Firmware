// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
// SPDX-FileCopyrightText: Copyright (c) 2026 @intensivecarebear80

// Camera zoom for Fluidd: scroll to zoom (up to 8x), drag to pan, double-click to reset
(function () {
  'use strict';
  const MAX_ZOOM = 8, STEP = 1.2;
  function isCamera(el) {
    if (!(el instanceof HTMLImageElement || el instanceof HTMLVideoElement)) return false;
    if (el.closest('[class*="camera"]')) return true;
    return /webcam|stream|snapshot|\?action=/i.test(el.currentSrc || el.src || '');
  }
  function attach(el) {
    if (el.dataset.zoomAttached) return;
    el.dataset.zoomAttached = '1';
    if (el.parentElement) el.parentElement.style.overflow = 'hidden';
    let s = 1, tx = 0, ty = 0, dragging = false, sx = 0, sy = 0, stx = 0, sty = 0;
    el.style.transformOrigin = '0 0';
    el.draggable = false; el.style.pointerEvents = 'auto';
    function apply() {
      const w = el.offsetWidth, h = el.offsetHeight;
      tx = Math.min(0, Math.max(w * (1 - s), tx));
      ty = Math.min(0, Math.max(h * (1 - s), ty));
      el.style.transform = `translate(${tx}px, ${ty}px) scale(${s})`;
      el.style.cursor = s > 1 ? (dragging ? 'grabbing' : 'grab') : '';
    }
    el.addEventListener('wheel', (e) => {
      e.preventDefault(); e.stopPropagation();
      const r = el.getBoundingClientRect();
      const mx = e.clientX - (r.left - tx), my = e.clientY - (r.top - ty);
      const px = (mx - tx) / s, py = (my - ty) / s;
      const ns = Math.min(MAX_ZOOM, Math.max(1, e.deltaY < 0 ? s * STEP : s / STEP));
      tx = mx - px * ns; ty = my - py * ns; s = ns; apply();
    }, { passive: false });
    el.addEventListener('mousedown', (e) => {
      if (s <= 1 || e.button !== 0) return;
      e.preventDefault(); e.stopPropagation();
      dragging = true; sx = e.clientX; sy = e.clientY; stx = tx; sty = ty; apply();
    });
    window.addEventListener('mousemove', (e) => {
      if (!dragging) return;
      tx = stx + (e.clientX - sx); ty = sty + (e.clientY - sy); apply();
    });
    window.addEventListener('mouseup', () => { if (dragging) { dragging = false; apply(); } });
    el.addEventListener('click', (e) => { if (s > 1) { e.preventDefault(); e.stopPropagation(); } }, true);
    el.addEventListener('dblclick', (e) => { e.preventDefault(); e.stopPropagation(); s = 1; tx = 0; ty = 0; apply(); });
  }
  function scan(root) {
    if (root.querySelectorAll) root.querySelectorAll('img, video').forEach((el) => { if (isCamera(el)) attach(el); });
  }
  scan(document);
  new MutationObserver((muts) => {
    for (const m of muts) {
      m.addedNodes.forEach((n) => { if (n.nodeType === 1) { if (isCamera(n)) attach(n); scan(n); } });
      if (m.type === 'attributes' && isCamera(m.target)) attach(m.target);
    }
  }).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['src', 'class'] });
})();
