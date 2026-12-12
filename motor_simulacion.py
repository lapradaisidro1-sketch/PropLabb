import math
import random


def _poisson_sample(lam: float) -> int:
    """Genera una muestra aleatoria Poisson usando solo librería estándar."""
    if lam <= 0:
        return 0
    l_val = math.exp(-lam)
    k = 0
    p = 1.0
    while p > l_val:
        k += 1
        p *= random.random()
    return k - 1


def calcular_impacto_bajas(bajas: list, deporte: str) -> tuple[float, float, list]:
    """
    Calcula el ajuste de puntos/goles por lesiones (OUT / DOUBTFUL)
    y devuelve (ajuste_local, ajuste_visitante, resumen_bajas_relevantes).
    """
    peso_por_deporte = {
        "NBA": {"OUT": 2.4, "DOUBTFUL": 1.5, "QUESTIONABLE": 0.4},
        "NHL": {"OUT": 0.28, "DOUBTFUL": 0.16, "QUESTIONABLE": 0.05},
        "NFL": {"OUT": 2.1, "DOUBTFUL": 1.2, "QUESTIONABLE": 0.3},
    }
    pesos = peso_por_deporte.get(deporte, peso_por_deporte["NBA"])

    ajuste_local = 0.0
    ajuste_vis = 0.0
    relevantes = []

    for b in bajas:
        estado = str(b.get("estado", "")).upper()
        impacto = 0.0
        for clave, val in pesos.items():
            if clave in estado:
                impacto = val
                break

        if impacto > 0:
            relevantes.append(b)
            if b.get("lado") == "local":
                ajuste_local -= impacto
            else:
                ajuste_vis -= impacto

    # Limitar ajuste máximo para mantener realismo estadístico
    max_cap = 7.5 if deporte in ("NBA", "NFL") else 0.85
    ajuste_local = max(-max_cap, round(ajuste_local, 2))
    ajuste_vis = max(-max_cap, round(ajuste_vis, 2))
    return ajuste_local, ajuste_vis, relevantes


def generar_analisis_partido(partido: dict, sim: dict) -> dict:
    """
    Construye la explicación cuantitativa de por qué se predice cada resultado:
    ganador, marcador final, altas/bajas e impacto de lesiones.
    """
    deporte = partido["deporte"]
    local = partido["local"]
    vis = partido["visitante"]

    pts_l = sim["marcador_local"]
    pts_v = sim["marcador_visitante"]
    prob_l = sim["prob_local"]
    prob_v = sim["prob_visitante"]

    favorito = local if prob_l >= prob_v else vis
    underdog = vis if favorito == local else local
    prob_fav = max(prob_l, prob_v)
    margen = abs(pts_l - pts_v)

    rec_l = partido.get("record_local", "N/D")
    rec_v = partido.get("record_visitante", "N/D")
    prom_l = partido.get("prom_anotados_local", pts_l)
    prom_v = partido.get("prom_anotados_visitante", pts_v)
    perm_l = partido.get("prom_permitidos_local", pts_v)
    perm_v = partido.get("prom_permitidos_visitante", pts_l)

    unidad = "goles" if deporte == "NHL" else "pts"

    # 1. Razón de ganador y línea
    razon_ganador = (
        f"{favorito} se impone en el {prob_fav:.1f}% de las 10,000 simulaciones Monte Carlo "
        f"con un margen proyectado de {margen:.1f} {unidad}. "
        f"En rendimiento de temporada ({local} {rec_l} vs {vis} {rec_v}), "
        f"{local} promedia {prom_l:.1f} {unidad} a favor y permite {perm_l:.1f}, "
        f"mientras {vis} anota {prom_v:.1f} y recibe {perm_v:.1f}."
    )
    if favorito == local:
        razon_ganador += f" Además, {local} capitaliza la ventaja de localía en el modelo."

    # 2. Razón de marcador exacto y Altas/Bajas (Over/Under)
    total_proy = round(pts_l + pts_v, 1)
    linea_total = partido.get("linea_total", total_proy)
    diff_total = round(total_proy - linea_total, 1)
    lado_total = "ALTAS (Over)" if diff_total >= 0 else "BAJAS (Under)"

    if deporte == "NBA":
        ritmo_desc = "ritmo ofensivo acelerado" if total_proy >= 228 else "ritmo controlado de media cancha"
    elif deporte == "NHL":
        ritmo_desc = "alto volumen de tiros a puerta y transiciones" if total_proy >= 6.0 else "duelo cerrado de porterías"
    else:
        ritmo_desc = "eficiencia alta en zona roja y series explosivas" if total_proy >= 46.5 else "predominio defensivo y control de reloj"

    razon_marcador = (
        f"Marcador proyectado: {local} {round(pts_l)} - {round(pts_v)} {vis} "
        f"(Total estimado: {total_proy:.1f} {unidad} frente a la línea de {linea_total:.1f}, "
        f"diferencia de {diff_total:+.1f} hacia {lado_total}). "
        f"El cruce apunta a un {ritmo_desc} al cruzar la eficiencia ofensiva y defensiva de ambos equipos."
    )

    # 3. Impacto de bajas y cambios de rotación
    bajas_rel = sim.get("bajas_relevantes", [])
    aj_l = sim.get("ajuste_local", 0.0)
    aj_v = sim.get("ajuste_visitante", 0.0)

    if bajas_rel:
        nombres = ", ".join(
            f"{b['nombre']} ({b['equipo_abbr']} - {b['estado']})" for b in bajas_rel[:5]
        )
        razon_bajas = (
            f"Reporte médico activo: {nombres}. "
            f"El modelo aplicó un ajuste neto de {aj_l:+.1f} {unidad} a {local} y {aj_v:+.1f} {unidad} a {vis}, "
            f"redistribuyendo el uso ofensivo y minutos hacia los titulares sanos."
        )
    else:
        razon_bajas = (
            "Sin bajas confirmadas de alto impacto (OUT/Doubtful) en el parte médico; "
            "ambas escuadras proyectan su rotación habitual."
        )

    return {
        "por_que_ganador": razon_ganador,
        "por_que_marcador": razon_marcador,
        "impacto_bajas": razon_bajas,
    }


def generar_analisis_prop(prop: dict) -> str:
    """
    Genera la explicación individual de por qué tiene valor cada Player Prop.
    """
    jugador = prop["jugador"]
    mercado = prop["mercado"]
    linea = prop["linea"]
    proy = prop["proyeccion"]
    prom_l5 = prop["promedio_l5"]
    hit_l10 = prop["hit_rate_l10"]
    rank_def = prop["rank_defensa_rival"]
    pick = prop["pick"]
    ev = prop["ev_pct"]
    boost_baja = prop.get("boost_por_baja")

    verbo = "supera" if pick == "OVER" else "queda por debajo de"
    if pick == "OVER" and rank_def >= 18:
        eval_rival = f"defensa rival permisiva (#{rank_def} de la liga en {mercado.lower()})"
    elif pick == "UNDER" and rank_def <= 12:
        eval_rival = f"defensa rival sólida (#{rank_def} limitando {mercado.lower()})"
    else:
        eval_rival = f"rival ubicado #{rank_def} defendiendo esta estadística"

    texto = (
        f"{jugador} {verbo} la línea de {linea} {mercado.lower()} en nuestras simulaciones "
        f"(proyección: {proy:.1f} | promedio L5: {prom_l5:.1f} | acierto L10: {hit_l10}%). "
        f"Enfrenta a una {eval_rival}, generando un valor esperado de {ev:+.1f}%."
    )
    if boost_baja:
        texto += f" Además, absorbe mayor uso ofensivo por la baja de {boost_baja}."
    return texto


def simular_partido(partido: dict, n_sims: int = 10000) -> dict:
    """
    Ejecuta 10,000 simulaciones Monte Carlo para un partido de NBA, NHL o NFL.
    """
    deporte = partido["deporte"]
    bajas = partido.get("bajas", [])
    aj_local, aj_vis, bajas_rel = calcular_impacto_bajas(bajas, deporte)

    # Expectativa base cruzando ataque propio vs defensa rival
    prom_anot_l = partido.get("prom_anotados_local", 112.0 if deporte == "NBA" else (3.1 if deporte == "NHL" else 22.5))
    prom_perm_l = partido.get("prom_permitidos_local", 111.0 if deporte == "NBA" else (3.0 if deporte == "NHL" else 21.5))
    prom_anot_v = partido.get("prom_anotados_visitante", 110.5 if deporte == "NBA" else (2.9 if deporte == "NHL" else 21.0))
    prom_perm_v = partido.get("prom_permitidos_visitante", 112.5 if deporte == "NBA" else (3.1 if deporte == "NHL" else 22.5))

    ventaja_casa = {"NBA": 2.6, "NHL": 0.22, "NFL": 2.2}.get(deporte, 2.0)
    std_dev = {"NBA": 11.5, "NHL": 1.5, "NFL": 10.2}.get(deporte, 10.0)

    media_local = max(0.5, ((prom_anot_l + prom_perm_v) / 2.0) + ventaja_casa + aj_local)
    media_vis = max(0.5, ((prom_anot_v + prom_perm_l) / 2.0) + aj_vis)

    # Semilla determinista por partido para estabilidad entre actualizaciones si no cambian datos
    semilla = sum(ord(c) for c in f"{partido['id']}_{round(media_local, 2)}_{round(media_vis, 2)}")
    rng_state = random.getstate()
    random.seed(semilla)

    wins_local = 0
    wins_vis = 0
    suma_local = 0.0
    suma_vis = 0.0
    overs = 0
    covers_local = 0

    linea_total = partido.get("linea_total", round(media_local + media_vis, 1))
    spread_local = partido.get("spread_local", round(media_vis - media_local, 1))

    for _ in range(n_sims):
        if deporte == "NHL":
            sl = float(_poisson_sample(media_local))
            sv = float(_poisson_sample(media_vis))
            if sl == sv:
                # Desempate Overtime / Shootout ponderado por fuerza ofensiva
                if random.random() < (media_local / (media_local + media_vis)):
                    sl += 1.0
                else:
                    sv += 1.0
        else:
            sl = max(0.0, random.gauss(media_local, std_dev))
            sv = max(0.0, random.gauss(media_vis, std_dev))
            if round(sl) == round(sv):
                if random.random() < 0.52:
                    sl += 2.0 if deporte == "NBA" else 3.0
                else:
                    sv += 2.0 if deporte == "NBA" else 3.0

        suma_local += sl
        suma_vis += sv

        if sl > sv:
            wins_local += 1
        else:
            wins_vis += 1

        if (sl + sv) > linea_total:
            overs += 1

        if (sl + spread_local) > sv:
            covers_local += 1

    random.setstate(rng_state)

    pts_local = round(suma_local / n_sims, 1)
    pts_vis = round(suma_vis / n_sims, 1)
    prob_local = round((wins_local / n_sims) * 100.0, 1)
    prob_vis = round(100.0 - prob_local, 1)
    prob_over = round((overs / n_sims) * 100.0, 1)
    prob_under = round(100.0 - prob_over, 1)
    prob_cover_local = round((covers_local / n_sims) * 100.0, 1)

    sim_res = {
        "simulaciones": n_sims,
        "marcador_local": pts_local,
        "marcador_visitante": pts_vis,
        "total_proyectado": round(pts_local + pts_vis, 1),
        "prob_local": prob_local,
        "prob_visitante": prob_vis,
        "prob_over": prob_over,
        "prob_under": prob_under,
        "prob_cover_local": prob_cover_local,
        "prob_cover_visitante": round(100.0 - prob_cover_local, 1),
        "ajuste_local": aj_local,
        "ajuste_visitante": aj_vis,
        "bajas_relevantes": bajas_rel,
    }
    sim_res["analisis"] = generar_analisis_partido(partido, sim_res)
    return sim_res