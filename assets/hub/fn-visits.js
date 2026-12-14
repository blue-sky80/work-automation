/* ============================================================================
   필드노트 방문 기록 · 상단 접속자 배지 — 모든 라이브 페이지 공통 클라이언트
   v1 · 2026-12-14 · opennoteworks.com

   하는 일 (딱 두 가지)
     1) 이 페이지 방문 1건을 비공개 접속 통계(Apps Script)로 조용히 보낸다.
        → 화면에는 아무것도 그리지 않는다. IP·시각·경로는 비밀 키가 있어야만 조회된다.
     2) 응답으로 돌아온 공개 집계 숫자만 상단에 손톱만 한 배지로 보여 준다.
        방문 오늘 {오늘 고유 IP} · 누적 {전체 고유 IP}

   붙이는 곳
     <script>window.FN_VISITS_ENDPOINT='https://script.google.com/macros/s/…/exec';</script>
     <script src="/assets/hub/fn-visits.js?v=…" defer></script>

   지키는 것
     · 앱 안의 오프라인 미니앱(HUB_BOOT.offline)에서는 요청을 보내지 않는다.
     · opennoteworks.com 이 아닌 곳(로컬 미리보기·file://)에서는 세지 않는다.
     · 기존 화면의 여백·줄바꿈을 밀지 않도록, 배지는 헤더 안에 한 줄로만 얹는다.
     · 별점(fn-ratings.js)이 이미 찾은 공인 IP(window.__fnIp)를 그대로 쓴다.
   ========================================================================== */
(function () {
  'use strict';

  var OFFLINE = !!(window.HUB_BOOT && window.HUB_BOOT.offline);
  var EP = OFFLINE ? '' : (window.FN_VISITS_ENDPOINT || '');
  if (!EP) return;
  if (!/^(www\.)?opennoteworks\.com$/i.test(location.hostname)) return;

  var LANG = (document.documentElement.lang || 'ko').toLowerCase().indexOf('en') === 0 ? 'en' : 'ko';
  var T = {
    ko: { today: '방문 오늘', total: '누적', tip: '오늘 방문자(고유 IP) · 누적 방문자(고유 IP)' },
    en: { today: 'Visitors today', total: 'Total', tip: 'Unique visitors today · all time' }
  }[LANG];

  /* ---------- 모양: 사이트의 한지·먹 팔레트 변수를 그대로 쓴다 ------------- */
  var CSS = [
    '.fnv{display:flex;align-items:baseline;width:max-content;max-width:calc(100% - 24px);margin:7px auto 8px;',
    'padding:2px 10px;border:1px solid var(--line,#d7c6a7);border-radius:999px;',
    'background:var(--card2,#f5edde);color:var(--muted,#7c6b55);',
    'font:600 11px/1.65 var(--mono,"JetBrains Mono",ui-monospace,Menlo,monospace);',
    'letter-spacing:.01em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
    '.fnv b{color:var(--red2,#8b2b20);font-weight:700;font-size:12px;font-variant-numeric:tabular-nums;margin:0 1px 0 4px}',
    '.fnv .fnv-d{opacity:.4;margin:0 6px}',
    '.fnv[hidden]{display:none}',
    '@media (max-width:420px){.fnv{font-size:10.5px;padding:2px 9px}.fnv b{font-size:11.5px}}'
  ].join('');

  function addStyle() {
    if (document.getElementById('fnv-style')) return;
    var s = document.createElement('style');
    s.id = 'fnv-style';
    s.textContent = CSS;
    document.head.appendChild(s);
  }

  /* ---------- 붙일 자리: 헤더 안의 한 줄 (없으면 헤더 바로 아래) ---------- */
  function slot() {
    var el = document.querySelector('[data-fn-visits]');
    if (el) return { host: el, after: false };
    var hero = document.querySelector('header.hero .wrap');
    if (hero) return { host: hero, after: false };
    var top = document.querySelector('header.top');
    if (top) {
      var wrap = top.querySelector('.wrap');
      var pos = '';
      try { pos = window.getComputedStyle(top).position; } catch (e) {}
      /* sticky 상단 바(가이드 페이지)는 높이가 늘면 화면을 더 먹으므로 바 아래에 얹는다 */
      if (wrap && pos !== 'sticky') return { host: wrap, after: false };
      return { host: top, after: true };
    }
    return null;
  }

  var badge = null;

  function make() {
    var s = slot();
    if (!s) return false;
    badge = document.createElement('p');
    badge.className = 'fnv';
    badge.setAttribute('role', 'status');
    badge.setAttribute('aria-live', 'polite');
    badge.title = T.tip;
    badge.hidden = true;
    if (s.after && s.host.parentNode) s.host.parentNode.insertBefore(badge, s.host.nextSibling);
    else s.host.appendChild(badge);
    return true;
  }

  function show(c) {
    if (!badge) return;
    badge.innerHTML = '<span>' + T.today + '</span> <b>' + (c.today_uv | 0) + '</b>' +
      '<span class="fnv-d">·</span><span>' + T.total + '</span> <b>' + (c.total_uv | 0) + '</b>';
    badge.hidden = false;
  }

  /* ---------- 통신 ---------------------------------------------------------- */
  function jsonp(params, ms) {
    return new Promise(function (resolve, reject) {
      var cb = 'fnv' + Math.random().toString(36).slice(2, 9);
      var s = document.createElement('script'), done = false;
      var t = setTimeout(function () { fin(null); }, ms || 8000);
      function fin(d) {
        if (done) return; done = true; clearTimeout(t);
        try { delete window[cb]; } catch (e) { window[cb] = undefined; }
        if (s.parentNode) s.parentNode.removeChild(s);
        d ? resolve(d) : reject(new Error('timeout'));
      }
      window[cb] = function (d) { fin(d); };
      var q = Object.keys(params).map(function (k) {
        return k + '=' + encodeURIComponent(params[k] == null ? '' : params[k]);
      }).join('&');
      s.src = EP + (EP.indexOf('?') < 0 ? '?' : '&') + q + '&callback=' + cb;
      s.onerror = function () { fin(null); };
      document.head.appendChild(s);
    });
  }

  /* 별점 클라이언트가 이미 찾아 둔 IP를 먼저 쓴다 (중복 외부 조회 방지).
     없을 때만 공개 IP 조회 서비스를 순서대로, 전체 2.5초 안에서 시도한다. */
  function clientIp() {
    if (window.__fnIp) return Promise.resolve(window.__fnIp);
    var urls = ['https://api.ip.sb/geoip', 'https://ipwho.is/',
                'https://ipinfo.io/json', 'https://ipapi.co/json/',
                'https://api.ipify.org?format=json'];
    var deadline = Date.now() + 2500;
    return new Promise(function (resolve) {
      var i = 0;
      (function next() {
        if (i >= urls.length || Date.now() > deadline) return resolve('unknown');
        var u = urls[i++], done = false;
        var to = setTimeout(function () { if (!done) { done = true; next(); } },
          Math.min(1500, Math.max(300, deadline - Date.now())));
        fetch(u, { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (j) {
          if (done) return; done = true; clearTimeout(to);
          var v = j.ip || j.query || j.address || '';
          if (v) { window.__fnIp = v; resolve(v); } else next();
        }).catch(function () { if (!done) { done = true; clearTimeout(to); next(); } });
      })();
    });
  }

  function start() {
    addStyle();
    var mounted = make(), tries = 0;
    if (!mounted) {
      var timer = setInterval(function () {
        if (make() || ++tries > 40) clearInterval(timer);
      }, 150);
    }
    clientIp().then(function (ip) {
      return jsonp({
        action: 'visit',
        path: location.pathname,
        title: (document.title || '').slice(0, 110),
        ip: ip,
        ref: document.referrer || '',
        lang: LANG,
        ua: (navigator.userAgent || '').slice(0, 190)
      });
    }).then(function (d) {
      if (d && d.ok) show(d);
    }).catch(function () { /* 조용히 넘어간다 — 방문자 화면은 그대로 */ });

    /* 앱 안에서 탭을 다시 열 때(오프라인 아님) 배지 숫자만 새로 고친다 */
    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState !== 'visible' || !badge || badge.hidden) return;
      jsonp({ action: 'visit_count' }, 6000).then(function (d) { if (d && d.ok) show(d); }).catch(function () {});
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
