(() => {
  // ---------- copy buttons ----------
  // <button data-copy="id-of-code"> followed by <span role="status">. The bubble is the live region.
  const timers = new WeakMap();
  let lastMessage = '';

  function legacyCopy(text) {
    const previous = document.activeElement;
    const field = Object.assign(document.createElement('textarea'), { value: text });
    field.setAttribute('readonly', '');
    field.style.cssText = 'position:fixed;inset-block-start:0;opacity:0';
    document.body.append(field);
    field.select();
    try { return document.execCommand('copy'); }
    finally { field.remove(); previous?.focus({ preventScroll: true }); }
  }

  function report(button, ok) {
    const tip = button.nextElementSibling;
    clearTimeout(timers.get(button));
    button.removeAttribute('data-copied');
    button.removeAttribute('data-failed');
    let message = ok ? 'Copied' : 'Copy failed';
    if (message === lastMessage) message += '\u00A0';
    lastMessage = message;
    if (tip) tip.textContent = '';
    void button.offsetWidth;
    button.setAttribute(ok ? 'data-copied' : 'data-failed', '');
    requestAnimationFrame(() => { if (tip) tip.textContent = message; });
    timers.set(button, setTimeout(() => {
      button.removeAttribute('data-copied');
      button.removeAttribute('data-failed');
      if (tip) tip.textContent = '';
    }, 2000));
  }

  document.addEventListener('click', async (e) => {
    const button = e.target.closest('button[data-copy]');
    if (!button) return;
    // The visible tab panel wins when several code blocks share one copy button.
    const target = document.getElementById(button.dataset.copy) ||
      document.querySelector(button.dataset.copy);
    if (!target) return;
    const text = target.textContent.trim();
    try {
      await navigator.clipboard.writeText(text);
      report(button, true);
    } catch {
      report(button, legacyCopy(text));
    }
  });

  // ---------- full-size poster dialog ----------
  // Any element with data-zoom="path" opens <dialog id="zoom"> with that image.
  const dialog = document.getElementById('zoom');
  if (dialog) {
    const img = dialog.querySelector('img');
    const view = dialog.querySelector('.poster-view');
    const magnify = dialog.querySelector('.magnify');
    function resizePoster(enlarged) {
      view.classList.toggle('enlarged', enlarged);
      magnify.textContent = enlarged ? 'Fit poster' : 'Zoom in';
      view.scrollTo(0, 0);
    }
    magnify.onclick = () => resizePoster(!view.classList.contains('enlarged'));
    document.addEventListener('click', (e) => {
      const opener = e.target.closest('[data-zoom]');
      if (!opener) return;
      img.src = opener.dataset.zoom;
      img.alt = opener.dataset.zoomAlt || opener.querySelector('img')?.alt || '';
      resizePoster(false);
      dialog.showModal();
    });
    // closedby="any" covers light dismiss where supported; this covers the rest.
    if (!('closedBy' in HTMLDialogElement.prototype)) {
      const outside = (e) => {
        const r = dialog.getBoundingClientRect();
        return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      };
      let pressedOutside = false;
      dialog.addEventListener('pointerdown', (e) => { pressedOutside = outside(e); });
      dialog.addEventListener('pointerup', (e) => { if (pressedOutside && outside(e)) dialog.close(); });
    }
  }

  // ---------- tabs ----------
  // Buttons with role="tab" inside role="tablist"; panels are matched by data-panel / id.
  for (const list of document.querySelectorAll('[role="tablist"]')) {
    const tabs = [...list.querySelectorAll('[role="tab"]')];
    const select = (tab, focus) => {
      for (const t of tabs) {
        const on = t === tab;
        t.setAttribute('aria-selected', on);
        t.tabIndex = on ? 0 : -1;
        const panel = document.getElementById(t.dataset.panel);
        if (panel) panel.hidden = !on;
      }
      if (focus) tab.focus();
      tab.scrollIntoView({ block: 'nearest', inline: 'nearest' });
      list.dispatchEvent(new CustomEvent('tabchange', { detail: tab, bubbles: true }));
    };
    list.addEventListener('click', (e) => {
      const tab = e.target.closest('[role="tab"]');
      if (tab) select(tab, false);
    });
    list.addEventListener('keydown', (e) => {
      const i = tabs.indexOf(document.activeElement);
      if (i < 0) return;
      let next = null;
      if (e.key === 'ArrowRight') next = tabs[(i + 1) % tabs.length];
      else if (e.key === 'ArrowLeft') next = tabs[(i - 1 + tabs.length) % tabs.length];
      else if (e.key === 'Home') next = tabs[0];
      else if (e.key === 'End') next = tabs[tabs.length - 1];
      if (next) { e.preventDefault(); select(next, true); }
    });
  }
})();

(() => {
  const $ = (id) => document.getElementById(id);

  // ---------- header ----------
  const top = document.querySelector('.top');
  const onScroll = () => top.classList.toggle('scrolled', window.scrollY > 8);
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  const settings = document.querySelector('.settings');
  const poster = $('dc-poster');
  const fullSize = document.querySelector('.linklike');
  function preview() {
    const de = settings.elements.language.value === 'de';
    const layout = settings.elements.library.value;
    const src = `assets/layout-${layout}${de ? '-de' : ''}.webp`;
    const extra = layout === 'kids' ? ' and kids’ shows' : layout === 'three-libraries' ? ' and anime' : '';
    poster.src = lensImg.src = src;
    poster.alt = `Fernwood Station with movies, shows${extra}. ${de ? 'German' : 'English'} edition.`;
    lensImg.alt = poster.alt;
    fullSize.dataset.zoomAlt = poster.alt;
    fullSize.dataset.zoom = $('dc-media').dataset.zoom = src;
    regions.next = layout === 'two-libraries' ? [616, 508, 968, 460] : [616, 752, 968, 216];
    regions.rows = layout === 'two-libraries' ? [616, 20, 968, 480] : [616, 20, 968, 730];
    selectDetail();
    document.querySelector('.card').lang = de ? 'de' : 'en';
    document.querySelector('.c-link').textContent = de ? 'Neu auf Plex' : 'New on Plex';
    document.querySelector('.c-sub').textContent = de ? 'Woche 50 · 7.–13. Dezember' : 'Week 50 · December 7–13';
    $('plex-link').textContent = de ? 'In Plex öffnen' : 'Open in Plex';
    $('updated').textContent = de ? 'Aktualisiert' : 'Updated';
    document.querySelector('#dc-foot time').textContent = de ? 'vor einer Stunde' : '1 hour ago';
  }
  settings.addEventListener('change', preview);

  // ---------- the poster, part by part ----------
  // Regions in pixels of the 1600 x 1010 render: x, y, width, height.
  const W = 1600, H = 1010;
  const regions = {
    whole: [0, 0, W, H],
    spot: [0, 0, 610, 830],
    ratings: [24, 612, 500, 110],
    totals: [24, 846, 560, 140],
    stamp: [1180, 930, 400, 70],
  };
  const lens = $('lens');
  const lensImg = $('lens-img');
  const parts = document.querySelector('.parts');

  function aim() {
    const active = parts.querySelector('input:checked');
    const part = active.value;
    const [x, y, w, h] = regions[part];
    const fw = lens.clientWidth, fh = lens.clientHeight;
    const k = fw / W; // CSS pixels per poster pixel at rest
    if (part === 'whole') { lensImg.style.transform = 'none'; return; }
    // Fill the frame with the region, but never magnify past the render's own pixels by much.
    const fit = Math.min(fw / (w * k), fh / (h * k)) * 0.96;
    const s = Math.max(1, Math.min(fit, (1.15 * W) / fw));
    let tx = fw / 2 - (x + w / 2) * k * s;
    let ty = fh / 2 - (y + h / 2) * k * s;
    tx = Math.min(0, Math.max(fw - fw * s, tx));
    ty = Math.min(0, Math.max(fh - fh * s, ty));
    lensImg.style.transform = `translate(${tx.toFixed(1)}px, ${ty.toFixed(1)}px) scale(${s.toFixed(4)})`;
  }

  function selectDetail() {
    $('detail').textContent = parts.querySelector('input:checked').closest('label').querySelector('small').textContent;
    aim();
  }
  parts.addEventListener('change', selectDetail);
  preview();
  new ResizeObserver(aim).observe(lens);
})();
