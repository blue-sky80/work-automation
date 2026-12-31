/* ============================================================================
   필드노트 장소별 별점·후기 — 클라이언트 (opennoteworks.com)
   v1 · 2026-12-13
   사용법
     1) hub.js 를 불러오는 <head> 안에서
          <script>window.FN_RATINGS_ENDPOINT = 'https://script.google.com/macros/s/XXXX/exec';</script>
          <script src="/assets/hub/fn-ratings.js" defer></script>
     2) renderSpots() 끝과 openPlace() 끝에서  FN_RATINGS.refresh();
        → 목록 카드와 상세 팝업에  평균 별점(★4.5 12)  배지가 붙고,
          기존 별점 버튼([data-star])을 누르면 작성 팝업이 뜬다.
     3) 언어: window.FN_RATINGS_LANG = 'ko' | 'en'
   ========================================================================== */
(function () {
  'use strict';
  /* 앱 안의 미니앱(HUB_BOOT.offline)은 바깥 요청이 모두 막히므로 엔드포인트를 비워 둔다.
     그러면 이 스크립트는 아무 요청도 보내지 않고 조용히 물러난다(앱은 예전과 똑같이 동작). */
  var OFFLINE = !!(window.HUB_BOOT && window.HUB_BOOT.offline);
  var EP = OFFLINE ? '' : (window.FN_RATINGS_ENDPOINT || '');
  var LANG = window.FN_RATINGS_LANG || (document.documentElement.lang || 'ko').slice(0, 2);
  var T = {
    ko: {
      avg: '평균', none: '아직 별점이 없습니다', mine: '내 별점',
      title: '별점 · 한 줄 후기', star: '별점을 선택하세요', ph: '한 줄 후기 (선택, 200자)',
      save: '등록', close: '닫기', done: '등록되었습니다. 감사합니다!',
      dup: '이미 이 장소에 별점을 남기셨습니다. 수정은 할 수 없습니다.',
      error: '저장하지 못했습니다. 잠시 후 다시 시도해 주세요.',
      needStar: '별점을 먼저 선택해 주세요.', list: '후기', more: '더 보기'
    },
    en: {
      avg: 'Average', none: 'No ratings yet', mine: 'Your rating',
      title: 'Rating & note', star: 'Pick your stars', ph: 'One line (optional, 200 chars)',
      save: 'Submit', close: 'Close', done: 'Saved. Thank you!',
      dup: 'You already rated this place. It cannot be changed.',
      error: 'Could not save. Please try again.', needStar: 'Pick your stars first.',
      list: 'Reviews', more: 'More'
    }
  }[LANG === 'en' ? 'en' : 'ko'];

  /* ---------- transport -------------------------------------------------- */
  function jsonp(params, ms) {
    return new Promise(function (resolve, reject) {
      var cb = 'fncb' + Math.random().toString(36).slice(2, 9);
      var s = document.createElement('script'), done = false;
      var t = setTimeout(function () { fin(null); }, ms || 9000);
      function fin(d) {
        if (done) return; done = true; clearTimeout(t);
        try { delete window[cb]; } catch (e) { window[cb] = undefined; }
        if (s.parentNode) s.parentNode.removeChild(s);
        d ? resolve(d) : reject(new Error('timeout'));
      }
      window[cb] = function (d) { fin(d); };
      var q = Object.keys(params).map(function (k) { return k + '=' + encodeURIComponent(params[k]); }).join('&');
      s.src = EP + (EP.indexOf('?') < 0 ? '?' : '&') + q + '&callback=' + cb + '&_=' + Date.now();
      s.onerror = function () { fin(null); };
      document.head.appendChild(s);
    });
  }

  function deviceId() {
    try {
      var d = localStorage.getItem('fn.dev');
      if (!d) {
        d = 'd' + Math.random().toString(36).slice(2) + Date.now().toString(36);
        localStorage.setItem('fn.dev', d);
      }
      return d;
    } catch (e) { return ''; }
  }

  var ipPromise = null;
  function clientIp() {
    if (ipPromise) return ipPromise;
    var urls = ['https://api.ip.sb/geoip', 'https://ipwho.is/',
                'https://ipinfo.io/json', 'https://ipapi.co/json/',
                'https://api.ipify.org?format=json'];
    ipPromise = new Promise(function (resolve) {
      var i = 0;
      (function next() {
        if (i >= urls.length) return resolve('');
        var u = urls[i++], to = setTimeout(next, 3500);
        fetch(u, { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (j) {
          clearTimeout(to);
          var ip = j.ip || j.query || j.address || '';
          ip ? resolve(ip) : next();
        }).catch(function () { clearTimeout(to); next(); });
      })();
    });
    return ipPromise;
  }

  /* ---------- api --------------------------------------------------------- */
  var state = { sum: null, at: 0, pending: {} };

  function summary(force) {
    if (!EP) return Promise.resolve({});
    if (!force && state.sum && Date.now() - state.at < 60000) return Promise.resolve(state.sum);
    return jsonp({ action: 'list' }).then(function (d) {
      state.sum = (d && d.places) || {}; state.at = Date.now();
      return state.sum;
    }, function () { return state.sum || {}; });
  }

  function place(id) {
    return jsonp({ action: 'place', place: id, ip: window.__fnIp || '', dev: deviceId() });
  }

  /* ---------- ui ---------------------------------------------------------- */
  var CSS = '' +
    '.fnr-badge{display:inline-flex;align-items:center;gap:4px;font-size:12px;color:#b26a00;' +
    'background:#fff7e6;border:1px solid #ffe0a3;border-radius:999px;padding:1px 8px;cursor:pointer;white-space:nowrap}' +
    '.fnr-badge b{font-weight:700}.fnr-badge .n{color:#8a6a3e;font-weight:400}' +
    '.spot-h .t .fnr-badge{display:flex;width:max-content;margin-top:3px}' +
    '#fnrDlg,#fnrDlg *{box-sizing:border-box}' +
    '.fnr-badge.empty{color:#8a8f98;background:#f4f5f7;border-color:#e6e8ec}' +
    '#fnrDlg{border:0;border-radius:16px;padding:0;max-width:420px;width:calc(100vw - 32px);' +
    'box-shadow:0 18px 60px rgba(0,0,0,.28)}#fnrDlg::backdrop{background:rgba(15,23,42,.45)}' +
    '#fnrDlg .fnr-h{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:14px 16px 0}' +
    '#fnrDlg .fnr-h b{font-size:15px}' +
    '#fnrDlg .fnr-b{padding:10px 16px 4px}' +
    '#fnrDlg .fnr-place{font-size:13px;color:#5b6270;margin:0 0 10px}' +
    '#fnrDlg .fnr-stars{display:flex;gap:6px;font-size:32px;line-height:1}' +
    '#fnrDlg .fnr-stars button{background:none;border:0;padding:0 2px;cursor:pointer;color:#d8dbe0;font-size:inherit}' +
    '#fnrDlg .fnr-stars button.on{color:#ffb400}' +
    '#fnrDlg textarea{width:100%;max-width:100%;min-height:64px;margin-top:12px;border:1px solid #d8dbe0;border-radius:10px;' +
    'padding:9px 10px;font:inherit;font-size:14px;resize:vertical}' +
    '#fnrDlg .fnr-msg{font-size:13px;margin-top:8px;min-height:18px;color:#c0392b}' +
    '#fnrDlg .fnr-msg.ok{color:#1e7e34}' +
    '#fnrDlg .fnr-list{margin:6px 0 0;padding:0;list-style:none;max-height:150px;overflow:auto}' +
    '#fnrDlg .fnr-list li{font-size:13px;color:#3d4350;padding:6px 0;border-top:1px solid #eef0f3}' +
    '#fnrDlg .fnr-list .s{color:#ffb400;margin-right:4px}' +
    '#fnrDlg .fnr-f{display:flex;gap:8px;justify-content:flex-end;padding:12px 16px 16px}' +
    '#fnrDlg .fnr-f button{border:1px solid #d8dbe0;background:#fff;border-radius:10px;padding:8px 14px;font:inherit;' +
    'font-size:14px;cursor:pointer}#fnrDlg .fnr-f .primary{background:#1f6feb;border-color:#1f6feb;color:#fff}' +
    '#fnrDlg .fnr-f .primary[disabled]{opacity:.6;cursor:default}';

  function style() {
    if (document.getElementById('fnrCss')) return;
    var s = document.createElement('style'); s.id = 'fnrCss'; s.textContent = CSS;
    document.head.appendChild(s);
  }

  function starText(avg, n) {
    if (!n) return '<span class="fnr-badge empty">☆ ' + T.none + '</span>';
    return '<span class="fnr-badge" title="' + T.avg + ' ' + avg + ' / 5 · ' + n + '">★ <b>' + avg.toFixed(1) + '</b>' +
      '<span class="n">(' + n + ')</span></span>';
  }

  /* 평균 배지를 붙일 곳
     · 목록 카드: .spot[data-id] 의 .spot-h .t
     · 상세 팝업: #placeDlg[data-fn-place] 의 .dlg-h .t  (openPlace 에서 dlg.setAttribute('data-fn-place', id) 한 줄)
     · 기타: <span data-fn-avg="<place-id>"></span>  ← 내용을 배지로 채움 */
  function paint(host, id, map, replaceOnly, hideEmpty) {
    var r = map[id];
    var old = host.querySelector('.fnr-badge');
    /* 목록 카드는 평가가 있을 때만 배지를 붙인다 — 365장 카드마다 "아직 별점이 없습니다"가
       줄을 차지하면 목록이 지저분해진다. 상세 팝업은 빈 상태도 보여 준다. */
    if (!r && hideEmpty) { if (old) old.remove(); return; }
    var html = r ? starText(r.avg, r.n) : starText(0, 0);
    if (old) old.outerHTML = html;
    else if (replaceOnly) host.innerHTML = html;
    else host.insertAdjacentHTML('beforeend', html);
  }

  function refresh() {
    if (!EP) return;
    style();   /* 배지 스타일은 팝업을 열기 전에 목록에서도 필요하다 */
    summary().then(function (map) {
      document.querySelectorAll('.spot[data-id]').forEach(function (el) {
        var host = el.querySelector('.spot-h .t');
        if (host) paint(host, el.getAttribute('data-id'), map, false, true);
      });
      document.querySelectorAll('[data-fn-avg]').forEach(function (el) {
        paint(el, el.getAttribute('data-fn-avg'), map, true);
      });
      var dlg = document.getElementById('placeDlg');
      if (dlg && dlg.open && dlg.getAttribute('data-fn-place')) {
        var h = dlg.querySelector('.dlg-h .t');
        if (h) paint(h, dlg.getAttribute('data-fn-place'), map);
      }
    });
  }

  /* ---------- 작성 팝업 --------------------------------------------------- */
  function open(placeId, placeName, presetStars) {
    if (!EP) return;
    style();
    var d = document.getElementById('fnrDlg');
    if (!d) {
      d = document.createElement('dialog');
      d.id = 'fnrDlg';
      d.innerHTML =
        '<div class="fnr-h"><b>' + T.title + '</b><button type="button" class="fnr-x" aria-label="' + T.close + '">✕</button></div>' +
        '<div class="fnr-b"><p class="fnr-place"></p>' +
        '<div class="fnr-stars" role="group" aria-label="' + T.star + '">' +
        [1, 2, 3, 4, 5].map(function (n) { return '<button type="button" data-v="' + n + '" aria-label="' + n + '">★</button>'; }).join('') +
        '</div><textarea maxlength="200" placeholder="' + T.ph + '"></textarea>' +
        '<div class="fnr-msg" aria-live="polite"></div><ul class="fnr-list"></ul></div>' +
        '<div class="fnr-f"><button type="button" class="fnr-close">' + T.close + '</button>' +
        '<button type="button" class="primary fnr-save">' + T.save + '</button></div>';
      document.body.appendChild(d);
      bind(d);
    }
    d.setAttribute('data-fn-place', placeId);
    d.querySelector('.fnr-place').textContent = placeName || '';
    d.querySelector('textarea').value = '';
    d.querySelector('.fnr-msg').textContent = '';
    d.querySelector('.fnr-msg').className = 'fnr-msg';
    d.querySelector('.fnr-save').disabled = false;
    setStars(d, presetStars || 0);
    d.querySelector('.fnr-stars').setAttribute('data-pick', presetStars || 0);
    d.querySelector('.fnr-list').innerHTML = '';
    if (typeof d.showModal === 'function') { if (!d.open) d.showModal(); } else d.setAttribute('open', '');
    /* 별점 작성 팝업도 열 때마다 맨 위로 (v2.15.1 — 닫혀 있을 때 scrollTop 대입은 먹지 않는다) */
    var resetScroll = function () {
      if (!d.open && !d.hasAttribute('open')) return;
      d.scrollTop = 0;
      var all = d.getElementsByTagName('*');
      for (var i = 0; i < all.length; i++) all[i].scrollTop = 0;
    };
    resetScroll();
    if (typeof requestAnimationFrame === 'function') requestAnimationFrame(function () { resetScroll(); requestAnimationFrame(resetScroll); });
    setTimeout(resetScroll, 80);

    place(placeId).then(function (r) {
      if (!r || !r.ok) return;
      if (r.mine) {
        d.querySelector('.fnr-msg').textContent = T.dup + ' (' + T.mine + ' ★' + r.mine + ')';
        d.querySelector('.fnr-msg').className = 'fnr-msg';
        d.querySelector('.fnr-save').disabled = true;
        setStars(d, r.mine);
      }
      var ul = d.querySelector('.fnr-list');
      ul.innerHTML = (r.reviews || []).slice(0, 8).map(function (v) {
        return '<li><span class="s">' + '★'.repeat(v.r) + '</span>' + esc(v.c || '') + '</li>';
      }).join('');
    }).catch(function () {});
  }

  function esc(s) {
    return String(s || '').replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function setStars(d, v) {
    d.querySelectorAll('.fnr-stars button').forEach(function (b) {
      b.classList.toggle('on', +b.getAttribute('data-v') <= v);
    });
    d.querySelector('.fnr-stars').setAttribute('data-pick', v);
  }

  function bind(d) {
    d.querySelector('.fnr-x').addEventListener('click', function () { close(d); });
    d.querySelector('.fnr-close').addEventListener('click', function () { close(d); });
    d.querySelector('.fnr-stars').addEventListener('click', function (e) {
      var b = e.target.closest('button');
      if (b) setStars(d, +b.getAttribute('data-v'));
    });
    d.querySelector('.fnr-save').addEventListener('click', function () {
      var id = d.getAttribute('data-fn-place');
      var v = +(d.querySelector('.fnr-stars').getAttribute('data-pick') || 0);
      var msg = d.querySelector('.fnr-msg');
      if (!v) { msg.textContent = T.needStar; msg.className = 'fnr-msg'; return; }
      var btn = this; btn.disabled = true;
      msg.textContent = ''; msg.className = 'fnr-msg';
      submit(id, v, d.querySelector('textarea').value.trim()).then(function (r) {
        if (r.ok) {
          msg.textContent = T.done; msg.className = 'fnr-msg ok';
          state.sum = null;
          if (window.FN_RATINGS_ON_SAVE) window.FN_RATINGS_ON_SAVE(id, r.avg, r.n);
          setTimeout(function () { close(d); refresh(); }, 900);
        } else if (r.code === 'already_rated') {
          msg.textContent = T.dup + ' (' + T.mine + ' ★' + r.mine + ')';
          setStars(d, r.mine);
        } else {
          msg.textContent = T.error; btn.disabled = false;
        }
      }).catch(function () { msg.textContent = T.error; btn.disabled = false; });
    });
    d.addEventListener('click', function (e) { if (e.target === d) close(d); });
  }

  function close(d) { if (typeof d.close === 'function') d.close(); else d.removeAttribute('open'); }

  /* POST — CORS 가 막히면 no-cors 로 보내고 결과는 place 조회로 확인 */
  function submit(id, stars, comment) {
    return clientIp().then(function (ip) {
      window.__fnIp = ip;
      var body = { place: id, rating: stars, comment: comment || '', ip: ip, dev: deviceId(),
                   ua: (navigator.userAgent || '').slice(0, 180) };
      var fd = new URLSearchParams();
      Object.keys(body).forEach(function (k) { fd.append(k, body[k]); });
      return fetch(EP, { method: 'POST', body: fd,
        headers: { 'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8' } })
        .then(function (r) { return r.json(); })
        .catch(function () {
          return fetch(EP, { method: 'POST', mode: 'no-cors', body: fd,
            headers: { 'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8' } })
            .then(function () {
              return jsonp({ action: 'place', place: id, ip: ip, dev: deviceId() }).then(function (r) {
                return r && r.mine === stars ? { ok: true, avg: r.avg, n: r.n } : { ok: true };
              });
            });
        });
    });
  }

  /* ---------- 기존 별점 버튼([data-star]) 가로채기 ------------------------ */
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-star],[data-fnr-open]');
    if (!b || !EP) return;
    var id = b.getAttribute('data-star') || b.getAttribute('data-fnr-open');
    if (!id) return;
    e.preventDefault();
    e.stopPropagation();
    var name = '';
    var card = b.closest('.spot[data-id]');
    if (card) { var n = card.querySelector('.spot-h .t b'); if (n) name = n.textContent; }
    var dlg = document.getElementById('placeDlg');
    if (dlg && dlg.open) { var h = dlg.querySelector('h2,h3,.place-h b'); if (h) name = h.textContent; }
    open(id, name, +b.getAttribute('data-v') || 0);
  }, true);

  window.FN_RATINGS = { refresh: refresh, open: open, summary: summary, place: place, submit: submit };

  /* hub.js 는 defer 라 이 파일보다 먼저 실행되어 첫 renderSpots() 때는 FN_RATINGS 가 없다.
     그래서 첫 화면의 평균 배지는 여기서 한 번 그린다. (DOM 이 아직 준비 전이면 기다렸다가) */
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { refresh(); });
  else refresh();
})();
