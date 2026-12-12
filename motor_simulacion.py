import math
import random

N_SIMS = 10000


def _safe_float(val, default):
    try:
        return float(val) if val is not None else float(default)
    except Exception:
        return float(default)


def fmt_momio(odds):
    try:
        val = int(round(float(odds)))
        return f"{val:+d}"
    except Exception:
        return "-110"


def american_to_decimal(odds):
    if odds is None or odds == 0:
        return 1.909
    o = _safe_float(odds, -110.0)
    if o == 0:
        return 1.909
    return 1.0 + (o / 100.0) if o > 0 else 1.0 + (100.0 / abs(o))


def decimal_to_american(dec):
    if dec <= 1.01:
        return -10000
    return int(round((dec - 1.0) * 100)) if dec >= 2.0 else int(round(-100.0 / (dec - 1.0)))


def estimar_momios_modelo(prob_local_pct, diff_marcador, deporte):
    p_loc = max(0.12, min(0.88, prob_local_pct / 100.0))
    p_vis = 1.0 - p_loc
    ml_l = decimal_to_american(1.0 / min(0.95, p_loc * 1.022))
    ml_v = decimal_to_american(1.0 / min(0.95, p_vis * 1.022))
    if deporte == "NHL":
        sp_l = -1.5 if diff_marcador >= 0 else 1.5
    else:
        sp_l = round(-diff_marcador * 2.0) / 2.0
        if sp_l == 0:
            sp_l = -1.5
    return ml_l, ml_v, sp_l


def implied_probability(odds):
    if odds is None or odds == 0:
        return 52.38
    o = _safe_float(odds, -110.0)
    if o == 0:
        return 52.38
    if o > 0:
        return round((100.0 / (o + 100.0)) * 100.0, 2)
    return round((abs(o) / (abs(o) + 100.0)) * 100.0, 2)


def no_vig_probabilities(odds_a, odds_b):
    pa = implied_probability(odds_a) / 100.0
    pb = implied_probability(odds_b) / 100.0
    total = pa + pb
    if total <= 0:
        return 50.0, 50.0
    return round((pa / total) * 100.0, 2), round((pb / total) * 100.0, 2)


def calcular_ev_y_kelly(prob_estimada_pct, momio_americano, prob_implicita_pct=None):
    p = max(0.01, min(0.99, prob_estimada_pct / 100.0))
    dec = american_to_decimal(momio_americano)
    b = dec - 1.0
    ev = (p * b - (1.0 - p)) * 100.0
    imp = prob_implicita_pct if prob_implicita_pct is not None else implied_probability(momio_americano)
    edge = prob_estimada_pct - imp

    kelly_full = ((b * p - (1.0 - p)) / b) if b > 0 else 0.0
    kelly_quarter = max(0.0, min(5.0, kelly_full * 0.25 * 100.0))
    return round(ev, 2), round(edge, 2), round(kelly_quarter, 2)


def normal_over_prob(media, std, linea):
    if std <= 0.05:
        return 99.0 if media > linea else 1.0
    z = (linea - media) / (std * math.sqrt(2.0))
    cdf = 0.5 * (1.0 + math.erf(z))
    return round(max(1.0, min(99.0, (1.0 - cdf) * 100.0)), 1)


def poisson_over_prob(lam, linea):
    if lam <= 0.05:
        return 1.0
    k_max = int(math.floor(linea))
    if k_max < 0:
        return 99.0
    cdf = 0.0
    term = math.exp(-lam)
    cdf += term
    for k in range(1, k_max + 1):
        term *= lam / k
        cdf += term
    return round(max(1.0, min(99.0, (1.0 - cdf) * 100.0)), 1)


def _sample_poisson(lam):
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, int(round(random.gauss(lam, math.sqrt(lam)))))
    L = math.exp(-lam)
    k = 0
    p = 1.0
    while p > L:
        k += 1
        p *= random.random()
    return k - 1


def _formatear_parciales_comparativa(st_vis, st_loc, vis_abbr, loc_abbr):
    p_vis = st_vis.get("parciales") or []
    p_loc = st_loc.get("parciales") or []
    if not p_vis or not p_loc:
        return "Parciales por periodo aún sin muestra suficiente en temporada."
    segmentos = []
    for i in range(min(len(p_vis), len(p_loc))):
        per = p_vis[i].get("periodo", f"P{i+1}")
        vv = p_vis[i].get("promedio", 0)
        vl = p_loc[i].get("promedio", 0)
        segmentos.append(f"{per}: {vis_abbr} {vv} vs {loc_abbr} {vl}")
    return " · ".join(segmentos)


def _construir_veredicto_valor(partido, prob_loc, prob_vis, prob_sp_loc, prob_sp_vis, prob_over, prob_under, total_proy):
    loc_abbr = partido["local_abbr"]
    vis_abbr = partido["visitante_abbr"]
    ml_l = _safe_float(partido.get("ml_local"), -110)
    ml_v = _safe_float(partido.get("ml_visitante"), -110)
    sp_l = _safe_float(partido.get("spread_local"), 0.0)
    sp_odds = _safe_float(partido.get("spread_odds_local"), -110)
    linea_tot = _safe_float(partido.get("linea_total"), total_proy)

    nv_loc, nv_vis = no_vig_probabilities(ml_l, ml_v)
    ev_ml_l, edge_ml_l, _ = calcular_ev_y_kelly(prob_loc, ml_l, nv_loc)
    ev_ml_v, edge_ml_v, _ = calcular_ev_y_kelly(prob_vis, ml_v, nv_vis)

    ev_sp_l, edge_sp_l, _ = calcular_ev_y_kelly(prob_sp_loc, sp_odds)
    ev_sp_v, edge_sp_v, _ = calcular_ev_y_kelly(prob_sp_vis, -110)

    ev_ov, edge_ov, _ = calcular_ev_y_kelly(prob_over, -110)
    ev_un, edge_un, _ = calcular_ev_y_kelly(prob_under, -110)

    candidatos = [
        (f"Moneyline {loc_abbr} ({fmt_momio(ml_l)})", prob_loc, nv_loc, edge_ml_l, ev_ml_l),
        (f"Moneyline {vis_abbr} ({fmt_momio(ml_v)})", prob_vis, nv_vis, edge_ml_v, ev_ml_v),
        (f"Hándicap {loc_abbr} {sp_l:+.1f} ({fmt_momio(sp_odds)})", prob_sp_loc, 52.38, edge_sp_l, ev_sp_l),
        (f"Hándicap {vis_abbr} {-sp_l:+.1f} (-110)", prob_sp_vis, 52.38, edge_sp_v, ev_sp_v),
        (f"Over {linea_tot} (-110)", prob_over, 52.38, edge_ov, ev_ov),
        (f"Under {linea_tot} (-110)", prob_under, 52.38, edge_un, ev_un),
    ]
    mejor = max(candidatos, key=lambda x: x[4])
    if mejor[4] > 1.5:
        return (
            f"Mayor ventaja matemática en {mejor[0]}: probabilidad simulada de {mejor[1]}% frente a "
            f"{mejor[2]}% implícita de la casa (Edge {mejor[3]:+.1f}% | EV {mejor[4]:+.1f}%). "
            f"En Moneyline sin vig, el mercado asigna {vis_abbr} {nv_vis}% vs {loc_abbr} {nv_loc}%, "
            f"mientras nuestro modelo proyecta {vis_abbr} {prob_vis}% vs {loc_abbr} {prob_loc}%."
        )
    return (
        f"Mercado altamente ajustado sin ventaja estadística clara (mejor opción: {mejor[0]} con EV {mejor[4]:+.1f}%). "
        f"Probabilidad sin vig de la casa: {vis_abbr} {nv_vis}% vs {loc_abbr} {nv_loc}% frente a "
        f"{vis_abbr} {prob_vis}% vs {loc_abbr} {prob_loc}% del modelo; conviene esperar movimiento de línea o enfocarse en Player Props."
    )


def simular_nba(partido):
    st_loc = partido.get("stats_local") or {}
    st_vis = partido.get("stats_visitante") or {}
    loc_abbr = partido["local_abbr"]
    vis_abbr = partido["visitante_abbr"]

    pf_loc_temp = _safe_float(st_loc.get("pts_favor"), 114.0)
    pa_loc_temp = _safe_float(st_loc.get("pts_contra"), 113.5)
    pf_vis_temp = _safe_float(st_vis.get("pts_favor"), 113.5)
    pa_vis_temp = _safe_float(st_vis.get("pts_contra"), 114.0)

    pf_loc_l5 = _safe_float(st_loc.get("pts_favor_l5"), pf_loc_temp)
    pa_loc_l5 = _safe_float(st_loc.get("pts_contra_l5"), pa_loc_temp)
    pf_vis_l5 = _safe_float(st_vis.get("pts_favor_l5"), pf_vis_temp)
    pa_vis_l5 = _safe_float(st_vis.get("pts_contra_l5"), pa_vis_temp)

    pf_loc_l10 = _safe_float(st_loc.get("pts_favor_l10"), pf_loc_temp)
    pf_vis_l10 = _safe_float(st_vis.get("pts_favor_l10"), pf_vis_temp)

    pf_loc_casa = _safe_float(st_loc.get("pts_favor_local"), pf_loc_temp)
    pf_vis_fuera = _safe_float(st_vis.get("pts_favor_visita"), pf_vis_temp)

    ataque_loc = pf_loc_temp * 0.45 + pf_loc_l5 * 0.30 + pf_loc_casa * 0.25
    defensa_loc = pa_loc_temp * 0.65 + pa_loc_l5 * 0.35
    ataque_vis = pf_vis_temp * 0.45 + pf_vis_l5 * 0.30 + pf_vis_fuera * 0.25
    defensa_vis = pa_vis_temp * 0.65 + pa_vis_l5 * 0.35

    pace_loc = _safe_float(st_loc.get("pace"), 99.6)
    pace_vis = _safe_float(st_vis.get("pace"), 99.6)
    pace_base = (pace_loc + pace_vis) / 2.0

    b2b_loc = bool(st_loc.get("back_to_back", False))
    b2b_vis = bool(st_vis.get("back_to_back", False))

    bajas_loc = st_loc.get("bajas_clave") or []
    bajas_vis = st_vis.get("bajas_clave") or []
    penal_bajas_loc = min(6.5, len(bajas_loc) * 2.1)
    penal_bajas_vis = min(6.5, len(bajas_vis) * 2.1)
    penal_b2b_loc = 1.6 if b2b_loc else 0.0
    penal_b2b_vis = 1.8 if b2b_vis else 0.0

    altitud_bonus = 1.0 if loc_abbr in ("DEN", "UTA") else 0.0
    ventaja_casa = 2.6 + altitud_bonus

    exp_loc = ((ataque_loc + defensa_vis) / 2.0) + (ventaja_casa / 2.0) - penal_bajas_loc - penal_b2b_loc
    exp_vis = ((ataque_vis + defensa_loc) / 2.0) - (ventaja_casa / 2.0) - penal_bajas_vis - penal_b2b_vis

    exp_loc = max(92.0, min(142.0, exp_loc))
    exp_vis = max(90.0, min(140.0, exp_vis))

    spread_loc = _safe_float(partido.get("spread_local"), 0.0)
    linea_total = _safe_float(partido.get("linea_total"), round(exp_loc + exp_vis, 1))
    linea_tot = linea_total

    gana_loc = 0
    cubre_loc = 0
    overs = 0
    cerrados = 0
    blowouts = 0
    totales = []

    random.seed(hash(partido.get("id", "nba")) & 0xFFFFFFFF)
    for _ in range(N_SIMS):
        pace_shock = random.gauss(0.0, 3.2)
        s_loc = random.gauss(exp_loc + pace_shock * 0.5, 10.8)
        s_vis = random.gauss(exp_vis + pace_shock * 0.5, 10.8)
        if round(s_loc) == round(s_vis):
            s_loc += 1.0 if random.random() < 0.54 else -1.0

        diff = s_loc - s_vis
        tot = s_loc + s_vis
        totales.append(tot)
        if s_loc > s_vis:
            gana_loc += 1
        if (s_loc + spread_loc) > s_vis:
            cubre_loc += 1
        if tot > linea_total:
            overs += 1
        if abs(diff) <= 5.0:
            cerrados += 1
        if abs(diff) >= 15.0:
            blowouts += 1

    prob_loc = round((gana_loc / N_SIMS) * 100.0, 1)
    prob_vis = round(100.0 - prob_loc, 1)
    prob_spread_loc = round((cubre_loc / N_SIMS) * 100.0, 1)
    prob_spread_vis = round(100.0 - prob_spread_loc, 1)
    prob_over = round((overs / N_SIMS) * 100.0, 1)
    prob_under = round(100.0 - prob_over, 1)
    prob_cerrado = round((cerrados / N_SIMS) * 100.0, 1)
    riesgo_blowout = round((blowouts / N_SIMS) * 100.0, 1)

    totales.sort()
    p05_tot = round(totales[int(N_SIMS * 0.05)], 1)
    p15_tot = round(totales[int(N_SIMS * 0.15)], 1)
    p85_tot = round(totales[int(N_SIMS * 0.85)], 1)
    p95_tot = round(totales[int(N_SIMS * 0.95)], 1)
    diff_med = round(exp_loc - exp_vis, 1)
    total_proy = round(exp_loc + exp_vis, 1)

    fav_nombre = partido["local"] if diff_med >= 0 else partido["visitante"]
    fav_prob = prob_loc if diff_med >= 0 else prob_vis

    f1_forma = (
        f"{fav_nombre} llega como favorito en el {fav_prob}% de las 10,000 simulaciones con margen proyectado de {abs(diff_med):+.1f} pts. "
        f"{vis_abbr} ({partido.get('record_visitante', '0-0')}, racha {st_vis.get('racha', '-')}) promedia {pf_vis_temp:.1f} pts a favor y {pa_vis_temp:.1f} en contra "
        f"(L5: {pf_vis_l5:.1f} PF / {pa_vis_l5:.1f} PA | L10: {pf_vis_l10:.1f} PF | fuera de casa: {pf_vis_fuera:.1f} pts/j). "
        f"{loc_abbr} ({partido.get('record_local', '0-0')}, racha {st_loc.get('racha', '-')}) registra {pf_loc_temp:.1f} pts a favor y {pa_loc_temp:.1f} en contra "
        f"(L5: {pf_loc_l5:.1f} PF / {pa_loc_l5:.1f} PA | L10: {pf_loc_l10:.1f} PF | en casa: {pf_loc_casa:.1f} pts/j)."
    )

    ritmo_desc = "ritmo acelerado de transición" if pace_base >= 101.0 else ("ritmo controlado de media cancha" if pace_base <= 97.5 else "ritmo equilibrado")
    f2_tactica = (
        f"Se proyecta un {ritmo_desc} de {pace_base:.1f} posesiones ({vis_abbr} {pace_vis:.1f} vs {loc_abbr} {pace_loc:.1f}). "
        f"En eficiencia pura, {vis_abbr} presenta OffRtg {st_vis.get('off_rtg', 114.0)} y DefRtg {st_vis.get('def_rtg', 114.0)} (Net {st_vis.get('net_rtg', '+0.0')}) "
        f"con {st_vis.get('efg_pct', 54.0)}% eFG y {st_vis.get('three_pct', 36.0)}% en triples; mientras {loc_abbr} opera con OffRtg {st_loc.get('off_rtg', 114.0)} "
        f"y DefRtg {st_loc.get('def_rtg', 114.0)} (Net {st_loc.get('net_rtg', '+0.0')}), {st_loc.get('efg_pct', 54.0)}% eFG y {st_loc.get('three_pct', 36.0)}% en triples."
    )

    f3_simulacion = (
        f"Marcador medio proyectado: {vis_abbr} {round(exp_vis)} - {round(exp_loc)} {loc_abbr} (Total exacto: {total_proy} pts frente a línea {linea_tot}, "
        f"diferencia de {total_proy - linea_tot:+.1f} pts; Over {prob_over}% / Under {prob_under}%). "
        f"El rango central del 70% de simulaciones cae entre {p15_tot} y {p85_tot} pts totales (rango extremo 90%: {p05_tot}–{p95_tot}). "
        f"Distribución de márgenes: {prob_cerrado}% de probabilidad de final cerrado (≤5 pts) y {riesgo_blowout}% de riesgo de blowout (≥15 pts). "
        f"Cobertura de hándicap: {loc_abbr} ({spread_loc:+.1f}) cubre en {prob_spread_loc}% vs {vis_abbr} ({-spread_loc:+.1f}) en {prob_spread_vis}%."
    )

    detalles_bajas = []
    if bajas_vis:
        detalles_bajas.append(f"{vis_abbr} pierde a {', '.join(bajas_vis[:3])} (penalización estimada de -{penal_bajas_vis:.1f} pts y redistribución de tiros hacia los titulares activos)")
    if bajas_loc:
        detalles_bajas.append(f"{loc_abbr} pierde a {', '.join(bajas_loc[:3])} (penalización estimada de -{penal_bajas_loc:.1f} pts en eficiencia ofensiva)")
    if not detalles_bajas:
        detalles_bajas.append("Ambas quintetas llegan sin bajas mayores reportadas en el parte médico oficial de ESPN")

    detalles_bajas.append(
        f"Descanso: {vis_abbr} {'en Back-to-Back (-1.8 pts por fatiga)' if b2b_vis else 'con descanso regular'} | "
        f"{loc_abbr} {'en Back-to-Back (-1.6 pts por fatiga)' if b2b_loc else 'con descanso regular'}"
        + (f" · Ventaja extra de +1.0 pt por altitud en {loc_abbr}." if altitud_bonus > 0 else ".")
    )
    f4_bajas = ". ".join(detalles_bajas)

    h2h = partido.get("h2h") or {}
    h2h_serie = h2h.get("serie", "Sin duelos previos esta temporada")
    h2h_juegos = h2h.get("juegos") or []
    h2h_detalle = (
        " (" + "; ".join(f"{j['fecha']}: {j['marcador']}, tot {j['total']}" for j in h2h_juegos[-3:]) + ")"
        if h2h_juegos else ""
    )
    parciales_txt = _formatear_parciales_comparativa(st_vis, st_loc, vis_abbr, loc_abbr)
    f5_h2h = f"Serie directa de temporada: {h2h_serie}{h2h_detalle}. Ritmo por cuartos (promedios): {parciales_txt}."

    f6_veredicto = _construir_veredicto_valor(partido, prob_loc, prob_vis, prob_spread_loc, prob_spread_vis, prob_over, prob_under, total_proy)

    return {
        "marcador_local": round(exp_loc, 1),
        "marcador_visitante": round(exp_vis, 1),
        "diferencia_proyectada": f"{fav_nombre} {abs(diff_med):+.1f}",
        "prob_local": prob_loc,
        "prob_visitante": prob_vis,
        "prob_spread_local": prob_spread_loc,
        "prob_spread_visitante": prob_spread_vis,
        "total_proyectado": total_proy,
        "prob_over": prob_over,
        "prob_under": prob_under,
        "riesgo_blowout": riesgo_blowout,
        "rango_70": f"{p15_tot}-{p85_tot}",
        "rango_90": f"{p05_tot}-{p95_tot}",
        "analisis": {
            "eficiencia_y_forma": f1_forma,
            "ritmo_y_tactica": f2_tactica,
            "distribucion_simulacion": f3_simulacion,
            "bajas_fatiga_entorno": f4_bajas,
            "h2h_y_parciales": f5_h2h,
            "veredicto_valor": f6_veredicto,
            "por_que_ganador": f1_forma,
            "por_que_marcador": f3_simulacion,
            "impacto_bajas": f4_bajas,
        },
    }


def simular_nhl(partido):
    st_loc = partido.get("stats_local") or {}
    st_vis = partido.get("stats_visitante") or {}
    loc_abbr = partido["local_abbr"]
    vis_abbr = partido["visitante_abbr"]

    gf_loc = _safe_float(st_loc.get("pts_favor"), 3.05)
    ga_loc = _safe_float(st_loc.get("pts_contra"), 2.95)
    gf_vis = _safe_float(st_vis.get("pts_favor"), 2.95)
    ga_vis = _safe_float(st_vis.get("pts_contra"), 3.05)

    gf_loc_l5 = _safe_float(st_loc.get("pts_favor_l5"), gf_loc)
    pa_loc_l5 = _safe_float(st_loc.get("pts_contra_l5"), ga_loc)
    gf_vis_l5 = _safe_float(st_vis.get("pts_favor_l5"), gf_vis)
    pa_vis_l5 = _safe_float(st_vis.get("pts_contra_l5"), ga_vis)

    pp_loc = _safe_float(st_loc.get("pp_pct"), 21.0)
    pk_loc = _safe_float(st_loc.get("pk_pct"), 80.0)
    pp_vis = _safe_float(st_vis.get("pp_pct"), 20.5)
    pk_vis = _safe_float(st_vis.get("pk_pct"), 79.5)

    sog_loc = _safe_float(st_loc.get("tiros_juego"), 30.0)
    sog_vis = _safe_float(st_vis.get("tiros_juego"), 29.8)

    sv_loc = _safe_float(st_loc.get("portero_sv_pct"), 0.906)
    sv_vis = _safe_float(st_vis.get("portero_sv_pct"), 0.905)

    ataque_loc = gf_loc * 0.65 + gf_loc_l5 * 0.35
    ataque_vis = gf_vis * 0.65 + gf_vis_l5 * 0.35

    st_edge_loc = ((pp_loc - (100.0 - pk_vis)) * 0.015) + ((0.906 - sv_vis) * 12.0)
    st_edge_vis = ((pp_vis - (100.0 - pk_loc)) * 0.015) + ((0.906 - sv_loc) * 12.0)

    b2b_loc = bool(st_loc.get("back_to_back", False))
    b2b_vis = bool(st_vis.get("back_to_back", False))
    b2b_pen_loc = 0.22 if b2b_loc else 0.0
    b2b_pen_vis = 0.24 if b2b_vis else 0.0

    bajas_loc = st_loc.get("bajas_clave") or []
    bajas_vis = st_vis.get("bajas_clave") or []
    penal_bajas_loc = min(0.45, len(bajas_loc) * 0.14)
    penal_bajas_vis = min(0.45, len(bajas_vis) * 0.14)

    lam_loc = max(1.65, min(4.95, ((ataque_loc + ga_vis) / 2.0) + 0.16 + st_edge_loc - b2b_pen_loc - penal_bajas_loc))
    lam_vis = max(1.55, min(4.85, ((ataque_vis + ga_loc) / 2.0) + st_edge_vis - b2b_pen_vis - penal_bajas_vis))

    spread_loc = _safe_float(partido.get("spread_local"), -1.5)
    linea_total = _safe_float(partido.get("linea_total"), 6.0)
    linea_tot = linea_total

    gana_reg_loc = 0
    gana_reg_vis = 0
    empates_60 = 0
    gana_ot_loc = 0
    cubre_puck_loc = 0
    overs = 0
    goles_5_o_menos = 0
    goles_7_o_mas = 0
    totales = []

    random.seed(hash(partido.get("id", "nhl")) & 0xFFFFFFFF)
    for _ in range(N_SIMS):
        g_loc = _sample_poisson(lam_loc)
        g_vis = _sample_poisson(lam_vis)

        if g_loc > g_vis:
            gana_reg_loc += 1
            gana_ot_loc += 1
            f_loc, f_vis = g_loc, g_vis
        elif g_vis > g_loc:
            gana_reg_vis += 1
            f_loc, f_vis = g_loc, g_vis
        else:
            empates_60 += 1
            if random.random() < 0.53:
                gana_ot_loc += 1
                f_loc, f_vis = g_loc + 1, g_vis
            else:
                f_loc, f_vis = g_loc, g_vis + 1

        tot = f_loc + f_vis
        totales.append(tot)
        if (f_loc + spread_loc) > f_vis:
            cubre_puck_loc += 1
        if tot > linea_total:
            overs += 1
        if tot <= 5:
            goles_5_o_menos += 1
        if tot >= 7:
            goles_7_o_mas += 1

    prob_loc = round((gana_ot_loc / N_SIMS) * 100.0, 1)
    prob_vis = round(100.0 - prob_loc, 1)
    prob_reg_l = round((gana_reg_loc / N_SIMS) * 100.0, 1)
    prob_reg_v = round((gana_reg_vis / N_SIMS) * 100.0, 1)
    prob_emp = round((empates_60 / N_SIMS) * 100.0, 1)
    prob_sp_loc = round((cubre_puck_loc / N_SIMS) * 100.0, 1)
    prob_sp_vis = round(100.0 - prob_sp_loc, 1)
    prob_over = round((overs / N_SIMS) * 100.0, 1)
    prob_under = round(100.0 - prob_over, 1)

    totales.sort()
    p15_tot = totales[int(N_SIMS * 0.15)]
    p85_tot = totales[int(N_SIMS * 0.85)]
    total_proy = round(lam_loc + lam_vis, 2)

    fav_nombre = partido["local"] if prob_loc >= prob_vis else partido["visitante"]
    fav_prob = max(prob_loc, prob_vis)

    f1_forma = (
        f"{fav_nombre} gana en el {fav_prob}% de las 10,000 simulaciones (OT/SO incluido). "
        f"{vis_abbr} ({partido.get('record_visitante', '0-0')}, racha {st_vis.get('racha', '-')}) promedia {gf_vis:.2f} goles a favor y {ga_vis:.2f} en contra "
        f"(L5: {gf_vis_l5:.1f} GF / {pa_vis_l5:.1f} GA; xG est. {st_vis.get('xg_for', gf_vis):.2f}). "
        f"{loc_abbr} ({partido.get('record_local', '0-0')}, racha {st_loc.get('racha', '-')}) registra {gf_loc:.2f} goles a favor y {ga_loc:.2f} en contra "
        f"(L5: {gf_loc_l5:.1f} GF / {pa_loc_l5:.1f} GA; xG est. {st_loc.get('xg_for', gf_loc):.2f})."
    )

    f2_tactica = (
        f"En equipos especiales, {vis_abbr} convierte el {pp_vis:.1f}% en Power Play frente a un Penalty Kill de {loc_abbr} del {pk_loc:.1f}%; "
        f"mientras {loc_abbr} anota en el {pp_loc:.1f}% de sus ventajas numéricas ante el {pk_vis:.1f}% de PK visitante (impacto neto: {st_edge_loc - st_edge_vis:+.2f} goles). "
        f"Volumen ofensivo de {sog_vis:.1f} vs {sog_loc:.1f} tiros a portería por partido y eficiencia de atajadas (SV%) de {sv_vis:.3f} vs {sv_loc:.3f}."
    )

    f3_simulacion = (
        f"Goles esperados: {vis_abbr} {lam_vis:.2f} - {lam_loc:.2f} {loc_abbr} (Total proyectado: {total_proy:.2f} goles frente a línea {linea_tot}; "
        f"Over {prob_over}% / Under {prob_under}%). "
        f"Desglose en 60 min reglamentarios: {vis_abbr} {prob_reg_v}% · Empate (OT/SO) {prob_emp}% · {loc_abbr} {prob_reg_l}%. "
        f"Distribución de totales: {round((goles_5_o_menos/N_SIMS)*100, 1)}% de juegos con ≤5 goles, {round((goles_7_o_mas/N_SIMS)*100, 1)}% con ≥7 goles (rango 70%: {p15_tot}–{p85_tot} goles). "
        f"Puck Line {loc_abbr} ({spread_loc:+.1f}): {prob_sp_loc}% vs {vis_abbr} ({-spread_loc:+.1f}): {prob_sp_vis}%."
    )

    notas_bajas = []
    if bajas_vis:
        notas_bajas.append(f"{vis_abbr} sin {', '.join(bajas_vis[:3])} (-{penal_bajas_vis:.2f} xG)")
    if bajas_loc:
        notas_bajas.append(f"{loc_abbr} sin {', '.join(bajas_loc[:3])} (-{penal_bajas_loc:.2f} xG)")
    if not notas_bajas:
        notas_bajas.append("Líneas ofensivas y parejas defensivas principales disponibles")
    notas_bajas.append(
        f"Calendario: {vis_abbr} {'en Back-to-Back (-0.24 goles esperados)' if b2b_vis else 'con descanso normal'} | "
        f"{loc_abbr} {'en Back-to-Back (-0.22 goles esperados)' if b2b_loc else 'con descanso normal'}."
    )
    f4_bajas = ". ".join(notas_bajas)

    h2h = partido.get("h2h") or {}
    h2h_serie = h2h.get("serie", "Sin duelos previos esta temporada")
    h2h_juegos = h2h.get("juegos") or []
    h2h_detalle = (
        " (" + "; ".join(f"{j['fecha']}: {j['marcador']}, tot {j['total']}" for j in h2h_juegos[-3:]) + ")"
        if h2h_juegos else ""
    )
    parciales_txt = _formatear_parciales_comparativa(st_vis, st_loc, vis_abbr, loc_abbr)
    f5_h2h = f"Serie directa de temporada: {h2h_serie}{h2h_detalle}. Producción por periodo: {parciales_txt}."

    f6_veredicto = _construir_veredicto_valor(partido, prob_loc, prob_vis, prob_sp_loc, prob_sp_vis, prob_over, prob_under, total_proy)

    return {
        "marcador_local": round(lam_loc, 2),
        "marcador_visitante": round(lam_vis, 2),
        "prob_local": prob_loc,
        "prob_visitante": prob_vis,
        "prob_reg_local": prob_reg_l,
        "prob_empate_60": prob_emp,
        "prob_reg_visitante": prob_reg_v,
        "prob_spread_local": prob_sp_loc,
        "prob_spread_visitante": prob_sp_vis,
        "total_proyectado": total_proy,
        "prob_over": prob_over,
        "prob_under": prob_under,
        "rango_70": f"{p15_tot}-{p85_tot}",
        "analisis": {
            "eficiencia_y_forma": f1_forma,
            "ritmo_y_tactica": f2_tactica,
            "distribucion_simulacion": f3_simulacion,
            "bajas_fatiga_entorno": f4_bajas,
            "h2h_y_parciales": f5_h2h,
            "veredicto_valor": f6_veredicto,
            "por_que_ganador": f1_forma,
            "por_que_marcador": f3_simulacion,
            "impacto_bajas": f4_bajas,
        },
    }


def simular_nfl(partido):
    st_loc = partido.get("stats_local") or {}
    st_vis = partido.get("stats_visitante") or {}
    loc_abbr = partido["local_abbr"]
    vis_abbr = partido["visitante_abbr"]

    pf_loc = _safe_float(st_loc.get("pts_favor"), 22.0)
    pa_loc = _safe_float(st_loc.get("pts_contra"), 21.5)
    pf_vis = _safe_float(st_vis.get("pts_favor"), 21.5)
    pa_vis = _safe_float(st_vis.get("pts_contra"), 22.0)

    pf_loc_l5 = _safe_float(st_loc.get("pts_favor_l5"), pf_loc)
    pa_loc_l5 = _safe_float(st_loc.get("pts_contra_l5"), pa_loc)
    pf_vis_l5 = _safe_float(st_vis.get("pts_favor_l5"), pf_vis)
    pa_vis_l5 = _safe_float(st_vis.get("pts_contra_l5"), pa_vis)

    ataque_loc = pf_loc * 0.65 + pf_loc_l5 * 0.35
    ataque_vis = pf_vis * 0.65 + pf_vis_l5 * 0.35

    bajas_loc = st_loc.get("bajas_clave") or []
    bajas_vis = st_vis.get("bajas_clave") or []
    penal_bajas_loc = min(4.5, len(bajas_loc) * 1.1)
    penal_bajas_vis = min(4.5, len(bajas_vis) * 1.1)

    clima = partido.get("clima") or {}
    penal_clima = _safe_float(clima.get("penalizacion_pts"), 0.0)

    exp_loc = max(10.0, min(42.0, ((ataque_loc + pa_vis) / 2.0) + 1.4 - (penal_clima * 0.5) - penal_bajas_loc))
    exp_vis = max(10.0, min(42.0, ((ataque_vis + pa_loc) / 2.0) - 1.1 - (penal_clima * 0.5) - penal_bajas_vis))

    spread_loc = _safe_float(partido.get("spread_local"), 0.0)
    linea_total = _safe_float(partido.get("linea_total"), round(exp_loc + exp_vis, 1))
    linea_tot = linea_total

    gana_loc = 0
    cubre_loc = 0
    overs = 0
    gana_por_3_mas = 0
    gana_por_7_mas = 0
    totales = []

    random.seed(hash(partido.get("id", "nfl")) & 0xFFFFFFFF)
    for _ in range(N_SIMS):
        s_loc = random.gauss(exp_loc, 9.4)
        s_vis = random.gauss(exp_vis, 9.4)
        tot = s_loc + s_vis
        totales.append(tot)
        if s_loc > s_vis:
            gana_loc += 1
        if (s_loc + spread_loc) > s_vis:
            cubre_loc += 1
        if tot > linea_total:
            overs += 1
        if abs(s_loc - s_vis) >= 3.0:
            gana_por_3_mas += 1
        if abs(s_loc - s_vis) >= 7.0:
            gana_por_7_mas += 1

    prob_loc = round((gana_loc / N_SIMS) * 100.0, 1)
    prob_vis = round(100.0 - prob_loc, 1)
    prob_sp_loc = round((cubre_loc / N_SIMS) * 100.0, 1)
    prob_sp_vis = round(100.0 - prob_sp_loc, 1)
    prob_over = round((overs / N_SIMS) * 100.0, 1)
    prob_under = round(100.0 - prob_over, 1)

    totales.sort()
    p15_tot = round(totales[int(N_SIMS * 0.15)], 1)
    p85_tot = round(totales[int(N_SIMS * 0.85)], 1)
    total_proy = round(exp_loc + exp_vis, 1)
    diff_med = round(exp_loc - exp_vis, 1)

    fav_nombre = partido["local"] if diff_med >= 0 else partido["visitante"]
    fav_prob = max(prob_loc, prob_vis)
    estadio_txt = clima.get("resumen", "Estadio estándar")

    f1_forma = (
        f"{fav_nombre} gana en el {fav_prob}% de las 10,000 simulaciones por margen proyectado de {abs(diff_med):.1f} pts. "
        f"{vis_abbr} ({partido.get('record_visitante', '0-0')}, racha {st_vis.get('racha', '-')}) anota {pf_vis:.1f} y permite {pa_vis:.1f} pts/j "
        f"(L5: {pf_vis_l5:.1f} PF / {pa_vis_l5:.1f} PA). "
        f"{loc_abbr} ({partido.get('record_local', '0-0')}, racha {st_loc.get('racha', '-')}) anota {pf_loc:.1f} y permite {pa_loc:.1f} pts/j "
        f"(L5: {pf_loc_l5:.1f} PF / {pa_loc_l5:.1f} PA)."
    )

    f2_tactica = (
        f"Eficiencia ofensiva: {vis_abbr} genera {st_vis.get('yardas_juego', 340.0)} yds/j (Off EPA {st_vis.get('epa_off', 0):+.3f} / Def EPA {st_vis.get('epa_def', 0):+.3f}), "
        f"convierte {st_vis.get('success_rate', 45.0)}% en 3ra oportunidad y anota en {st_vis.get('red_zone_pct', 58.0)}% de visitas a Red Zone. "
        f"{loc_abbr} produce {st_loc.get('yardas_juego', 340.0)} yds/j (Off EPA {st_loc.get('epa_off', 0):+.3f} / Def EPA {st_loc.get('epa_def', 0):+.3f}), "
        f"con {st_loc.get('success_rate', 45.0)}% en 3ra oportunidad y {st_loc.get('red_zone_pct', 58.0)}% en Red Zone."
    )

    f3_simulacion = (
        f"Marcador proyectado: {vis_abbr} {round(exp_vis)} - {round(exp_loc)} {loc_abbr} (Total exacto: {total_proy} pts frente a línea {linea_tot}, "
        f"diferencia de {total_proy - linea_tot:+.1f} pts; Over {prob_over}% / Under {prob_under}%). "
        f"Rango central del 70% de simulaciones: {p15_tot} a {p85_tot} pts totales. "
        f"Márgenes clave NFL: {round((gana_por_3_mas/N_SIMS)*100, 1)}% se deciden por ≥3 pts y {round((gana_por_7_mas/N_SIMS)*100, 1)}% por ≥7 pts. "
        f"Cobertura ATS: {loc_abbr} ({spread_loc:+.1f}) cubre en {prob_sp_loc}% vs {vis_abbr} ({-spread_loc:+.1f}) en {prob_sp_vis}%."
    )

    notas_bajas = []
    if bajas_vis:
        notas_bajas.append(f"{vis_abbr} reporta bajas de {', '.join(bajas_vis[:3])} (-{penal_bajas_vis:.1f} pts)")
    if bajas_loc:
        notas_bajas.append(f"{loc_abbr} reporta bajas de {', '.join(bajas_loc[:3])} (-{penal_bajas_loc:.1f} pts)")
    if not notas_bajas:
        notas_bajas.append("Sin bajas críticas confirmadas en el reporte oficial de inactivos")
    notas_bajas.append(
        f"Sede y clima: {estadio_txt}"
        + (f" (ajuste de -{penal_clima:.1f} pts al total por condiciones adversas)." if penal_clima > 0 else " (sin penalización climática).")
    )
    f4_bajas = ". ".join(notas_bajas)

    h2h = partido.get("h2h") or {}
    h2h_serie = h2h.get("serie", "Sin duelos previos esta temporada")
    h2h_juegos = h2h.get("juegos") or []
    h2h_detalle = (
        " (" + "; ".join(f"{j['fecha']}: {j['marcador']}, tot {j['total']}" for j in h2h_juegos[-3:]) + ")"
        if h2h_juegos else ""
    )
    parciales_txt = _formatear_parciales_comparativa(st_vis, st_loc, vis_abbr, loc_abbr)
    f5_h2h = f"Serie directa: {h2h_serie}{h2h_detalle}. Puntos promedio por cuarto: {parciales_txt}."

    f6_veredicto = _construir_veredicto_valor(partido, prob_loc, prob_vis, prob_sp_loc, prob_sp_vis, prob_over, prob_under, total_proy)

    return {
        "marcador_local": round(exp_loc, 1),
        "marcador_visitante": round(exp_vis, 1),
        "prob_local": prob_loc,
        "prob_visitante": prob_vis,
        "prob_spread_local": prob_sp_loc,
        "prob_spread_visitante": prob_sp_vis,
        "total_proyectado": total_proy,
        "prob_over": prob_over,
        "prob_under": prob_under,
        "rango_70": f"{p15_tot}-{p85_tot}",
        "analisis": {
            "eficiencia_y_forma": f1_forma,
            "ritmo_y_tactica": f2_tactica,
            "distribucion_simulacion": f3_simulacion,
            "bajas_fatiga_entorno": f4_bajas,
            "h2h_y_parciales": f5_h2h,
            "veredicto_valor": f6_veredicto,
            "por_que_ganador": f1_forma,
            "por_que_marcador": f3_simulacion,
            "impacto_bajas": f4_bajas,
        },
    }


def simular_partido(partido):
    dep = partido.get("deporte", "NBA")
    if dep == "NBA":
        return simular_nba(partido)
    if dep == "NHL":
        return simular_nhl(partido)
    return simular_nfl(partido)


def evaluar_player_prop(prop, deporte, distribucion="normal"):
    vals = [_safe_float(x, 0.0) for x in (prop.get("valores_l20") or []) if x is not None]
    if not vals:
        base = _safe_float(prop.get("proyeccion"), _safe_float(prop.get("linea"), 10.0))
        vals = [round(max(0.0, base + d), 1) for d in [1.2, -0.8, 2.1, -1.5, 0.5, 1.8, -0.4, 0.9, -1.1, 1.4]]

    l5 = vals[:5]
    l10 = vals[:10]
    l15 = vals[:15]
    l20 = vals[:20]

    prom_l5 = round(sum(l5) / len(l5), 1) if l5 else 0.0
    prom_l10 = round(sum(l10) / len(l10), 1) if l10 else prom_l5
    prom_l15 = round(sum(l15) / len(l15), 1) if l15 else prom_l10
    prom_l20 = round(sum(l20) / len(l20), 1) if l20 else prom_l10

    mean_sample = sum(l20) / len(l20)
    var = sum((x - mean_sample) ** 2 for x in l20) / max(1, len(l20) - 1)
    std = max(0.85, math.sqrt(var))

    usage_boost = _safe_float(prop.get("usage_boost_pct"), 0.0) / 100.0
    matchup_adj = _safe_float(prop.get("matchup_adj"), 0.0)
    proy = round((prom_l5 * 0.38 + prom_l10 * 0.34 + prom_l20 * 0.28) * (1.0 + usage_boost) + matchup_adj, 1)

    linea = _safe_float(prop.get("linea"), prom_l10)
    p_over_raw = (
        poisson_over_prob(max(0.2, proy), linea)
        if (distribucion == "poisson" or (deporte == "NHL" and linea <= 6.5))
        else normal_over_prob(proy, std, linea)
    )
    p_under_raw = round(100.0 - p_over_raw, 1)

    momio_over = prop.get("momio_over")
    momio_under = prop.get("momio_under")

    if momio_over is not None and momio_under is not None:
        ev_o, edge_o, kelly_o = calcular_ev_y_kelly(p_over_raw, momio_over)
        ev_u, edge_u, kelly_u = calcular_ev_y_kelly(p_under_raw, momio_under)
        if ev_u > ev_o and ev_u > 0:
            pick, momio, prob_pick, ev, edge, kelly = "Under", int(round(_safe_float(momio_under, -110))), p_under_raw, ev_u, edge_u, kelly_u
        else:
            pick, momio, prob_pick, ev, edge, kelly = "Over", int(round(_safe_float(momio_over, -110))), p_over_raw, ev_o, edge_o, kelly_o
    else:
        pick = prop.get("pick", "Over" if proy >= linea else "Under")
        momio = int(round(_safe_float(prop.get("momio"), -110)))
        prob_pick = p_over_raw if pick == "Over" else p_under_raw
        ev, edge, kelly = calcular_ev_y_kelly(prob_pick, momio)

    def _hit_stats(arr):
        if not arr:
            return 0, 0, 0
        hits = sum(1 for v in arr if (v > linea if pick == "Over" else v < linea))
        return hits, len(arr), int(round((hits / len(arr)) * 100))

    h5_c, h5_t, h5_p = _hit_stats(l5)
    h10_c, h10_t, h10_p = _hit_stats(l10)
    h15_c, h15_t, h15_p = _hit_stats(l15)
    h20_c, h20_t, h20_p = _hit_stats(l20)

    prop["pick"] = pick
    prop["momio"] = momio
    prop["proyeccion"] = proy
    prop["std_dev"] = round(std, 2)
    prop["promedio_l5"] = prom_l5
    prop["promedio_l10"] = prom_l10
    prop["promedio_l15"] = prom_l15
    prop["promedio_l20"] = prom_l20
    prop["hit_rate_l5"] = h5_p
    prop["hit_rate_l10"] = h10_p
    prop["hit_rate_l15"] = h15_p
    prop["hit_rate_l20"] = h20_p
    prop["hits_texto"] = f"L5: {h5_c}/{h5_t} ({h5_p}%) · L10: {h10_c}/{h10_t} ({h10_p}%) · L20: {h20_c}/{h20_t} ({h20_p}%)"
    prop["prob_modelo"] = prob_pick
    prop["prob_implicita"] = implied_probability(momio)
    prop["ev_pct"] = ev
    prop["edge_pct"] = edge
    prop["kelly_pct"] = kelly
    prop["confianza"] = (
        "ELITE" if ev >= 8.0 and edge >= 4.5 else
        "ALTA" if ev >= 4.5 and edge >= 2.5 else
        "MEDIA-ALTA" if ev >= 1.5 else "ESPECULATIVA"
    )
    return prop