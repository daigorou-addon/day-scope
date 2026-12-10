/* 今日は何の日スコープ */
(function () {
  "use strict";
  var DOW = ["日", "月", "火", "水", "木", "金", "土"];
  var ZODIAC = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"];
  var CACHE = {}, ROKUYO = {};  /* ROKUYO は10年ごと {10年の先頭年: {日付: ...}} */

  /* テーマ切替（MLB/Sumo と同じ方式：今のテーマのマークを出す） */
  var themeBtn = document.getElementById("themeBtn");
  function syncThemeBtn() {
    var th = document.documentElement.getAttribute("data-theme") || "dark";
    themeBtn.textContent = th === "dark" ? "☾" : "☀";
  }
  themeBtn.addEventListener("click", function () {
    var th = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", th);
    try { localStorage.setItem("dayscope_theme", th); } catch (e) {}
    syncThemeBtn();
  });
  syncThemeBtn();

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  /* 表示する月のデータだけを読み込む（data/m1.json 〜 m12.json） */
  function loadMonth(m) {
    if (CACHE[m]) return Promise.resolve(CACHE[m]);
    return fetch("data/m" + m + ".json").then(function (r) {
      if (!r.ok) throw new Error("data/m" + m + ".json の読み込みに失敗しました");
      return r.json();
    }).then(function (j) { CACHE[m] = j; return j; });
  }

  /* 六曜・旧暦は10年ごとのファイル（data/rokuyo/YYYY0.json）。無い年代は空のまま */
  function loadRokuyo(y) {
    var dec = Math.floor(y / 10) * 10;
    if (ROKUYO[dec]) return Promise.resolve(ROKUYO[dec]);
    return fetch("data/rokuyo/" + dec + ".json")
      .then(function (r) { return r.ok ? r.json() : {}; })
      .catch(function () { return {}; })
      .then(function (d) { ROKUYO[dec] = d; return d; });
  }

  function isLeap(y) {
    return (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;
  }

  function yearLabel(y) {
    if (y === null || y === undefined) return "";
    return y < 0 ? "紀元前" + (-y) + "年" : y + "年";
  }

  function yearsAgoBadge(y, dispYear) {
    if (y === null || y === undefined) return "";
    var n = y > 0 ? dispYear - y : dispYear + (-y) - 1;
    if (n === 0) return '<span class="badge">今年</span>';
    if (n < 0) return "";
    return '<span class="badge">' + n + "年前</span>";
  }

  function renderList(el, items, htmlFn) {
    if (!items || !items.length) {
      el.innerHTML = '<div class="empty">この日の記録はありません。</div>';
      return;
    }
    el.innerHTML = '<ul class="items">' + items.map(htmlFn).join("") + "</ul>";
  }

  function show(month, day, year) {
    var key = month + "-" + day;
    var data = (CACHE[month] || {})[key];
    var title = document.getElementById("dateTitle");
    var meta = document.getElementById("dateMeta");
    if (!data) {
      title.textContent = month + "月" + day + "日";
      meta.textContent = "データがありません。";
      return;
    }
    /* 曜日計算（うるう日は直近のうるう年で計算） */
    var yForDow = year;
    var dt = new Date(yForDow, month - 1, day);
    if (dt.getMonth() !== month - 1 || dt.getDate() !== day) {
      yForDow = 2028;
      dt = new Date(yForDow, month - 1, day);
    }
    title.innerHTML = year + "年" + month + "月" + day + "日" +
      ' <span class="dow">（' + DOW[dt.getDay()] + "）</span>";

    var parts = [];
    var iso = year + "-" + ("0" + month).slice(-2) + "-" + ("0" + day).slice(-2);
    var rk = (ROKUYO[Math.floor(year / 10) * 10] || {})[iso];
    if (rk) {
      parts.push('六曜: <span class="rokuyo">' + esc(rk.rokuyo) + "</span>");
      parts.push("旧暦" + esc(rk.lunar));
    }
    parts.push(year + "年は" + ZODIAC[(year - 4) % 12] + "年");
    meta.innerHTML = parts.join(" ・ ");

    renderList(document.getElementById("annivCard"), data.anniversaries, function (t) {
      return "<li>" + esc(t) + "</li>";
    });
    renderList(document.getElementById("eventsCard"), data.events, function (e) {
      return "<li>" +
        (e.year !== null ? '<span class="yr">' + esc(yearLabel(e.year)) + "</span>" +
          yearsAgoBadge(e.year, year) : "") +
        esc(e.text) + "</li>";
    });
    renderList(document.getElementById("birthsCard"), data.births, function (b) {
      return "<li>" +
        (b.year !== null ? '<span class="yr">' + esc(yearLabel(b.year)) + "</span>" : "") +
        esc(b.text) + "</li>";
    });
    renderList(document.getElementById("deathsCard"), data.deaths, function (d) {
      return "<li>" +
        (d.year !== null ? '<span class="yr">' + esc(yearLabel(d.year)) + "</span>" : "") +
        esc(d.text) + "</li>";
    });

    var picker = document.getElementById("datePick");
    picker.value = iso;
    var url = new URL(window.location.href);
    url.searchParams.set("d", month + "-" + day);
    history.replaceState(null, "", url);
    document.title = month + "月" + day + "日は何の日？｜今日は何の日スコープ";
  }

  /* 誕生日・忌日のタブ切り替え */
  function selectTab(which) {
    var births = which === "births";
    document.getElementById("tabBirths").setAttribute("aria-selected", births ? "true" : "false");
    document.getElementById("tabDeaths").setAttribute("aria-selected", births ? "false" : "true");
    document.getElementById("birthsCard").hidden = !births;
    document.getElementById("deathsCard").hidden = births;
  }
  document.getElementById("tabBirths").addEventListener("click", function () { selectTab("births"); });
  document.getElementById("tabDeaths").addEventListener("click", function () { selectTab("deaths"); });

  var cur = null;
  var calY = null, calM = null; /* カレンダーが表示している月 */

  function renderCalendar() {
    if (calY === null || !cur) return;
    document.getElementById("calTitle").textContent = calY + "年" + calM + "月";
    var firstDow = new Date(calY, calM - 1, 1).getDay();
    var dim = new Date(calY, calM, 0).getDate();
    var now = new Date();
    var ty = now.getFullYear(), tm = now.getMonth() + 1, td = now.getDate();
    var html = "", day = 1;
    for (var w = 0; w < 6 && day <= dim; w++) {
      html += "<tr>";
      for (var c = 0; c < 7; c++) {
        if ((w === 0 && c < firstDow) || day > dim) {
          html += "<td></td>";
        } else {
          var cls = "cal-day";
          if (c === 0) cls += " sun";
          if (c === 6) cls += " sat";
          if (calY === ty && calM === tm && day === td) cls += " today";
          if (calY === cur.y && calM === cur.m && day === cur.d) cls += " sel";
          html += '<td><button type="button" class="' + cls + '" data-day="' + day + '">' + day + "</button></td>";
          day++;
        }
      }
      html += "</tr>";
    }
    var body = document.getElementById("calBody");
    body.innerHTML = html;
    var btns = body.querySelectorAll("button.cal-day");
    for (var i = 0; i < btns.length; i++) {
      btns[i].addEventListener("click", function () {
        go(calM, parseInt(this.getAttribute("data-day"), 10), calY);
      });
    }
  }

  function shiftMonth(n) {
    var dt = new Date(calY, calM - 1 + n, 1);
    calY = dt.getFullYear();
    calM = dt.getMonth() + 1;
    renderCalendar();
  }
  document.getElementById("calPrev").addEventListener("click", function () { shiftMonth(-1); });
  document.getElementById("calNext").addEventListener("click", function () { shiftMonth(1); });

  function go(month, day, year) {
    /* 平年に2月29日が指定されたら、次のうるう年にする */
    if (month === 2 && day === 29) {
      while (!isLeap(year)) year++;
    }
    var me = { m: month, d: day, y: year };
    cur = me;
    calY = year;
    calM = month;
    renderCalendar();
    return Promise.all([loadMonth(month), loadRokuyo(year)]).then(function () {
      if (cur === me) show(month, day, year);
    }).catch(function (e) {
      if (cur === me) {
        document.getElementById("dateMeta").textContent = "データの読み込みに失敗しました: " + e.message;
      }
    });
  }
  function shift(days) {
    var base = new Date(cur.y, cur.m - 1, cur.d);
    base.setDate(base.getDate() + days);
    go(base.getMonth() + 1, base.getDate(), base.getFullYear());
  }

  document.getElementById("prevBtn").addEventListener("click", function () { shift(-1); });
  document.getElementById("nextBtn").addEventListener("click", function () { shift(1); });
  document.getElementById("todayBtn").addEventListener("click", function () {
    var n = new Date();
    go(n.getMonth() + 1, n.getDate(), n.getFullYear());
  });
  document.getElementById("datePick").addEventListener("change", function () {
    if (!this.value) return;
    var p = this.value.split("-");
    go(parseInt(p[1], 10), parseInt(p[2], 10), parseInt(p[0], 10));
  });

  (function () {
    var now = new Date();
    var m = now.getMonth() + 1, d = now.getDate(), y = now.getFullYear();
    var q = new URLSearchParams(window.location.search).get("d");
    var mm = q && q.match(/^(\d{1,2})-(\d{1,2})$/);
    if (mm) {
      var qm = parseInt(mm[1], 10), qd = parseInt(mm[2], 10);
      if (qm >= 1 && qm <= 12) {
        return loadMonth(qm).then(function (data) {
          if (data[qm + "-" + qd]) { m = qm; d = qd; }
          return go(m, d, y);
        });
      }
    }
    return go(m, d, y);
  })().catch(function (e) {
    document.getElementById("dateMeta").textContent = "データの読み込みに失敗しました: " + e.message;
  });
})();
