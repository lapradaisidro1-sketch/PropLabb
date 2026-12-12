let DATA = null;
let FILTRO_DEPORTE = "TODOS";
let FILTRO_DIA = "TODOS";
let TAB_ACTUAL = "partidos";
let PARLAY = [];

function formatMomio(m) {
  if (m === null || m === undefined) return "-110";
  return m > 0 ? `+${m}` : `${m}`;
}

function momioADecimal(m) {
  if (!m || m === 0) return 1.91;
  return m > 0 ? 1 + m / 100 : 1 + 100 / Math.abs(m);
}

function decimalAMomio(dec) {
  if (dec <= 1.01) return -10000;
  if (dec >= 2.0) return Math.round((dec - 1) * 100);
  return Math.round(-100 / (dec - 1));
}

function toggleTheme() {
  const html = document.documentElement;
  const next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
  html.setAttribute("data-theme", next);
}

function cambiarTab(tab, btn) {
  TAB_ACTUAL = tab;
  document.querySelectorAll(".nav-tabs .btn").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");

  ["partidos", "picks", "props", "herramientas"].forEach((t) => {
    document.getElementById(`vista-${t}`).classList.toggle("hidden", t !== tab);
  });

  document.getElementById("filtros-bar").classList.toggle("hidden", tab === "herramientas");
  renderTodo();
}

function filtrarDeporte(dep, btn) {
  FILTRO_DEPORTE = dep;
  btn.parentElement.querySelectorAll("button").forEach((b) => {
    if (["Todos", "🏀 NBA", "🏒 NHL", "🏈 NFL"].includes(b.textContent.trim())) {
      b.classList.remove("active");
    }
  });
  btn.classList.add("active");
  renderTodo();
}

function filtrarDia(dia, btn) {
  FILTRO_DIA = dia;
  btn.parentElement.querySelectorAll("button").forEach((b) => {
    if (["Hoy + Mañana", "Hoy", "Mañana"].includes(b.textContent.trim())) {
      b.classList.remove("active");
    }
  });
  btn.classList.add("active");
  renderTodo();
}

function agregarAParlay(id, seleccion, partido, momio, prob) {
  if (PARLAY.some((p) => p.id === id)) return;
  PARLAY.push({ id, seleccion, partido, momio, prob });
  document.getElementById("stat-parlay").textContent = PARLAY.length;
  renderParlay();
}

function quitarDeParlay(id) {
  PARLAY = PARLAY.filter((p) => p.id !== id);
  document.getElementById("stat-parlay").textContent = PARLAY.length;
  renderParlay();
}

function limpiarParlay() {
  PARLAY = [];
  document.getElementById("stat-parlay").textContent = "0";
  renderParlay();
}

function renderPartidos() {
  const cont = document.getElementById("vista-partidos");
  if (!DATA || !DATA.partidos) {
    cont.innerHTML = `<div class="card">No hay partidos disponibles en este momento.</div>`;
    return;
  }

  const lista = DATA.partidos.filter((p) => {
    const okDep = FILTRO_DEPORTE === "TODOS" || p.deporte === FILTRO_DEPORTE;
    const okDia = FILTRO_DIA === "TODOS" || p.dia_label === FILTRO_DIA;
    return okDep && okDia;
  });

  if (lista.length === 0) {
    cont.innerHTML = `<div class="card">Sin partidos para el filtro seleccionado (${FILTRO_DEPORTE} · ${FILTRO_DIA}).</div>`;
    return;
  }

  cont.innerHTML = lista
    .map((p) => {
      const sim = p.simulacion || {};
      const an = sim.analisis || {
        por_que_ganador: "Simulación basada en eficiencia ofensiva/defensiva de la temporada.",
        por_que_marcador: "Ritmo proyectado según promedios recientes de ambos equipos.",
        impacto_bajas: "Ajuste aplicado según el reporte oficial de lesiones.",
      };

      const propsHtml = (p.player_props || [])
        .slice(0, 6)
        .map(
          (pr) => `
          <div class="prop-item">
            <div class="prop-top">
              <div>
                <strong>${pr.jugador}</strong> (${pr.equipo}) · <span>${pr.mercado}</span>
              </div>
              <div style="display:flex; gap:5px; align-items:center;">
                <span class="badge-conf">${pr.confianza}</span>
                <span class="badge-ev">${pr.pick} ${pr.linea} (${formatMomio(pr.momio)}) · EV ${pr.ev_pct > 0 ? "+" : ""}${pr.ev_pct}%</span>
                <button class="btn" style="padding:3px 7px; font-size:0.72rem;"
                  onclick="agregarAParlay('${pr.id}', '${pr.jugador} ${pr.pick} ${pr.linea} ${pr.mercado}', '${pr.partido}', ${pr.momio}, ${pr.prob_modelo})">+Parlay</button>
              </div>
            </div>
            <div class="prop-metrics">
              Proyección: <strong>${pr.proyeccion}</strong> · Prom L5: ${pr.promedio_l5} · Acierto L10: ${pr.hit_rate_l10}% · Def. Rival: #${pr.rank_defensa_rival}
            </div>
            ${pr.razonamiento ? `<p class="prop-razon">💡 <strong>Por qué:</strong> ${pr.razonamiento}</p>` : ""}
          </div>
        `
        )
        .join("");

      return `
        <article class="card">
          <div class="match-head">
            <div><span class="tag-sport">${p.deporte}</span> · ${p.dia_label} ${p.hora_hermosillo} (HMO)</div>
            <div>${p.fuente_momio}</div>
          </div>

          <div class="teams-row">
            <div class="team-box">
              <div class="team-name">${p.visitante}</div>
              <div class="team-rec">Visita · Récord ${p.record_visitante}</div>
            </div>

            <div class="score-pill">
              <div class="proj">${Math.round(sim.marcador_visitante || 0)} - ${Math.round(sim.marcador_local || 0)}</div>
              <div class="sub">Marcador Proyectado</div>
            </div>

            <div class="team-box right">
              <div class="team-name">${p.local}</div>
              <div class="team-rec">Local · Récord ${p.record_local}</div>
            </div>
          </div>

          <div class="prob-bar-wrap">
            <div class="prob-labels">
              <span>${p.visitante_abbr}: ${sim.prob_visitante}%</span>
              <span>${p.local_abbr}: ${sim.prob_local}%</span>
            </div>
            <div class="prob-bar">
              <div class="prob-fill-vis" style="width:${sim.prob_visitante}%"></div>
              <div class="prob-fill-loc" style="width:${sim.prob_local}%"></div>
            </div>
          </div>

          <div class="odds-grid">
            <div class="odd-cell">
              <span>Moneyline</span>
              <strong>${p.visitante_abbr} ${formatMomio(p.ml_visitante)} / ${p.local_abbr} ${formatMomio(p.ml_local)}</strong>
            </div>
            <div class="odd-cell">
              <span>Hándicap</span>
              <strong>${p.local_abbr} ${p.spread_local > 0 ? "+" : ""}${p.spread_local} (${formatMomio(p.spread_odds_local)})</strong>
            </div>
            <div class="odd-cell">
              <span>Total Proy: ${sim.total_proyectado}</span>
              <strong>O/U ${p.linea_total} (${sim.prob_over}% Over)</strong>
            </div>
          </div>

          <details class="proplab-analisis" open>
            <summary>📊 ¿Por qué esta predicción? (Análisis del Modelo)</summary>
            <div class="analisis-body">
              <p><strong>🎯 Ganador y Línea:</strong> ${an.por_que_ganador}</p>
              <p><strong>🔢 Marcador y Total:</strong> ${an.por_que_marcador}</p>
              <p><strong>🏥 Bajas y Rotación:</strong> ${an.impacto_bajas}</p>
            </div>
          </details>

          <details class="proplab-analisis" style="margin-top:8px;">
            <summary>🔥 Player Props y Razonamiento (${(p.player_props || []).length} jugadores)</summary>
            <div>
              ${propsHtml || "<p style='font-size:0.8rem;'>Sin props disponibles para este encuentro.</p>"}
            </div>
          </details>
        </article>
      `;
    })
    .join("");
}

function renderPicks() {
  const cont = document.getElementById("vista-picks");
  if (!DATA || !DATA.top_picks) return;

  const lista = DATA.top_picks.filter((pk) => FILTRO_DEPORTE === "TODOS" || pk.deporte === FILTRO_DEPORTE);

  if (lista.length === 0) {
    cont.innerHTML = `<div class="card">No hay picks +EV para ${FILTRO_DEPORTE}.</div>`;
    return;
  }

  cont.innerHTML = lista
    .map(
      (pk) => `
      <div class="card">
        <div class="match-head">
          <div><span class="tag-sport">${pk.deporte}</span> · ${pk.partido} · ${pk.hora_hermosillo}</div>
          <div><span class="badge-conf">${pk.confianza}</span></div>
        </div>
        <div class="prop-top">
          <div>
            <div style="font-size:0.75rem; color:var(--text-muted);">${pk.tipo}</div>
            <strong style="font-size:1rem;">${pk.seleccion} (${formatMomio(pk.momio)})</strong>
          </div>
          <div style="display:flex; gap:6px; align-items:center;">
            <span class="badge-ev">EV ${pk.ev_pct > 0 ? "+" : ""}${pk.ev_pct}% · Kelly ${pk.kelly_pct}%</span>
            <button class="btn" onclick="agregarAParlay('${pk.id}', '${pk.seleccion}', '${pk.partido}', ${pk.momio}, ${pk.prob_modelo})">+Parlay</button>
          </div>
        </div>
        <div class="prop-metrics">
          Prob. Modelo: <strong>${pk.prob_modelo}%</strong> vs Implícita Casa: ${pk.prob_implicita}% · Fuente: ${pk.fuente_momio}
        </div>
        ${pk.razonamiento ? `<p class="prop-razon">💡 <strong>Análisis del Pick:</strong> ${pk.razonamiento}</p>` : ""}
      </div>
    `
    )
    .join("");
}

function renderProps() {
  const cont = document.getElementById("vista-props");
  if (!DATA || !DATA.top_props) return;

  const lista = DATA.top_props.filter((pr) => FILTRO_DEPORTE === "TODOS" || pr.deporte === FILTRO_DEPORTE);

  if (lista.length === 0) {
    cont.innerHTML = `<div class="card">No hay player props disponibles para ${FILTRO_DEPORTE}.</div>`;
    return;
  }

  cont.innerHTML = lista
    .map(
      (pr) => `
      <div class="card">
        <div class="match-head">
          <div><span class="tag-sport">${pr.deporte}</span> · ${pr.partido}</div>
          <div><span class="badge-conf">${pr.confianza}</span></div>
        </div>
        <div class="prop-top">
          <div>
            <strong>${pr.jugador}</strong> (${pr.equipo}) · <span>${pr.mercado}</span>
          </div>
          <div style="display:flex; gap:6px; align-items:center;">
            <span class="badge-ev">${pr.pick} ${pr.linea} (${formatMomio(pr.momio)}) · EV ${pr.ev_pct > 0 ? "+" : ""}${pr.ev_pct}%</span>
            <button class="btn" onclick="agregarAParlay('${pr.id}', '${pr.jugador} ${pr.pick} ${pr.linea} ${pr.mercado}', '${pr.partido}', ${pr.momio}, ${pr.prob_modelo})">+Parlay</button>
          </div>
        </div>
        <div class="prop-metrics">
          Proyección: <strong>${pr.proyeccion}</strong> · Prom L5: ${pr.promedio_l5} · Acierto L10: ${pr.hit_rate_l10}% · Def. Rival: #${pr.rank_defensa_rival} · Kelly: ${pr.kelly_pct}%
        </div>
        ${pr.razonamiento ? `<p class="prop-razon">💡 <strong>Por qué esta predicción:</strong> ${pr.razonamiento}</p>` : ""}
      </div>
    `
    )
    .join("");
}

function calcularKellyMXN() {
  const bank = parseFloat(document.getElementById("calc-bankroll").value) || 0;
  const prob = (parseFloat(document.getElementById("calc-prob").value) || 50) / 100;
  const momio = parseInt(document.getElementById("calc-momio").value, 10) || -110;

  const dec = momioADecimal(momio);
  const b = dec - 1;
  const q = 1 - prob;
  const evPct = (prob * dec - 1) * 100;
  const kellyFull = b > 0 ? (b * prob - q) / b : 0;
  const kellyQuarter = Math.max(0, Math.min(0.05, kellyFull * 0.25));
  const stakeMXN = bank * kellyQuarter;
  const gananciaNeta = stakeMXN * b;

  document.getElementById("calc-resultado").innerHTML = `
    <p style="margin:0 0 6px;"><strong>Expected Value (EV):</strong> <span style="color:${evPct >= 0 ? "var(--green)" : "var(--red)"}; font-weight:700;">${evPct >= 0 ? "+" : ""}${evPct.toFixed(1)}%</span></p>
    <p style="margin:0 0 6px;"><strong>Stake Sugerido (0.25x Kelly):</strong> $${stakeMXN.toFixed(2)} MXN (${(kellyQuarter * 100).toFixed(2)}% del bankroll)</p>
    <p style="margin:0;"><strong>Ganancia Neta Potencial:</strong> +$${gananciaNeta.toFixed(2)} MXN (Cobro total: $${(stakeMXN + gananciaNeta).toFixed(2)} MXN)</p>
  `;
}

function renderParlay() {
  const cont = document.getElementById("parlay-lista");
  const stake = parseFloat(document.getElementById("parlay-stake").value) || 0;

  if (PARLAY.length === 0) {
    cont.innerHTML = `<p style="font-size:0.82rem; color:var(--text-muted);">Agrega picks o player props con el botón <strong>+Parlay</strong>.</p>`;
    return;
  }

  let cuotaTotal = 1.0;
  let probCombinada = 1.0;

  const itemsHtml = PARLAY.map((item) => {
    cuotaTotal *= momioADecimal(item.momio);
    probCombinada *= item.prob / 100;
    return `
      <div style="display:flex; justify-content:space-between; align-items:center; padding:6px 0; border-bottom:1px solid var(--border); font-size:0.82rem;">
        <div>
          <strong>${item.seleccion}</strong> (${formatMomio(item.momio)})
          <div style="font-size:0.72rem; color:var(--text-muted);">${item.partido}</div>
        </div>
        <button class="btn" style="padding:3px 8px;" onclick="quitarDeParlay('${item.id}')">✕</button>
      </div>
    `;
  }).join("");

  const momioParlay = decimalAMomio(cuotaTotal);
  const cobro = stake * cuotaTotal;
  const probPct = (probCombinada * 100).toFixed(1);

  cont.innerHTML = `
    ${itemsHtml}
    <div class="proplab-analisis" style="margin-top:10px;">
      <p style="margin:0 0 4px;"><strong>Momio Combinado:</strong> ${formatMomio(momioParlay)} (${cuotaTotal.toFixed(2)}x)</p>
      <p style="margin:0 0 4px;"><strong>Probabilidad Conjunta Modelo:</strong> ${probPct}%</p>
      <p style="margin:0;"><strong>Cobro Estimado:</strong> <span style="color:var(--green); font-weight:800;">$${cobro.toFixed(2)} MXN</span></p>
    </div>
  `;
}

function renderTodo() {
  if (!DATA) return;
  renderPartidos();
  renderPicks();
  renderProps();
  calcularKellyMXN();
  renderParlay();
}

async function iniciar() {
  try {
    let resp = await fetch(`sitio/data.json?t=${Date.now()}`);
    if (!resp.ok) {
      resp = await fetch(`data.json?t=${Date.now()}`);
    }
    DATA = await resp.json();

    document.getElementById("meta-updated").textContent = `Actualizado: ${DATA.actualizado_hermosillo}`;
    document.getElementById("meta-source").textContent = DATA.odds_api_activa
      ? "Momios: Bookmakers en Vivo (sin ESPN BET)"
      : "Momios: Modelo Cuantitativo + ESPN";

    document.getElementById("stat-partidos").textContent = DATA.resumen.total_partidos;
    document.getElementById("stat-picks").textContent = DATA.resumen.total_picks;
    document.getElementById("stat-props").textContent = DATA.resumen.total_props;

    renderTodo();
  } catch (err) {
    document.getElementById("meta-updated").textContent = "Error cargando sitio/data.json.";
  }
}

iniciar();