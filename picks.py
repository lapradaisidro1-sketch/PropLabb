def momio_a_decimal(momio: int) -> float:
    """Convierte momio americano (-110, +150) a cuota decimal."""
    if momio is None or momio == 0:
        return 1.91
    if momio > 0:
        return round(1.0 + (momio / 100.0), 4)
    return round(1.0 + (100.0 / abs(momio)), 4)


def decimal_a_momio(dec: float) -> int:
    """Convierte cuota decimal a momio americano."""
    if dec <= 1.01:
        return -10000
    if dec >= 2.0:
        return int(round((dec - 1.0) * 100))
    return int(round(-100.0 / (dec - 1.0)))


def prob_a_momio_justo(prob_pct: float) -> int:
    """Convierte probabilidad (0-100) a momio americano justo sin vig."""
    p = max(1.0, min(99.0, prob_pct)) / 100.0
    dec = 1.0 / p
    return decimal_a_momio(dec)


def prob_implicita(momio: int) -> float:
    """Calcula la probabilidad implícita de un momio americano (0-100)."""
    dec = momio_a_decimal(momio)
    return round((1.0 / dec) * 100.0, 1)


def calcular_ev_y_kelly(prob_modelo_pct: float, momio: int, fraccion_kelly: float = 0.25) -> tuple[float, float]:
    """
    Devuelve (ev_pct, kelly_bankroll_pct).
    """
    p = max(0.01, min(0.99, prob_modelo_pct / 100.0))
    q = 1.0 - p
    dec = momio_a_decimal(momio)
    b = dec - 1.0
    if b <= 0:
        return -100.0, 0.0

    ev = ((p * dec) - 1.0) * 100.0
    kelly_full = ((b * p) - q) / b
    kelly_sugerido = max(0.0, min(5.0, kelly_full * fraccion_kelly * 100.0))
    return round(ev, 1), round(kelly_sugerido, 2)


def clasificar_confianza(prob_pct: float, ev_pct: float) -> str:
    if prob_pct >= 62.0 and ev_pct >= 5.0:
        return "ÉLITE"
    if prob_pct >= 56.0 and ev_pct >= 2.5:
        return "ALTA"
    return "VALOR"


def evaluar_picks_partido(partido: dict, sim: dict) -> list:
    """
    Evalúa Moneyline, Spread y Altas/Bajas de un partido y devuelve las mejores oportunidades
    con su razonamiento explícito.
    """
    candidatos = []
    local = partido["local"]
    vis = partido["visitante"]
    deporte = partido["deporte"]
    analisis = sim["analisis"]

    # 1. Moneyline Local vs Visitante
    ml_l = partido.get("ml_local", -110)
    ml_v = partido.get("ml_visitante", -110)

    ev_l, kelly_l = calcular_ev_y_kelly(sim["prob_local"], ml_l)
    ev_v, kelly_v = calcular_ev_y_kelly(sim["prob_visitante"], ml_v)

    if ev_l >= ev_v and sim["prob_local"] >= 42.0:
        candidatos.append({
            "id": f"{partido['id']}_ml_l",
            "partido_id": partido["id"],
            "deporte": deporte,
            "partido": f"{vis} @ {local}",
            "fecha_hermosillo": partido["fecha_hermosillo"],
            "hora_hermosillo": partido["hora_hermosillo"],
            "tipo": "Moneyline",
            "seleccion": f"{local} a Ganar",
            "momio": ml_l,
            "fuente_momio": partido.get("fuente_momio", "Bookmaker"),
            "prob_modelo": sim["prob_local"],
            "prob_implicita": prob_implicita(ml_l),
            "ev_pct": ev_l,
            "kelly_pct": kelly_l,
            "confianza": clasificar_confianza(sim["prob_local"], ev_l),
            "razonamiento": analisis["por_que_ganador"],
        })
    elif sim["prob_visitante"] >= 42.0:
        candidatos.append({
            "id": f"{partido['id']}_ml_v",
            "partido_id": partido["id"],
            "deporte": deporte,
            "partido": f"{vis} @ {local}",
            "fecha_hermosillo": partido["fecha_hermosillo"],
            "hora_hermosillo": partido["hora_hermosillo"],
            "tipo": "Moneyline",
            "seleccion": f"{vis} a Ganar",
            "momio": ml_v,
            "fuente_momio": partido.get("fuente_momio", "Bookmaker"),
            "prob_modelo": sim["prob_visitante"],
            "prob_implicita": prob_implicita(ml_v),
            "ev_pct": ev_v,
            "kelly_pct": kelly_v,
            "confianza": clasificar_confianza(sim["prob_visitante"], ev_v),
            "razonamiento": analisis["por_que_ganador"],
        })

    # 2. Spread / Hándicap
    sp_l = partido.get("spread_local", -2.5)
    sp_v = round(-sp_l, 1)
    sp_odds_l = partido.get("spread_odds_local", -110)
    sp_odds_v = partido.get("spread_odds_visitante", -110)

    ev_spl, kelly_spl = calcular_ev_y_kelly(sim["prob_cover_local"], sp_odds_l)
    ev_spv, kelly_spv = calcular_ev_y_kelly(sim["prob_cover_visitante"], sp_odds_v)

    if ev_spl >= ev_spv and ev_spl > 0.5:
        candidatos.append({
            "id": f"{partido['id']}_sp_l",
            "partido_id": partido["id"],
            "deporte": deporte,
            "partido": f"{vis} @ {local}",
            "fecha_hermosillo": partido["fecha_hermosillo"],
            "hora_hermosillo": partido["hora_hermosillo"],
            "tipo": "Hándicap / Spread",
            "seleccion": f"{local} ({sp_l:+.1f})",
            "momio": sp_odds_l,
            "fuente_momio": partido.get("fuente_momio", "Bookmaker"),
            "prob_modelo": sim["prob_cover_local"],
            "prob_implicita": prob_implicita(sp_odds_l),
            "ev_pct": ev_spl,
            "kelly_pct": kelly_spl,
            "confianza": clasificar_confianza(sim["prob_cover_local"], ev_spl),
            "razonamiento": f"{analisis['por_que_ganador']} {analisis['impacto_bajas']}",
        })
    elif ev_spv > 0.5:
        candidatos.append({
            "id": f"{partido['id']}_sp_v",
            "partido_id": partido["id"],
            "deporte": deporte,
            "partido": f"{vis} @ {local}",
            "fecha_hermosillo": partido["fecha_hermosillo"],
            "hora_hermosillo": partido["hora_hermosillo"],
            "tipo": "Hándicap / Spread",
            "seleccion": f"{vis} ({sp_v:+.1f})",
            "momio": sp_odds_v,
            "fuente_momio": partido.get("fuente_momio", "Bookmaker"),
            "prob_modelo": sim["prob_cover_visitante"],
            "prob_implicita": prob_implicita(sp_odds_v),
            "ev_pct": ev_spv,
            "kelly_pct": kelly_spv,
            "confianza": clasificar_confianza(sim["prob_cover_visitante"], ev_spv),
            "razonamiento": f"{analisis['por_que_ganador']} {analisis['impacto_bajas']}",
        })

    # 3. Totales (Altas / Bajas)
    linea_tot = partido.get("linea_total", sim["total_proyectado"])
    odds_over = partido.get("odds_over", -110)
    odds_under = partido.get("odds_under", -110)

    ev_ov, kelly_ov = calcular_ev_y_kelly(sim["prob_over"], odds_over)
    ev_un, kelly_un = calcular_ev_y_kelly(sim["prob_under"], odds_under)

    if ev_ov >= ev_un and ev_ov > 0.5:
        candidatos.append({
            "id": f"{partido['id']}_tot_ov",
            "partido_id": partido["id"],
            "deporte": deporte,
            "partido": f"{vis} @ {local}",
            "fecha_hermosillo": partido["fecha_hermosillo"],
            "hora_hermosillo": partido["hora_hermosillo"],
            "tipo": "Total (Altas/Bajas)",
            "seleccion": f"Altas (Over) {linea_tot}",
            "momio": odds_over,
            "fuente_momio": partido.get("fuente_momio", "Bookmaker"),
            "prob_modelo": sim["prob_over"],
            "prob_implicita": prob_implicita(odds_over),
            "ev_pct": ev_ov,
            "kelly_pct": kelly_ov,
            "confianza": clasificar_confianza(sim["prob_over"], ev_ov),
            "razonamiento": analisis["por_que_marcador"],
        })
    elif ev_un > 0.5:
        candidatos.append({
            "id": f"{partido['id']}_tot_un",
            "partido_id": partido["id"],
            "deporte": deporte,
            "partido": f"{vis} @ {local}",
            "fecha_hermosillo": partido["fecha_hermosillo"],
            "hora_hermosillo": partido["hora_hermosillo"],
            "tipo": "Total (Altas/Bajas)",
            "seleccion": f"Bajas (Under) {linea_tot}",
            "momio": odds_under,
            "fuente_momio": partido.get("fuente_momio", "Bookmaker"),
            "prob_modelo": sim["prob_under"],
            "prob_implicita": prob_implicita(odds_under),
            "ev_pct": ev_un,
            "kelly_pct": kelly_un,
            "confianza": clasificar_confianza(sim["prob_under"], ev_un),
            "razonamiento": analisis["por_que_marcador"],
        })

    candidatos.sort(key=lambda x: (x["ev_pct"], x["prob_modelo"]), reverse=True)
    return candidatos