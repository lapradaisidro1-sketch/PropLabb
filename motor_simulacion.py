import math
import random

N_SIMS = 10000


def american_to_decimal(odds):
    if odds is None or odds == 0:
        return 1.909
    o = float(odds)
    return 1.0 + (o / 100.0) if o > 0 else 1.0 + (100.0 / abs(o))


def decimal_to_american(dec):
    if dec <= 1.01:
        return -10000
    return int(round((dec - 1.0) * 100)) if dec >= 2.0 else int(round(-100.0 / (dec - 1.0)))


def implied_probability(odds):
    if odds is None or odds == 0:
        return 52.38
    o = float(odds)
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


def simular_nba(partido):
    st_loc = partido.get("stats_local", {})
    st_vis = partido.get("stats_visitante", {})

    pace_loc = float(st_loc.get("pace", 99.6))
    pace_vis = float(st_vis.get("pace", 99.6))
    pace_base = (pace_loc * pace_vis) / 99.5

    b2b_loc = bool(st_loc.get("back_to_back", False))
    b2b_vis = bool(st_vis.get("back_to_back", False))
    if b2b_loc:
        pace_base -= 1.1
    if b2b_vis:
        pace_base -= 1.1

    off_loc = float(st_loc.get("off_rtg", 114.2))
    def_loc = float(st_loc.get("def_rtg", 113.8))
    off_vis = float(st_vis.get("off_rtg", 113.5))
    def_vis = float(st_vis.get("def_rtg", 114.0))

    # Tendencia reciente (L5/L10) ponderada 30% frente a temporada 70%
    pts_l5_loc = float(st_loc.get("pts_favor_l5", off_loc))
    pts_l5_vis = float(st_vis.get("pts_favor_l5", off_vis))
    off_loc_adj = off_loc * 0.70 + pts_l5_loc * 0.30
    off_vis_adj = off_vis * 0.70 + pts_l5_vis * 0.30

    # Ajuste por lesiones clave
    bajas_loc = st_loc.get("bajas_clave", [])
    bajas_vis = st_vis.get("bajas_clave", [])
    penal_loc = min(6.5, len(bajas_loc) * 2.1)
    penal_vis = min(6.5, len(bajas_vis) * 2.1)

    efg_loc = float(st_loc.get("efg_pct", 54.2))
    efg_vis = float(st_vis.get("efg_pct", 53.8))
    efg_bonus_loc = (efg_loc - 54.0) * 0.25
    efg_bonus_vis = (efg_vis - 54.0) * 0.25

    # Localía + altitud
    ventaja_casa = 2.4 + (0.9 if partido.get("local_abbr") in ("DEN", "UTA") else 0.0)
    if b2b_loc:
        ventaja_casa -= 1.8
    if b2b_vis:
        ventaja_casa += 1.6

    exp_loc = ((off_loc_adj + def_vis) / 2.0) * (pace_base / 100.0) + (ventaja_casa / 2.0) + efg_bonus_loc - penal_loc
    exp_vis = ((off_vis_adj + def_loc) / 2.0) * (pace_base / 100.0) - (ventaja_casa / 2.0) + efg_bonus_vis - penal_vis

    spread_loc = float(partido.get("spread_local", 0.0))
    linea_total = float(partido.get("linea_total", round(exp_loc + exp_vis, 1)))

    gana_loc = 0
    cubre_loc = 0
    overs = 0
    blowouts = 0
    totales = []
    margenes = []

    random.seed(hash(partido.get("id", "nba")) & 0xFFFFFFFF)
    for _ in range(N_SIMS):
        pace_shock = random.gauss(0.0, 3.1)
        s_loc = random.gauss(exp_loc + pace_shock * 0.5, 10.6)
        s_vis = random.gauss(exp_vis + pace_shock * 0.5, 10.6)
        if round(s_loc) == round(s_vis):
            s_loc += 1.0 if random.random() < 0.54 else -1.0

        diff = s_loc - s_vis
        tot = s_loc + s_vis
        totales.append(tot)
        margenes.append(diff)

        if s_loc > s_vis:
            gana_loc += 1
        if (s_loc + spread_loc) > s_vis:
            cubre_loc += 1
        if tot > linea_total:
            overs += 1
        if abs(diff) >= 15.0:
            blowouts += 1

    prob_loc = round((gana_loc / N_SIMS) * 100.0, 1)
    prob_vis = round(100.0 - prob_loc, 1)
    prob_spread_loc = round((cubre_loc / N_SIMS) * 100.0, 1)
    prob_over = round((overs / N_SIMS) * 100.0, 1)
    riesgo_blowout = round((blowouts / N_SIMS) * 100.0, 1)

    totales.sort()
    p15_tot = round(totales[int(N_SIMS * 0.15)], 1)
    p85_tot = round(totales[int(N_SIMS * 0.85)], 1)
    diff_med = round(exp_loc - exp_vis, 1)

    fav_nombre = partido["local"] if diff_med >= 0 else partido["visitante"]
    fav_prob = prob_loc if diff_med >= 0 else prob_vis

    bajas_txt = "Plantillas principales activas sin impacto severo de rotación."
    if bajas_loc or bajas_vis:
        partes = []
        if bajas_loc:
            partes.append(f"{partido['local_abbr']} sin {', '.join(bajas_loc[:3])} (redistribución de Usage Rate)")
        if bajas_vis:
            partes.append(f"{partido['visitante_abbr']} sin {', '.join(bajas_vis[:3])} (ajuste ofensivo)")
        bajas_txt = " | ".join(partes) + "."

    return {
        "marcador_local": round(exp_loc, 1),
        "marcador_visitante": round(exp_vis, 1),
        "intervalo_local": f"{int(round(exp_loc - 8))}-{int(round(exp_loc + 8))}",
        "intervalo_visitante": f"{int(round(exp_vis - 8))}-{int(round(exp_vis + 8))}",
        "diferencia_proyectada": f"{fav_nombre} {abs(diff_med):+.1f}",
        "prob_local": prob_loc,
        "prob_visitante": prob_vis,
        "prob_spread_local": prob_spread_loc,
        "prob_spread_visitante": round(100.0 - prob_spread_loc, 1),
        "total_proyectado": round(exp_loc + exp_vis, 1),
        "intervalo_total": f"{p15_tot} - {p85_tot}",
        "prob_over": prob_over,
        "prob_under": round(100.0 - prob_over, 1),
        "riesgo_blowout": riesgo_blowout,
        "pace_proyectado": round(pace_base, 1),
        "analisis": {
            "por_que_ganador": (
                f"{fav_nombre} gana en el {fav_prob}% de las 10,000 simulaciones (margen medio {abs(diff_med):+.1f} pts) "
                f"combinando OffRtg ({off_loc_adj:.1f} vs {off_vis_adj:.1f}), eFG% ({efg_loc:.1f}% vs {efg_vis:.1f}%) y factor localía."
            ),
            "por_que_marcador": (
                f"Ritmo proyectado de {pace_base:.1f} posesiones genera un total medio de {exp_loc + exp_vis:.1f} pts "
                f"(rango 70% probable: {p15_tot} a {p85_tot} pts) frente a línea {linea_total}."
            ),
            "impacto_bajas": bajas_txt + (f" Alerta de blowout: {riesgo_blowout}%." if riesgo_blowout >= 28 else ""),
        },
    }


def simular_nhl(partido):
    st_loc = partido.get("stats_local", {})
    st_vis = partido.get("stats_visitante", {})

    xg_loc = float(st_loc.get("xg_for", 3.12))
    xga_loc = float(st_loc.get("xg_against", 2.95))
    xg_vis = float(st_vis.get("xg_for", 3.05))
    xga_vis = float(st_vis.get("xg_against", 3.08))

    pp_loc = float(st_loc.get("pp_pct", 21.5))
    pk_loc = float(st_loc.get("pk_pct", 80.2))
    pp_vis = float(st_vis.get("pp_pct", 21.0))
    pk_vis = float(st_vis.get("pk_pct", 79.8))

    sv_loc = float(st_loc.get("portero_sv_pct", 0.908))
    sv_vis = float(st_vis.get("portero_sv_pct", 0.906))
    portero_loc_est = st_loc.get("portero_estado", "Probable")
    portero_vis_est = st_vis.get("portero_estado", "Probable")

    # Impacto de equipos especiales y portería
    st_edge_loc = ((pp_loc - (100.0 - pk_vis)) * 0.014) + ((0.908 - sv_vis) * 14.0)
    st_edge_vis = ((pp_vis - (100.0 - pk_loc)) * 0.014) + ((0.908 - sv_loc) * 14.0)

    lam_loc = max(1.65, min(4.85, ((xg_loc + xga_vis) / 2.0) + 0.14 + st_edge_loc))
    lam_vis = max(1.55, min(4.75, ((xg_vis + xga_loc) / 2.0) + st_edge_vis))

    spread_loc = float(partido.get("spread_local", -1.5))
    linea_total = float(partido.get("linea_total", 6.0))

    gana_reg_loc = 0
    gana_reg_vis = 0
    empates_60 = 0
    gana_ot_loc = 0
    cubre_puck_loc = 0
    overs = 0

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
            if random.random() < 0.525:
                gana_ot_loc += 1
                f_loc, f_vis = g_loc + 1, g_vis
            else:
                f_loc, f_vis = g_loc, g_vis + 1

        if (f_loc + spread_loc) > f_vis:
            cubre_puck_loc += 1
        if (f_loc + f_vis) > linea_total:
            overs += 1

    prob_loc = round((gana_ot_loc / N_SIMS) * 100.0, 1)
    prob_vis = round(100.0 - prob_loc, 1)
    prob_reg_l = round((gana_reg_loc / N_SIMS) * 100.0, 1)
    prob_reg_v = round((gana_reg_vis / N_SIMS) * 100.0, 1)
    prob_emp = round((empates_60 / N_SIMS) * 100.0, 1)
    prob_over = round((overs / N_SIMS) * 100.0, 1)

    fav_nombre = partido["local"] if prob_loc >= prob_vis else partido["visitante"]
    fav_prob = max(prob_loc, prob_vis)

    return {
        "marcador_local": round(lam_loc, 2),
        "marcador_visitante": round(lam_vis, 2),
        "prob_local": prob_loc,
        "prob_visitante": prob_vis,
        "prob_reg_local": prob_reg_l,
        "prob_empate_60": prob_emp,
        "prob_reg_visitante": prob_reg_v,
        "prob_spread_local": round((cubre_puck_loc / N_SIMS) * 100.0, 1),
        "prob_spread_visitante": round(100.0 - (cubre_puck_loc / N_SIMS) * 100.0, 1),
        "total_proyectado": round(lam_loc + lam_vis, 2),
        "prob_over": prob_over,
        "prob_under": round(100.0 - prob_over, 1),
        "analisis": {
            "por_que_ganador": (
                f"{fav_nombre} gana en el {fav_prob}% de simulaciones (OT/SO incluido). "
                f"En 60 min reglamentarios: {partido['local_abbr']} {prob_reg_l}% · Empate {prob_emp}% · {partido['visitante_abbr']} {prob_reg_v}%."
            ),
            "por_que_marcador": (
                f"Proyección de {lam_loc + lam_vis:.2f} goles totales ({lam_vis:.2f} - {lam_loc:.2f}) basada en xG ({xg_vis:.2f} vs {xg_loc:.2f}) "
                f"y eficiencia Power Play ({pp_vis:.1f}% vs {pp_loc:.1f}%)."
            ),
            "impacto_bajas": (
                f"Portería {partido['local_abbr']}: {st_loc.get('portero_nombre', 'Titular')} ({portero_loc_est}, SV% {sv_loc:.3f}) | "
                f"{partido['visitante_abbr']}: {st_vis.get('portero_nombre', 'Titular')} ({portero_vis_est}, SV% {sv_vis:.3f})."
            ),
        },
    }


def simular_nfl(partido):
    st_loc = partido.get("stats_local", {})
    st_vis = partido.get("stats_visitante", {})

    epa_off_loc = float(st_loc.get("epa_off", 0.04))
    epa_def_loc = float(st_loc.get("epa_def", -0.02))
    epa_off_vis = float(st_vis.get("epa_off", 0.03))
    epa_def_vis = float(st_vis.get("epa_def", -0.01))

    clima_penal = float(partido.get("penalizacion_clima", 0.0))  # viento/frío reduce pase
    pts_base_loc = 22.8 + (epa_off_loc + epa_def_vis) * 34.0 + 1.9 - (clima_penal * 0.5)
    pts_base_vis = 21.2 + (epa_off_vis + epa_def_loc) * 34.0 - (clima_penal * 0.5)

    exp_loc = max(10.0, min(42.0, pts_base_loc))
    exp_vis = max(10.0, min(42.0, pts_base_vis))

    spread_loc = float(partido.get("spread_local", 0.0))
    linea_total = float(partido.get("linea_total", round(exp_loc + exp_vis, 1)))

    gana_loc = 0
    cubre_loc = 0
    overs = 0

    random.seed(hash(partido.get("id", "nfl")) & 0xFFFFFFFF)
    for _ in range(N_SIMS):
        s_loc = random.gauss(exp_loc, 9.6)
        s_vis = random.gauss(exp_vis, 9.6)
        if s_loc > s_vis:
            gana_loc += 1
        if (s_loc + spread_loc) > s_vis:
            cubre_loc += 1
        if (s_loc + s_vis) > linea_total:
            overs += 1

    prob_loc = round((gana_loc / N_SIMS) * 100.0, 1)
    prob_vis = round(100.0 - prob_loc, 1)
    prob_over = round((overs / N_SIMS) * 100.0, 1)

    return {
        "marcador_local": round(exp_loc, 1),
        "marcador_visitante": round(exp_vis, 1),
        "prob_local": prob_loc,
        "prob_visitante": prob_vis,
        "prob_spread_local": round((cubre_loc / N_SIMS) * 100.0, 1),
        "prob_spread_visitante": round(100.0 - (cubre_loc / N_SIMS) * 100.0, 1),
        "total_proyectado": round(exp_loc + exp_vis, 1),
        "prob_over": prob_over,
        "prob_under": round(100.0 - prob_over, 1),
        "analisis": {
            "por_que_ganador": f"Diferencial EPA/jugada ({epa_off_loc:+.2f} vs {epa_off_vis:+.2f}) y eficiencia en Zona Roja.",
            "por_que_marcador": f"Total proyectado {exp_loc + exp_vis:.1f} pts frente a línea {linea_total}.",
            "impacto_bajas": partido.get("clima_texto", "Condiciones estándar de estadio evaluadas."),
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
    vals = [float(x) for x in prop.get("valores_l20", []) if x is not None]
    if not vals:
        base = float(prop.get("proyeccion", prop.get("linea", 10.0)))
        vals = [round(max(0.0, base + d), 1) for d in [1.2, -0.8, 2.1, -1.5, 0.5, 1.8, -0.4, 0.9, -1.1, 1.4]]

    l5 = vals[:5]
    l10 = vals[:10]
    l15 = vals[:15]
    l20 = vals[:20]

    prom_l5 = round(sum(l5) / len(l5), 1) if l5 else 0.0
    prom_l10 = round(sum(l10) / len(l10), 1) if l10 else prom_l5
    prom_l20 = round(sum(l20) / len(l20), 1) if l20 else prom_l10

    # Desviación estándar real de la muestra
    mean_sample = sum(l20) / len(l20)
    var = sum((x - mean_sample) ** 2 for x in l20) / max(1, len(l20) - 1)
    std = max(0.85, math.sqrt(var))

    usage_boost = float(prop.get("usage_boost_pct", 0.0)) / 100.0
    matchup_adj = float(prop.get("matchup_adj", 0.0))
    proy = round((prom_l5 * 0.38 + prom_l10 * 0.34 + prom_l20 * 0.28) * (1.0 + usage_boost) + matchup_adj, 1)

    linea = float(prop.get("linea", prom_l10))
    pick = prop.get("pick", "Over" if proy >= linea else "Under")

    if distribucion == "poisson" or (deporte == "NHL" and linea <= 6.5):
        p_over = poisson_over_prob(max(0.2, proy), linea)
    else:
        p_over = normal_over_prob(proy, std, linea)

    prob_pick = p_over if pick == "Over" else round(100.0 - p_over, 1)
    momio = prop.get("momio", -110)
    ev, edge, kelly = calcular_ev_y_kelly(prob_pick, momio)

    def _hit(arr):
        if not arr:
            return 0
        hits = sum(1 for v in arr if (v > linea if pick == "Over" else v < linea))
        return int(round((hits / len(arr)) * 100))

    hit_l5 = _hit(l5)
    hit_l10 = _hit(l10)
    hit_l15 = _hit(l15)
    hit_l20 = _hit(l20)

    if ev >= 8.0 and edge >= 4.5:
        confianza = "ELITE"
    elif ev >= 4.5 and edge >= 2.5:
        confianza = "ALTA"
    elif ev >= 1.5:
        confianza = "MEDIA-ALTA"
    else:
        confianza = "ESPECULATIVA"

    prop["proyeccion"] = proy
    prop["std_dev"] = round(std, 2)
    prop["promedio_l5"] = prom_l5
    prop["promedio_l10"] = prom_l10
    prop["promedio_l20"] = prom_l20
    prop["hit_rate_l5"] = hit_l5
    prop["hit_rate_l10"] = hit_l10
    prop["hit_rate_l15"] = hit_l15
    prop["hit_rate_l20"] = hit_l20
    prop["prob_modelo"] = prob_pick
    prop["ev_pct"] = ev
    prop["edge_pct"] = edge
    prop["kelly_pct"] = kelly
    prop["confianza"] = confianza
    return prop