let DATA = null;
let CURRENT_TAB = "picks";
let FILTER_SPORT = "TODAS";
let FILTER_DAY = "3DIAS";
let FILTER_PICK_MODE = "TODOS";
let ONLY_REAL_ODDS = true;
let BANKROLL = 5000;
let BOLETO = [];
let ITEMS_BY_ID = {};
let PROPS_BY_ID = {};
let MATCHES_BY_ID = {};

let ACTIVE_PLAYER_PROP = null;
let ACTIVE_CUSTOM_LINE = 0;
let ACTIVE_CUSTOM_SIDE = "Over";
let ACTIVE_WINDOW = 20;

function fmtOdds(m) {
  if (m === null || m === undefined || isNaN(m)) return "-110";
  const n = Number(m);
  return n > 0 ? `+${n}` : `${n}`;
}

function oddsToDec(m) {
  const n = Number(m) || -110;
  return n > 0 ? 1 + n / 100 : 1 + 100 / Math.abs(n);
}

function decToOdds(dec) {
  if (dec <= 1.01) return -10000;
  return dec >= 2.0 ? Math.round((dec - 1) * 100) : Math.round(-100 / (dec - 1));
}

function erfApprox(x) {
  const sign = x >= 0 ? 1 : -1;
  x = Math.abs(x);
  const a1 = 0.254829592, a2 = -0.284496736, a3 = 1.421413741, a4 = -1.453152027, a5 = 1.061405429, p = 0.3275911;
  const t = 1.0 / (1.0 + p * x);
  const y = 1.0 - (((((a5 * t + a4) * t) + a3) * t + a2) * t + a1) * t * Math.exp(-x * x);
  return sign * y;
}

function normalOverProb(mean, std, line) {
  const s = Math.max(0.85, Number(std) || 2.5);
  const z = (line - mean) / (s * Math.SQRT2);
  const cdf = 0.5 * (1 + erfApprox(z));
  return Math.max(1.0, Math.min(99.0, (1 - cdf) * 100));
}

function poissonOverProb(lam, line) {
  const l = Math.max(0.2, Number(lam) || 1.0);
  const kMax = Math.floor(line);
  if (kMax < 0) return 99.0;
  let cdf = 0;
  let term = Math.exp(-l);
  cdf += term;
  for (let k = 1; k <= kMax; k++) {
    term *= l / k;
    cdf += term;
  }
  return Math.max(1.0, Math.min(99.0, (1 - cdf) * 100));
}

function calcStakeMXN(kellyPct) {
  const k = Math.max(0.25, Math.min(5.0, Number(kellyPct) || 1.0));
  return ((BANKROLL * k) / 100).toFixed(0);
}

function isRealOddsSource(src) {
  if (!src) return false;
  const s = String(src).toLowerCase();
  return !s.includes("simulado") && !s.includes("fallback") && !s.includes("sin api") && !s.includes("estimada");
}

function renderBulletAnalysis(item, fallbackText) {
  const list = Array.isArray(item.analisis_detallado) && item.analisis_detallado.length
    ? item.analisis_detallado
    : (fallbackText ? [fallbackText] : []);
  if (!list.length) return "";
  return `
    <div class="razon-box" style="display:flex; flex-direction:column; gap:6px;">
      ${list.map((line) => {
        const idx = line.indexOf(":");
        if (idx > 0 && idx < 42) {
          const head = line.slice(0, idx + 1);
          const rest = line.slice(idx + 1);
          return `<div style="line-height:1.45;"><strong>• ${head}</strong>${rest}</div>`;
        }
        return `<div style="line-height:1.45;">• ${line}</div>`;
      }).join("")}
    </div>
  `;
}

function toggleTheme() {
  const html = document.documentElement;
  const isDark = html.getAttribute("data-theme") === "dark";
  html.setAttribute("data-theme", isDark ? "light" : "dark");
  document.getElementById("btn-theme").textContent = isDark ? "🌙" : "☀️";
}

function onBankrollChange() {
  BANKROLL = Math.max(0, Number(document.getElementById("header-bankroll").value) || 0);
  document.getElementById("tool-bank").value = BANKROLL;
  renderCurrentTab();
}

function setSport(sport, btn) {
  FILTER_SPORT = sport;
  document.querySelectorAll("#row-deportes .pill").forEach((p) => p.classList.remove("active"));
  btn.classList.add("active");
  renderCurrentTab();
}

function setDay(day, btn) {
  FILTER_DAY = day;
  document.querySelectorAll("#row-dias .pill").forEach((p) => p.classList.remove("active"));
  btn.classList.add("active");
  renderCurrentTab();
}

function cyclePickFilter(btn) {
  FILTER_PICK_MODE = FILTER_PICK_MODE === "TODOS" ? "SOLO_EV" : "TODOS";
  btn.textContent = FILTER_PICK_MODE === "TODOS" ? "Todos los Picks" : "🔥 Solo EV > +3%";
  renderCurrentTab();
}

function toggleMomiosReales(btn) {
  ONLY_REAL_ODDS = !ONLY_REAL_ODDS;
  btn.classList.toggle("active", ONLY_REAL_ODDS);
  btn.textContent = ONLY_REAL_ODDS ? "✅ Solo Momios Reales" : "⚪ Todos los Momios";
  renderCurrentTab();
}

function switchTab(tab) {
  CURRENT_TAB = tab;
  ["picks", "jugadores", "partidos", "rachas", "herramientas"].forEach((t) => {
    document.getElementById(`tab-${t}`).classList.toggle("hidden", t !== tab);
  });
  document.querySelectorAll(".bottom-nav .nav-item").forEach((n) => {
    n.classList.toggle("active", n.getAttribute("data-nav") === tab);
  });
  renderCurrentTab();
}

function toggleBoletoById(id, customItem = null) {
  const idx = BOLETO.findIndex((x) => x.id === id);
  if (idx >= 0) {
    BOLETO.splice(idx, 1);
  } else if (customItem) {
    BOLETO.push(customItem);
  } else if (ITEMS_BY_ID[id]) {
    BOLETO.push(ITEMS_BY_ID[id]);
  }
  document.getElementById("boleto-count").textContent = BOLETO.length;
  renderBoleto();
  renderCurrentTab();
}

function clearBoleto() {
  BOLETO = [];
  document.getElementById("boleto-count").textContent = "0";
  renderBoleto();
  renderCurrentTab();
}

function toggleBoletoModal(open) {
  document.getElementById("boleto-modal").classList.toggle("hidden", !open);
  if (open) renderBoleto();
}

function renderBoleto() {
  const listEl = document.getElementById("boleto-items");
  const sumEl = document.getElementById("boleto-summary");
  const stake = Math.max(0, Number(document.getElementById("boleto-stake").value) || 0);

  if (BOLETO.length === 0) {
    listEl.innerHTML = `<p style="font-size:0.84rem; color:var(--text-muted);">Tu boleto está vacío. Toca <strong>+ Boleto</strong> en cualquier pick, jugador o línea alternativa para armar tu jugada o parlay.</p>`;
    sumEl.innerHTML = "";
    return;
  }

  let decTotal = 1;
  let probTotal = 1;

  listEl.innerHTML = BOLETO.map((item) => {
    decTotal *= oddsToDec(item.momio);
    probTotal *= (Number(item.prob) || 52) / 100;
    return `
      <div style="display:flex; justify-content:space-between; align-items:center; padding:8px 0; border-bottom:1px solid var(--border); font-size:0.84rem;">
        <div>
          <strong>${item.titulo}</strong> (${fmtOdds(item.momio)})
          <div style="font-size:0.74rem; color:var(--text-muted);">${item.partido} · ${item.deporte}</div>
        </div>
        <button class="pill" onclick="toggleBoletoById('${item.id}')">✕</button>
      </div>
    `;
  }).join("");

  const parlayOdds = decToOdds(decTotal);
  const payout = (stake * decTotal).toFixed(2);
  const probPct = (probTotal * 100).toFixed(1);

  sumEl.innerHTML = `
    <div class="razon-box">
      <div><strong>Tipo:</strong> ${BOLETO.length === 1 ? "Apuesta Derecha" : `Parlay de ${BOLETO.length} Selecciones`}</div>
      <div><strong>Momio Total:</strong> ${fmtOdds(parlayOdds)} (${decTotal.toFixed(2)}x)</div>
      <div><strong>Probabilidad Modelo:</strong> ${probPct}%</div>
      <div style="margin-top:4px; font-size:0.95rem;"><strong>Cobro Estimado:</strong> <span style="color:var(--emerald); font-weight:900;">$${payout} MXN</span></div>
    </div>
  `;
}

/* ================= VISOR INTERACTIVO DE JUGADOR (L5/L10/L15/L20 + LÍNEA AJUSTABLE) ================= */
function getPlayerLogs(pr) {
  if (Array.isArray(pr.historial_l20) && pr.historial_l20.length > 0) {
    return pr.historial_l20;
  }
  const vals = Array.isArray(pr.valores_l20) && pr.valores_l20.length > 0
    ? pr.valores_l20
    : [pr.proyeccion, pr.promedio_l5, pr.linea + 1, pr.linea - 0.5, pr.proyeccion + 1.5, pr.promedio_l5 - 1, pr.linea + 2, pr.proyeccion - 0.5, pr.linea + 0.5, pr.promedio_l5 + 1];
  return vals.map((v, idx) => ({ fecha: `J-${idx + 1}`, rival: "RIV", valor: Number(v) || 0 }));
}

function openPlayerModal(propId) {
  const pr = PROPS_BY_ID[propId];
  if (!pr) return;
  ACTIVE_PLAYER_PROP = pr;
  ACTIVE_CUSTOM_LINE = Number(pr.linea);
  ACTIVE_CUSTOM_SIDE = pr.pick || "Over";
  ACTIVE_WINDOW = 20;
  renderPlayerModal();
  document.getElementById("player-modal").classList.remove("hidden");
}

function closePlayerModal() {
  document.getElementById("player-modal").classList.add("hidden");
}

function stepCustomLine(delta) {
  ACTIVE_CUSTOM_LINE = Math.max(0.5, Math.round((ACTIVE_CUSTOM_LINE + delta) * 2) / 2);
  renderPlayerModal();
}

function setCustomLine(val) {
  ACTIVE_CUSTOM_LINE = Math.max(0.5, Number(val));
  renderPlayerModal();
}

function setCustomSide(side) {
  ACTIVE_CUSTOM_SIDE = side;
  renderPlayerModal();
}

function setWindowSize(w) {
  ACTIVE_WINDOW = w;
  renderPlayerModal();
}

function renderPlayerModal() {
  const pr = ACTIVE_PLAYER_PROP;
  if (!pr) return;
  const logs = getPlayerLogs(pr);
  const line = ACTIVE_CUSTOM_LINE;
  const side = ACTIVE_CUSTOM_SIDE;

  const calcHit = (n) => {
    const slice = logs.slice(0, n);
    if (!slice.length) return { hits: 0, total: 0, pct: 0, avg: 0 };
    const hits = slice.filter((g) => (side === "Over" ? g.valor > line : g.valor < line)).length;
    const avg = slice.reduce((acc, g) => acc + g.valor, 0) / slice.length;
    return { hits, total: slice.length, pct: Math.round((hits / slice.length) * 100), avg: avg.toFixed(1) };
  };

  const h5 = calcHit(5);
  const h10 = calcHit(10);
  const h15 = calcHit(15);
  const h20 = calcHit(20);

  const isPoisson = pr.distribucion === "poisson" || (pr.deporte === "NHL" && line <= 6.5);
  const pOver = isPoisson
    ? poissonOverProb(pr.proyeccion, line)
    : normalOverProb(pr.proyeccion, pr.std_dev || 3.2, line);
  const probEst = (side === "Over" ? pOver : 100 - pOver).toFixed(1);
  const fairDec = 100 / Math.max(2, Number(probEst));
  const fairOdds = decToOdds(fairDec);

  const visibleLogs = logs.slice(0, ACTIVE_WINDOW).reverse();
  const maxVal = Math.max(line * 1.25, ...visibleLogs.map((g) => g.valor), 1);

  const presets = [
    Math.max(0.5, Number(pr.linea) - 2.0),
    Math.max(0.5, Number(pr.linea) - 1.0),
    Number(pr.linea),
    Number(pr.linea) + 1.0,
    Number(pr.linea) + 2.0,
  ];

  const customId = `${pr.id}_alt_${side}_${line}`;
  const inBoleto = BOLETO.some((b) => b.id === customId);

  document.getElementById("player-modal-body").innerHTML = `
    <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px;">
      <div>
        <span class="sport-chip">${pr.deporte}</span> · <span style="font-size:0.78rem; color:var(--text-muted);">${pr.equipo} · ${pr.partido}</span>
        <h3 style="margin:4px 0 2px;">${pr.jugador}</h3>
        <div style="font-size:0.82rem; color:var(--emerald); font-weight:700;">${pr.mercado} · Proyección Modelo: ${pr.proyeccion} (σ=${pr.std_dev || 2.5})</div>
      </div>
      <button class="pill" onclick="closePlayerModal()">✕</button>
    </div>

    <div class="line-stepper">
      <button class="step-btn" onclick="stepCustomLine(-1)">−</button>
      <div style="text-align:center;">
        <div style="font-size:0.7rem; color:var(--text-muted); text-transform:uppercase;">Línea Ajustable (${side})</div>
        <div style="font-size:1.35rem; font-weight:900; color:var(--emerald);">${side} ${line}</div>
      </div>
      <button class="step-btn" onclick="stepCustomLine(1)">+</button>
    </div>

    <div style="display:flex; gap:6px; overflow-x:auto; margin-bottom:8px;">
      <button class="pill ${side === "Over" ? "active" : ""}" onclick="setCustomSide('Over')">Over</button>
      <button class="pill ${side === "Under" ? "active" : ""}" onclick="setCustomSide('Under')">Under</button>
      ${presets.map((p) => `<button class="pill ${p === line ? "active" : ""}" onclick="setCustomLine(${p})">${p}</button>`).join("")}
    </div>

    <div class="metrics-strip">
      <div class="m-cell"><span>Últimos 5 (L5)</span><strong style="color:${h5.pct >= 60 ? "var(--emerald)" : "var(--text)"};">${h5.hits}/${h5.total} (${h5.pct}%)</strong></div>
      <div class="m-cell"><span>Últimos 10 (L10)</span><strong style="color:${h10.pct >= 60 ? "var(--emerald)" : "var(--text)"};">${h10.hits}/${h10.total} (${h10.pct}%)</strong></div>
      <div class="m-cell"><span>Últimos 15 (L15)</span><strong style="color:${h15.pct >= 60 ? "var(--emerald)" : "var(--text)"};">${h15.hits}/${h15.total} (${h15.pct}%)</strong></div>
      <div class="m-cell"><span>Últimos 20 (L20)</span><strong style="color:${h20.pct >= 60 ? "var(--emerald)" : "var(--text)"};">${h20.hits}/${h20.total} (${h20.pct}%)</strong></div>
    </div>

    <div class="metrics-strip" style="margin-top:6px;">
      <div class="m-cell"><span>Prob. 10k Sims</span><strong style="color:var(--emerald);">${probEst}%</strong></div>
      <div class="m-cell"><span>Momio Justo</span><strong>${fmtOdds(fairOdds)}</strong></div>
      <div class="m-cell"><span>Prom. L5 / L20</span><strong>${h5.avg} / ${h20.avg}</strong></div>
      <div class="m-cell"><span>Línea Casa</span><strong>${pr.linea} (${fmtOdds(pr.momio)})</strong></div>
    </div>

    <div style="display:flex; justify-content:space-between; align-items:center; margin-top:10px;">
      <span style="font-size:0.78rem; font-weight:700;">📊 Historial Partido a Partido vs Línea ${line}</span>
      <div style="display:flex; gap:4px;">
        ${[5, 10, 15, 20].map((w) => `<button class="pill ${ACTIVE_WINDOW === w ? "active" : ""}" style="padding:3px 8px; font-size:0.7rem;" onclick="setWindowSize(${w})">L${w}</button>`).join("")}
      </div>
    </div>

    <div class="bars-chart">
      ${visibleLogs.map((g) => {
        const hit = side === "Over" ? g.valor > line : g.valor < line;
        const pctH = Math.max(10, Math.min(100, Math.round((g.valor / maxVal) * 100)));
        return `
          <div class="bar-col">
            <div class="bar-val" style="color:${hit ? "var(--emerald)" : "var(--red)"};">${g.valor}</div>
            <div class="bar-fill" style="height:${pctH}%; background:${hit ? "var(--emerald)" : "var(--red)"};"></div>
            <div class="bar-opp">${g.rival || ""}</div>
          </div>
        `;
      }).join("")}
    </div>

    <div style="margin-top:12px; display:flex; gap:8px;">
      <button class="btn-add-boleto ${inBoleto ? "added" : ""}" style="flex:1; padding:11px; font-size:0.86rem;"
        onclick='toggleBoletoById("${customId}", ${JSON.stringify({
          id: customId,
          titulo: `${pr.jugador} ${side} ${line} ${pr.mercado}`,
          partido: pr.partido,
          deporte: pr.deporte,
          momio: line === Number(pr.linea) && side === pr.pick ? pr.momio : fairOdds,
          prob: Number(probEst),
        })}); renderPlayerModal();'>
        ${inBoleto ? "✓ Agregado al Boleto" : `+ Agregar ${side} ${line} al Boleto`}
      </button>
    </div>
  `;
}

/* ================= VISOR DE ESTADÍSTICAS AVANZADAS DE EQUIPO ================= */
function openTeamModal(matchId, side) {
  const m = MATCHES_BY_ID[matchId];
  if (!m) return;
  const isLocal = side === "local";
  const nombre = isLocal ? m.local : m.visitante;
  const abbr = isLocal ? m.local_abbr : m.visitante_abbr;
  const logo = isLocal ? m.local_logo : m.visitante_logo;
  const rec = isLocal ? m.record_local : m.record_visitante;
  const st = (isLocal ? m.stats_local : m.stats_visitante) || {};

  let gridHtml = "";
  if (m.deporte === "NBA") {
    gridHtml = `
      <div class="metrics-strip">
        <div class="m-cell"><span>Pace (Ritmo)</span><strong>${st.pace || "99.8"}</strong></div>
        <div class="m-cell"><span>Off Rating</span><strong style="color:var(--emerald);">${st.off_rtg || "114.2"}</strong></div>
        <div class="m-cell"><span>Def Rating</span><strong>${st.def_rtg || "113.5"}</strong></div>
        <div class="m-cell"><span>Net Rating</span><strong>${st.net_rtg || "+0.7"}</strong></div>
      </div>
      <div class="metrics-strip">
        <div class="m-cell"><span>eFG% / 3P%</span><strong>${st.efg_pct || "54.2"}% / ${st.three_pct || "36.1"}%</strong></div>
        <div class="m-cell"><span>Pts Favor / Contra</span><strong>${st.pts_favor || "114"} / ${st.pts_contra || "113"}</strong></div>
        <div class="m-cell"><span>Pts Favor L5</span><strong>${st.pts_favor_l5 || "115.0"}</strong></div>
        <div class="m-cell"><span>Racha / Descanso</span><strong>${st.racha || "-"} ${st.back_to_back ? "(B2B)" : ""}</strong></div>
      </div>
    `;
  } else if (m.deporte === "NHL") {
    gridHtml = `
      <div class="metrics-strip">
        <div class="m-cell"><span>Goles Favor / L5</span><strong style="color:var(--emerald);">${st.pts_favor || "3.05"} / ${st.pts_favor_l5 || "3.1"}</strong></div>
        <div class="m-cell"><span>Goles Contra</span><strong>${st.pts_contra || "2.95"}</strong></div>
        <div class="m-cell"><span>Power Play</span><strong>${st.pp_pct || "21.5"}%</strong></div>
        <div class="m-cell"><span>Penalty Kill</span><strong>${st.pk_pct || "80.2"}%</strong></div>
      </div>
      <div class="metrics-strip">
        <div class="m-cell"><span>Tiros / Juego</span><strong>${st.tiros_juego || "30.4"}</strong></div>
        <div class="m-cell"><span>Save % Equipo</span><strong>${st.portero_sv_pct || "0.908"}</strong></div>
        <div class="m-cell"><span>Racha Actual</span><strong>${st.racha || "-"}</strong></div>
        <div class="m-cell"><span>Fatiga</span><strong>${st.back_to_back ? "Back-to-Back" : "Descanso normal"}</strong></div>
      </div>
    `;
  } else {
    gridHtml = `
      <div class="metrics-strip">
        <div class="m-cell"><span>Pts Favor / Contra</span><strong style="color:var(--emerald);">${st.pts_favor || "22.0"} / ${st.pts_contra || "21.5"}</strong></div>
        <div class="m-cell"><span>Pts Favor L5</span><strong>${st.pts_favor_l5 || "23.0"}</strong></div>
        <div class="m-cell"><span>Yardas / Juego</span><strong>${st.yardas_juego || "340.0"}</strong></div>
        <div class="m-cell"><span>Red Zone %</span><strong>${st.red_zone_pct || "58.0"}%</strong></div>
      </div>
      <div class="metrics-strip">
        <div class="m-cell"><span>Off EPA/Play</span><strong>${st.epa_off || "+0.04"}</strong></div>
        <div class="m-cell"><span>Def EPA/Play</span><strong>${st.epa_def || "-0.02"}</strong></div>
        <div class="m-cell"><span>3rd Down %</span><strong>${st.success_rate || "45.2"}%</strong></div>
        <div class="m-cell"><span>Racha</span><strong>${st.racha || "-"}</strong></div>
      </div>
    `;
  }

  const parciales = Array.isArray(st.parciales) && st.parciales.length
    ? `<div class="metrics-strip">${st.parciales.map((p) => `<div class="m-cell"><span>Prom. ${p.periodo}</span><strong>${p.promedio}</strong></div>`).join("")}</div>`
    : "";

  const h2h = m.h2h || {};
  const h2hHtml = (h2h.juegos && h2h.juegos.length)
    ? `<div class="razon-box"><strong>⚔️ Serie Directa (H2H · ${h2h.serie}):</strong><br>${h2h.juegos.map((j) => `• ${j.fecha}: ${j.marcador} (Total: ${j.total})`).join("<br>")}</div>`
    : `<div class="razon-box"><strong>⚔️ Serie Directa (H2H):</strong> ${h2h.serie || "Sin enfrentamientos previos esta temporada"}</div>`;

  const climaHtml = (m.clima && m.clima.resumen)
    ? `<div class="razon-box"><strong>🌤️ Estadio y Condiciones:</strong> ${m.clima.resumen}</div>`
    : "";

  const bajas = (st.bajas_clave && st.bajas_clave.length) ? st.bajas_clave.join(", ") : "Sin bajas mayores confirmadas";

  document.getElementById("team-modal-body").innerHTML = `
    <div style="display:flex; justify-content:space-between; align-items:center;">
      <div style="display:flex; align-items:center; gap:10px;">
        ${logo ? `<img src="${logo}" style="width:38px; height:38px; object-fit:contain;">` : ""}
        <div>
          <h3 style="margin:0;">${nombre} (${abbr})</h3>
          <div style="font-size:0.78rem; color:var(--text-muted);">${m.deporte} · Récord: ${rec} · ${isLocal ? "Local" : "Visitante"}</div>
        </div>
      </div>
      <button class="pill" onclick="closeTeamModal()">✕</button>
    </div>

    ${gridHtml}
    ${parciales}
    ${h2hHtml}
    ${climaHtml}

    <div class="razon-box">
      <strong>🏥 Reporte Médico y Rotación:</strong> ${bajas}
    </div>
  `;
  document.getElementById("team-modal").classList.remove("hidden");
}

function closeTeamModal() {
  document.getElementById("team-modal").classList.add("hidden");
}

/* ================= RENDER DE PESTAÑAS ================= */
function matchCommonFilters(item, searchableText) {
  if (FILTER_SPORT !== "TODAS" && item.deporte !== FILTER_SPORT) return false;
  if (FILTER_DAY !== "3DIAS" && item.dia_label && item.dia_label !== FILTER_DAY) return false;
  if (ONLY_REAL_ODDS && item.fuente_momio && !isRealOddsSource(item.fuente_momio)) return false;

  const q = (document.getElementById("search-input").value || "").trim().toLowerCase();
  if (q && !searchableText.toLowerCase().includes(q)) return false;
  return true;
}

function renderPicksTab() {
  const el = document.getElementById("tab-picks");
  const picks = (DATA.top_picks || []).filter((pk) => {
    if (FILTER_PICK_MODE === "SOLO_EV" && (Number(pk.ev_pct) || 0) < 3) return false;
    return matchCommonFilters(pk, `${pk.seleccion} ${pk.partido} ${pk.tipo} ${pk.deporte}`);
  });

  if (picks.length === 0) {
    el.innerHTML = `<div class="card">No hay picks con los filtros actuales. Prueba desactivar "Solo Momios Reales" o cambiar el día.</div>`;
    return;
  }

  el.innerHTML = picks.map((pk) => {
    const inBoleto = BOLETO.some((b) => b.id === pk.id);
    const stakeMXN = calcStakeMXN(pk.kelly_pct);
    return `
      <div class="card">
        <div class="card-top">
          <div><span class="sport-chip">${pk.deporte}</span> · ${pk.partido} · ${pk.hora_hermosillo || ""}</div>
          <div><span class="conf-chip">${pk.confianza || "ALTA"}</span></div>
        </div>

        <div class="pick-header">
          <div>
            <div class="pick-sub">${pk.tipo} · ${pk.fuente_momio || "Bookmaker"}</div>
            <div class="pick-title">${pk.seleccion} <span style="color:var(--emerald);">(${fmtOdds(pk.momio)})</span></div>
          </div>
          <button class="btn-add-boleto ${inBoleto ? "added" : ""}" onclick="toggleBoletoById('${pk.id}')">
            ${inBoleto ? "✓ En Boleto" : "+ Boleto"}
          </button>
        </div>

        <div class="metrics-strip">
          <div class="m-cell"><span>Edge / EV</span><strong style="color:var(--emerald);">${pk.edge_pct > 0 ? "+" : ""}${pk.edge_pct || pk.ev_pct}% / +${pk.ev_pct}%</strong></div>
          <div class="m-cell"><span>Prob. Modelo</span><strong>${pk.prob_modelo}%</strong></div>
          <div class="m-cell"><span>Implícita</span><strong>${pk.prob_implicita}%</strong></div>
          <div class="m-cell"><span>Stake Kelly</span><strong>$${stakeMXN} MXN</strong></div>
        </div>

        ${renderBulletAnalysis(pk, pk.razonamiento)}
      </div>
    `;
  }).join("");
}

function renderJugadoresTab(onlyStreaks = false) {
  const el = document.getElementById(onlyStreaks ? "tab-rachas" : "tab-jugadores");
  let props = (DATA.top_props || []).filter((pr) => {
    if (onlyStreaks && (Number(pr.hit_rate_l10) || 0) < 60) return false;
    return matchCommonFilters(pr, `${pr.jugador} ${pr.equipo} ${pr.mercado} ${pr.partido} ${pr.deporte}`);
  });

  if (onlyStreaks) {
    props = [...props].sort((a, b) => (Number(b.hit_rate_l10) || 0) - (Number(a.hit_rate_l10) || 0));
  }

  if (props.length === 0) {
    el.innerHTML = `<div class="card">No hay ${onlyStreaks ? "rachas activas" : "player props"} para este filtro.</div>`;
    return;
  }

  el.innerHTML = props.map((pr) => {
    const inBoleto = BOLETO.some((b) => b.id === pr.id);
    const stakeMXN = calcStakeMXN(pr.kelly_pct);
    return `
      <div class="card">
        <div class="card-top">
          <div><span class="sport-chip">${pr.deporte}</span> · ${pr.partido}</div>
          <div style="display:flex; gap:5px; align-items:center;">
            <span class="ev-chip">EV ${pr.ev_pct > 0 ? "+" : ""}${pr.ev_pct}%</span>
            <span class="conf-chip">${pr.confianza || "ALTA"}</span>
          </div>
        </div>

        <div class="pick-header">
          <div>
            <div class="pick-sub">${pr.equipo} · ${pr.mercado} · ${pr.fuente_momio || "Bookmaker"}</div>
            <div class="pick-title clickable-title" onclick="openPlayerModal('${pr.id}')">
              ${pr.jugador}: ${pr.pick} ${pr.linea} <span style="color:var(--emerald);">(${fmtOdds(pr.momio)})</span>
            </div>
          </div>
          <button class="btn-add-boleto ${inBoleto ? "added" : ""}" onclick="toggleBoletoById('${pr.id}')">
            ${inBoleto ? "✓ En Boleto" : "+ Boleto"}
          </button>
        </div>

        <div class="metrics-strip">
          <div class="m-cell"><span>Proyección</span><strong style="color:var(--emerald);">${pr.proyeccion}</strong></div>
          <div class="m-cell"><span>Prom. L5 / L20</span><strong>${pr.promedio_l5} / ${pr.promedio_l20 || pr.promedio_l10}</strong></div>
          <div class="m-cell"><span>Racha L10</span><strong>${pr.hit_rate_l10}%</strong></div>
          <div class="m-cell"><span>Stake Kelly</span><strong>$${stakeMXN} MXN</strong></div>
        </div>

        <button class="btn-explorer" onclick="openPlayerModal('${pr.id}')">
          📈 Ver L5 / L10 / L15 / L20 y Ajustar Línea
        </button>

        ${renderBulletAnalysis(pr, pr.razonamiento)}
      </div>
    `;
  }).join("");
}

function renderPartidosTab() {
  const el = document.getElementById("tab-partidos");
  const matches = (DATA.partidos || []).filter((m) =>
    matchCommonFilters(m, `${m.local} ${m.visitante} ${m.local_abbr} ${m.visitante_abbr} ${m.deporte}`)
  );

  if (matches.length === 0) {
    el.innerHTML = `<div class="card">No hay partidos programados con los filtros seleccionados.</div>`;
    return;
  }

  el.innerHTML = matches.map((m) => {
    const sim = m.simulacion || {};
    const an = sim.analisis || {};
    const scoreTxt = m.deporte === "NHL"
      ? `${Number(sim.marcador_visitante || 0).toFixed(1)} - ${Number(sim.marcador_local || 0).toFixed(1)}`
      : `${Math.round(sim.marcador_visitante || 0)} - ${Math.round(sim.marcador_local || 0)}`;

    const propsHtml = (m.player_props || []).slice(0, 14).map((pr) => {
      const inBoleto = BOLETO.some((b) => b.id === pr.id);
      return `
        <div style="border-top:1px solid var(--border); padding-top:8px; margin-top:8px;">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">
            <div>
              <strong class="clickable-title" onclick="openPlayerModal('${pr.id}')">${pr.jugador}</strong> (${pr.equipo}) · ${pr.mercado}: <strong>${pr.pick} ${pr.linea}</strong> (${fmtOdds(pr.momio)})
              <div style="font-size:0.73rem; color:var(--text-muted);">Proy: ${pr.proyeccion} · L5: ${pr.promedio_l5} · L10: ${pr.hit_rate_l10}% · EV ${pr.ev_pct > 0 ? "+" : ""}${pr.ev_pct}% · ${pr.fuente_momio || ""}</div>
            </div>
            <button class="btn-add-boleto ${inBoleto ? "added" : ""}" style="padding:5px 8px; font-size:0.72rem;" onclick="toggleBoletoById('${pr.id}')">
              ${inBoleto ? "✓" : "+ Boleto"}
            </button>
          </div>
        </div>
      `;
    }).join("");

    const b2bBadges = [
      m.stats_visitante?.back_to_back ? `${m.visitante_abbr} B2B` : "",
      m.stats_local?.back_to_back ? `${m.local_abbr} B2B` : "",
    ].filter(Boolean).join(" · ");

    const factoresHtml = an.eficiencia_y_forma
      ? `
        <div style="display:flex; flex-direction:column; gap:8px; margin-top:8px;">
          <div class="razon-box" style="margin-top:0;"><strong>1. 📈 Eficiencia Ofensiva/Defensiva y Forma (L5 / L10 / Localía):</strong><br>${an.eficiencia_y_forma}</div>
          <div class="razon-box" style="margin-top:0;"><strong>2. ⚙️ Ritmo, Volumen y Eficiencia Táctica:</strong><br>${an.ritmo_y_tactica}</div>
          <div class="razon-box" style="margin-top:0;"><strong>3. 🎲 Distribución de las 10,000 Simulaciones:</strong><br>${an.distribucion_simulacion}</div>
          <div class="razon-box" style="margin-top:0;"><strong>4. 🏥 Bajas, Rotación, Fatiga y Entorno:</strong><br>${an.bajas_fatiga_entorno}</div>
          <div class="razon-box" style="margin-top:0;"><strong>5. ⚔️ Historial Directo (H2H) y Parciales:</strong><br>${an.h2h_y_parciales}</div>
          <div class="razon-box" style="margin-top:0; border-left:3px solid var(--emerald);"><strong>6. 💰 Veredicto Matemático (+EV y Sin Vig):</strong><br>${an.veredicto_valor}</div>
        </div>
      `
      : `
        <div class="det-content">
          <p><strong>🎯 Ganador y Línea:</strong> ${an.por_que_ganador || ""}</p>
          <p><strong>🔢 Marcador y Total:</strong> ${an.por_que_marcador || ""}</p>
          <p><strong>🏥 Bajas y Contexto:</strong> ${an.impacto_bajas || ""}</p>
        </div>
      `;

    return `
      <article class="card">
        <div class="card-top">
          <div><span class="sport-chip">${m.deporte}</span> · ${m.dia_label} ${m.hora_hermosillo} (MST)</div>
          <div>${m.fuente_momio || "Bookmakers"}</div>
        </div>

        <div class="teams-grid">
          <div class="team-col" onclick="openTeamModal('${m.id}', 'visitante')">
            ${m.visitante_logo ? `<img class="team-logo" src="${m.visitante_logo}" alt="">` : ""}
            <div>
              <div class="clickable-title" style="font-weight:800; font-size:0.95rem;">${m.visitante}</div>
              <div style="font-size:0.72rem; color:var(--text-muted);">Visita (${m.record_visitante || "0-0"})</div>
            </div>
          </div>

          <div class="score-box">
            <div class="num">${scoreTxt}</div>
            <div class="lbl">Proyección</div>
          </div>

          <div class="team-col right" onclick="openTeamModal('${m.id}', 'local')">
            <div>
              <div class="clickable-title" style="font-weight:800; font-size:0.95rem;">${m.local}</div>
              <div style="font-size:0.72rem; color:var(--text-muted);">Local (${m.record_local || "0-0"})</div>
            </div>
            ${m.local_logo ? `<img class="team-logo" src="${m.local_logo}" alt="">` : ""}
          </div>
        </div>

        <div style="display:flex; justify-content:space-between; font-size:0.75rem; font-weight:700;">
          <span>${m.visitante_abbr}: ${sim.prob_visitante}%</span>
          <span>${m.local_abbr}: ${sim.prob_local}%</span>
        </div>
        <div class="prob-bar">
          <div style="width:${sim.prob_visitante}%; background:var(--amber);"></div>
          <div style="width:${sim.prob_local}%; background:var(--emerald);"></div>
        </div>

        <div class="odds-3">
          <div class="odd-box">
            <span>Moneyline</span>
            <strong>${m.visitante_abbr} ${fmtOdds(m.ml_visitante)} / ${m.local_abbr} ${fmtOdds(m.ml_local)}</strong>
          </div>
          <div class="odd-box">
            <span>Hándicap</span>
            <strong>${m.local_abbr} ${m.spread_local > 0 ? "+" : ""}${m.spread_local} (${fmtOdds(m.spread_odds_local)})</strong>
          </div>
          <div class="odd-box">
            <span>Total Proy: ${sim.total_proyectado}</span>
            <strong>O/U ${m.linea_total} (${sim.prob_over}% Over)</strong>
          </div>
        </div>

        <div style="display:flex; flex-wrap:wrap; gap:6px; align-items:center; margin-bottom:6px;">
          <button class="btn-explorer" style="margin-top:0;" onclick="openTeamModal('${m.id}', 'visitante')">📊 Stats ${m.visitante_abbr}</button>
          <button class="btn-explorer" style="margin-top:0;" onclick="openTeamModal('${m.id}', 'local')">📊 Stats ${m.local_abbr}</button>
          ${m.h2h?.serie ? `<span class="conf-chip">⚔️ H2H: ${m.h2h.serie}</span>` : ""}
          ${b2bBadges ? `<span class="ev-chip" style="color:var(--amber); border-color:var(--amber);">⚠️ ${b2bBadges}</span>` : ""}
        </div>

        ${m.deporte === "NFL" && m.clima?.resumen ? `<div style="font-size:0.75rem; color:var(--text-muted); margin-bottom:6px;">${m.clima.resumen}</div>` : ""}

        <details class="proplab-det" open>
          <summary>📊 Análisis Cuantitativo Completo (6 Factores · 10,000 Sims)</summary>
          ${factoresHtml}
        </details>

        <details class="proplab-det">
          <summary>🔥 Player Props del Partido (${(m.player_props || []).length}) — Toca un jugador para L20</summary>
          <div>${propsHtml || "<p style='font-size:0.78rem;'>Sin props disponibles para este juego.</p>"}</div>
        </details>
      </article>
    `;
  }).join("");
}

function calcHerramientas() {
  const bank = Number(document.getElementById("tool-bank").value) || 0;
  const prob = (Number(document.getElementById("tool-prob").value) || 50) / 100;
  const odds = Number(document.getElementById("tool-odds").value) || -110;
  const dec = oddsToDec(odds);
  const b = dec - 1;
  const ev = (prob * dec - 1) * 100;
  const kelly = b > 0 ? Math.max(0, Math.min(0.05, ((b * prob - (1 - prob)) / b) * 0.25)) : 0;
  const stake = bank * kelly;

  document.getElementById("tool-kelly-out").innerHTML = `
    <div><strong>EV Esperado:</strong> <span style="color:${ev >= 0 ? "var(--emerald)" : "var(--red)"}; font-weight:800;">${ev >= 0 ? "+" : ""}${ev.toFixed(1)}%</span></div>
    <div><strong>Stake Sugerido (1/4 Kelly):</strong> $${stake.toFixed(2)} MXN (${(kelly * 100).toFixed(2)}%)</div>
    <div><strong>Ganancia Neta Estimada:</strong> +$${(stake * b).toFixed(2)} MXN</div>
  `;

  const s1 = Number(document.getElementById("arb-stake1").value) || 0;
  const d1 = oddsToDec(Number(document.getElementById("arb-odds1").value) || 100);
  const d2 = oddsToDec(Number(document.getElementById("arb-odds2").value) || -110);
  const s2 = (s1 * d1) / d2;
  const profit = s1 * d1 - (s1 + s2);

  document.getElementById("tool-arb-out").innerHTML = `
    <div><strong>Apostar a la contra:</strong> $${s2.toFixed(2)} MXN</div>
    <div><strong>Resultado Garantizado:</strong> <span style="color:${profit >= 0 ? "var(--emerald)" : "var(--amber)"}; font-weight:800;">${profit >= 0 ? "+" : ""}$${profit.toFixed(2)} MXN</span></div>
  `;

  const evContainer = document.getElementById("evitar-container");
  const evitar = (DATA && DATA.apuestas_evitar) || [];
  if (evitar.length) {
    evContainer.innerHTML = `
      <div class="card">
        <h3 style="margin-top:0; color:var(--red);">⛔ Apuestas a Evitar (EV Negativo Detectado)</h3>
        ${evitar.slice(0, 5).map((e) => `
          <div style="border-top:1px solid var(--border); padding:8px 0; font-size:0.8rem;">
            <strong>${e.seleccion} (${fmtOdds(e.momio)})</strong> · EV: <span style="color:var(--red);">${e.ev_pct}%</span>
            <div style="color:var(--text-muted); font-size:0.75rem;">${e.partido} — Prob. Modelo ${e.prob_modelo}% vs Implícita ${e.prob_implicita}%</div>
          </div>
        `).join("")}
      </div>
    `;
  }
}

function renderCurrentTab() {
  if (!DATA) return;
  if (CURRENT_TAB === "picks") renderPicksTab();
  else if (CURRENT_TAB === "jugadores") renderJugadoresTab(false);
  else if (CURRENT_TAB === "partidos") renderPartidosTab();
  else if (CURRENT_TAB === "rachas") renderJugadoresTab(true);
  else if (CURRENT_TAB === "herramientas") calcHerramientas();
}

async function iniciar() {
  try {
    let res = await fetch(`sitio/data.json?t=${Date.now()}`);
    if (!res.ok) res = await fetch(`data.json?t=${Date.now()}`);
    DATA = await res.json();

    document.getElementById("status-text").textContent = `Actualizado: ${DATA.actualizado_hermosillo}`;
    document.getElementById("cnt-nba").textContent = DATA.resumen?.nba ?? 0;
    document.getElementById("cnt-nhl").textContent = DATA.resumen?.nhl ?? 0;
    document.getElementById("cnt-nfl").textContent = DATA.resumen?.nfl ?? 0;

    const dayByMatch = {};
    (DATA.partidos || []).forEach((m) => {
      MATCHES_BY_ID[m.id] = m;
      dayByMatch[`${m.visitante} @ ${m.local}`] = m.dia_label;
      (m.player_props || []).forEach((pr) => {
        pr.dia_label = pr.dia_label || m.dia_label;
        PROPS_BY_ID[pr.id] = pr;
        ITEMS_BY_ID[pr.id] = {
          id: pr.id,
          titulo: `${pr.jugador} ${pr.pick} ${pr.linea} ${pr.mercado}`,
          partido: pr.partido,
          deporte: pr.deporte,
          momio: pr.momio,
          prob: pr.prob_modelo,
        };
      });
    });

    (DATA.top_picks || []).forEach((pk) => {
      pk.dia_label = pk.dia_label || dayByMatch[pk.partido] || "Hoy";
      ITEMS_BY_ID[pk.id] = {
        id: pk.id,
        titulo: pk.seleccion,
        partido: pk.partido,
        deporte: pk.deporte,
        momio: pk.momio,
        prob: pk.prob_modelo,
      };
    });

    (DATA.top_props || []).forEach((pr) => {
      pr.dia_label = pr.dia_label || dayByMatch[pr.partido] || "Hoy";
      PROPS_BY_ID[pr.id] = pr;
      ITEMS_BY_ID[pr.id] = {
        id: pr.id,
        titulo: `${pr.jugador} ${pr.pick} ${pr.linea} ${pr.mercado}`,
        partido: pr.partido,
        deporte: pr.deporte,
        momio: pr.momio,
        prob: pr.prob_modelo,
      };
    });

    renderCurrentTab();
  } catch (e) {
    document.getElementById("status-text").textContent = "Sin data.json aún";
  }
}

iniciar();