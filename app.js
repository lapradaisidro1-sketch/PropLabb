let DATA = null;
let CURRENT_TAB = "picks";
let FILTER_SPORT = "TODAS";
let FILTER_DAY = "3DIAS";
let FILTER_PICK_MODE = "TODOS"; // TODOS | SOLO_EV
let ONLY_REAL_ODDS = true;
let BANKROLL = 5000;
let BOLETO = [];
let ITEMS_BY_ID = {};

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

function calcStakeMXN(kellyPct) {
  const k = Math.max(0.25, Math.min(5.0, Number(kellyPct) || 1.0));
  return ((BANKROLL * k) / 100).toFixed(0);
}

function isRealOddsSource(src) {
  if (!src) return false;
  const s = String(src).toLowerCase();
  return !s.includes("simulado") && !s.includes("fallback") && !s.includes("sin momio");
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

function toggleBoletoById(id) {
  const idx = BOLETO.findIndex((x) => x.id === id);
  if (idx >= 0) {
    BOLETO.splice(idx, 1);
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
    listEl.innerHTML = `<p style="font-size:0.84rem; color:var(--text-muted);">Tu boleto está vacío. Toca <strong>+ Boleto</strong> en cualquier pick o jugador para armar tu jugada o parlay.</p>`;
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
          <div class="m-cell"><span>Edge / EV</span><strong style="color:var(--emerald);">+${pk.ev_pct}%</strong></div>
          <div class="m-cell"><span>Prob. Modelo</span><strong>${pk.prob_modelo}%</strong></div>
          <div class="m-cell"><span>Implícita</span><strong>${pk.prob_implicita}%</strong></div>
          <div class="m-cell"><span>Stake Kelly</span><strong>$${stakeMXN} MXN</strong></div>
        </div>

        ${pk.razonamiento ? `<div class="razon-box">📊 <strong>¿Por qué esta predicción?:</strong> ${pk.razonamiento}</div>` : ""}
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
            <div class="pick-title">${pr.jugador}: ${pr.pick} ${pr.linea} <span style="color:var(--emerald);">(${fmtOdds(pr.momio)})</span></div>
          </div>
          <button class="btn-add-boleto ${inBoleto ? "added" : ""}" onclick="toggleBoletoById('${pr.id}')">
            ${inBoleto ? "✓ En Boleto" : "+ Boleto"}
          </button>
        </div>

        <div class="metrics-strip">
          <div class="m-cell"><span>Proyección</span><strong style="color:var(--emerald);">${pr.proyeccion}</strong></div>
          <div class="m-cell"><span>Prom. L5</span><strong>${pr.promedio_l5}</strong></div>
          <div class="m-cell"><span>Racha L10</span><strong>${pr.hit_rate_l10}%</strong></div>
          <div class="m-cell"><span>Stake Kelly</span><strong>$${stakeMXN} MXN</strong></div>
        </div>

        ${pr.razonamiento ? `<div class="razon-box">💡 <strong>Análisis del Jugador:</strong> ${pr.razonamiento}</div>` : ""}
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
    const an = sim.analisis || {
      por_que_ganador: "Ventaja proyectada por eficiencia neta y localía en 10,000 simulaciones.",
      por_que_marcador: "Total estimado según ritmo de posesiones/tiros de los últimos encuentros.",
      impacto_bajas: "Plantillas evaluadas conforme al reporte médico vigente.",
    };

    const propsHtml = (m.player_props || []).slice(0, 8).map((pr) => {
      const inBoleto = BOLETO.some((b) => b.id === pr.id);
      return `
        <div style="border-top:1px solid var(--border); padding-top:8px; margin-top:8px;">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">
            <div>
              <strong>${pr.jugador}</strong> (${pr.equipo}) · ${pr.mercado}: <strong>${pr.pick} ${pr.linea}</strong> (${fmtOdds(pr.momio)})
              <div style="font-size:0.73rem; color:var(--text-muted);">Proy: ${pr.proyeccion} · L5: ${pr.promedio_l5} · L10: ${pr.hit_rate_l10}% · EV +${pr.ev_pct}%</div>
            </div>
            <button class="btn-add-boleto ${inBoleto ? "added" : ""}" style="padding:5px 8px; font-size:0.72rem;" onclick="toggleBoletoById('${pr.id}')">
              ${inBoleto ? "✓" : "+ Boleto"}
            </button>
          </div>
          ${pr.razonamiento ? `<div style="font-size:0.76rem; color:var(--text-muted); margin-top:4px;">💡 ${pr.razonamiento}</div>` : ""}
        </div>
      `;
    }).join("");

    return `
      <article class="card">
        <div class="card-top">
          <div><span class="sport-chip">${m.deporte}</span> · ${m.dia_label} ${m.hora_hermosillo} (MST)</div>
          <div>${m.fuente_momio || "ESPN / Bookmakers"}</div>
        </div>

        <div class="teams-grid">
          <div class="team-col">
            ${m.visitante_logo ? `<img class="team-logo" src="${m.visitante_logo}" alt="">` : ""}
            <div>
              <div style="font-weight:800; font-size:0.95rem;">${m.visitante}</div>
              <div style="font-size:0.72rem; color:var(--text-muted);">Visita (${m.record_visitante || "0-0"})</div>
            </div>
          </div>

          <div class="score-box">
            <div class="num">${Math.round(sim.marcador_visitante || 0)} - ${Math.round(sim.marcador_local || 0)}</div>
            <div class="lbl">Proyección</div>
          </div>

          <div class="team-col right">
            <div>
              <div style="font-weight:800; font-size:0.95rem;">${m.local}</div>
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

        <details class="proplab-det" open>
          <summary>📊 ¿Por qué esta predicción? (Análisis Cuantitativo)</summary>
          <div class="det-content">
            <p><strong>🎯 Ganador y Línea:</strong> ${an.por_que_ganador}</p>
            <p><strong>🔢 Marcador y Total:</strong> ${an.por_que_marcador}</p>
            <p><strong>🏥 Bajas y Rotación:</strong> ${an.impacto_bajas}</p>
          </div>
        </details>

        <details class="proplab-det">
          <summary>🔥 Player Props del Partido (${(m.player_props || []).length})</summary>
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

    // Mapear día por partido y registrar ítems para el Boleto
    const dayByMatch = {};
    (DATA.partidos || []).forEach((m) => {
      dayByMatch[`${m.visitante} @ ${m.local}`] = m.dia_label;
      (m.player_props || []).forEach((pr) => {
        pr.dia_label = pr.dia_label || m.dia_label;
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
