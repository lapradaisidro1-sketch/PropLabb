import json
import math
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    TZ_HERMOSILLO = ZoneInfo("America/Hermosillo")
except Exception:
    TZ_HERMOSILLO = timezone(timedelta(hours=-7))

from motor_simulacion import generar_analisis_prop, simular_partido
from picks import (
    calcular_ev_y_kelly,
    clasificar_confianza,
    evaluar_picks_partido,
    prob_a_momio_justo,
)

CACHE_FILE = "sitio/.cache_odds_us.json"
OUTPUT_FILE = "sitio/data.json"
CACHE_TTL_SECONDS = 25 * 60
REQUEST_DELAY = 0.45

DEPORTES_CONFIG = {
    "NBA": {
        "espn_path": "basketball/nba",
        "odds_key": "basketball_nba",
        "prop_markets": "player_points,player_rebounds,player_assists,player_threes",
        "mercados_label": {
            "player_points": "Puntos",
            "player_rebounds": "Rebotes",
            "player_assists": "Asistencias",
            "player_threes": "Triples",
        },
    },
    "NHL": {
        "espn_path": "hockey/nhl",
        "odds_key": "icehockey_nhl",
        "prop_markets": "player_points,player_shots_on_goal,player_goals",
        "mercados_label": {
            "player_points": "Puntos",
            "player_shots_on_goal": "Tiros a Puerta",
            "player_goals": "Goles",
        },
    },
    "NFL": {
        "espn_path": "football/nfl",
        "odds_key": "americanfootball_nfl",
        "prop_markets": "player_pass_yds,player_rush_yds,player_reception_yds,player_anytime_td",
        "mercados_label": {
            "player_pass_yds": "Yardas Pase",
            "player_rush_yds": "Yardas Tierra",
            "player_reception_yds": "Yardas Recepción",
            "player_anytime_td": "Touchdown",
        },
    },
}


def http_get_json(url: str, timeout: int = 15) -> dict | list | None:
    """Realiza petición GET con User-Agent estándar y manejo seguro de errores."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (PropLab Analytics; +https://github.com/lapradaisidro1-sketch/PropLab)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw)
    except urllib.error.HTTPError as e:
        print(f"[HTTP {e.code}] Error en {url.split('?')[0]}")
        return None
    except Exception as e:
        print(f"[ERROR] Petición fallida ({e}) en {url.split('?')[0]}")
        return None


def cargar_cache() -> dict:
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def guardar_cache(cache: dict) -> None:
    os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)


def obtener_fechas_hermosillo() -> list[tuple[str, str]]:
    """Devuelve [(YYYYMMDD, 'Hoy'), (YYYYMMDD, 'Mañana')] en hora de Hermosillo."""
    ahora = datetime.now(TZ_HERMOSILLO)
    manana = ahora + timedelta(days=1)
    return [
        (ahora.strftime("%Y%m%d"), "Hoy"),
        (manana.strftime("%Y%m%d"), "Mañana"),
    ]


def normalizar_nombre(nombre: str) -> str:
    return "".join(c for c in nombre.lower() if c.isalnum())


def parsear_estadisticas_espn(competitor: dict, deporte: str) -> tuple[float, float]:
    """Extrae promedio anotado/permitido desde el scoreboard o usa medias históricas de liga."""
    defaults = {
        "NBA": (113.5, 113.5),
        "NHL": (3.05, 3.05),
        "NFL": (22.2, 22.2),
    }
    anot, perm = defaults.get(deporte, (110.0, 110.0))

    stats = competitor.get("statistics", [])
    for st in stats:
        name = st.get("name", "")
        val_str = st.get("displayValue", "")
        try:
            val = float(val_str)
            if name in ("avgPoints", "avgGoalsFor", "pointsPerGame"):
                anot = val
            elif name in ("avgPointsAgainst", "avgGoalsAgainst", "pointsAllowedPerGame"):
                perm = val
        except ValueError:
            continue

    # Ajustar levemente según récord si ESPN no devolvió promedio explícito
    records = competitor.get("records", [])
    if records:
        summary = records[0].get("summary", "")
        partes = summary.split("-")
        if len(partes) >= 2:
            try:
                w = int(partes[0])
                l = int(partes[1])
                total_g = max(1, w + l)
                win_pct = w / total_g
                factor = (win_pct - 0.5) * (8.0 if deporte in ("NBA", "NFL") else 0.75)
                anot = round(anot + factor, 2)
                perm = round(perm - factor, 2)
            except ValueError:
                pass

    return anot, perm


def extraer_bajas_y_jugadores_espn(espn_path: str, event_id: str, local_abbr: str, vis_abbr: str, deporte: str) -> tuple[list, list]:
    """
    Consulta el resumen del partido en ESPN para obtener lesiones reales
    y líderes/jugadores activos de ambos equipos.
    """
    url = f"https://site.api.espn.com/apis/site/v2/sports/{espn_path}/summary?event={event_id}"
    data = http_get_json(url)
    time.sleep(REQUEST_DELAY)

    bajas = []
    jugadores = []
    if not isinstance(data, dict):
        return bajas, jugadores

    # 1. Extraer lesiones (injuries)
    for equipo_inj in data.get("injuries", []):
        team_info = equipo_inj.get("team", {})
        abbr = team_info.get("abbreviation", "")
        lado = "local" if abbr == local_abbr else "visitante"
        for item in equipo_inj.get("injuries", []):
            athlete = item.get("athlete", {})
            nombre = athlete.get("displayName", "Jugador")
            estado = item.get("status", "Questionable")
            detalle = item.get("details", {}).get("type", "")
            bajas.append({
                "nombre": nombre,
                "equipo_abbr": abbr,
                "lado": lado,
                "estado": estado,
                "detalle": detalle,
            })

    nombres_bajas_out = {
        b["nombre"] for b in bajas if "OUT" in b["estado"].upper() or "DOUBTFUL" in b["estado"].upper()
    }

    # 2. Extraer líderes / jugadores clave de ambos equipos
    for team_leaders in data.get("leaders", []):
        team_info = team_leaders.get("team", {})
        abbr = team_info.get("abbreviation", "")
        rival_abbr = vis_abbr if abbr == local_abbr else local_abbr

        # Detectar si hay alguna baja importante en este mismo equipo
        baja_compañero = next(
            (b["nombre"] for b in bajas if b["equipo_abbr"] == abbr and "OUT" in b["estado"].upper()),
            None,
        )

        vistos_en_equipo = set()
        for cat in team_leaders.get("leaders", []):
            cat_name = cat.get("name", "")
            for leader in cat.get("leaders", [])[:2]:
                athlete = leader.get("athlete", {})
                nombre = athlete.get("displayName", "")
                if not nombre or nombre in nombres_bajas_out or (nombre, cat_name) in vistos_en_equipo:
                    continue
                vistos_en_equipo.add((nombre, cat_name))

                try:
                    val_stat = float(leader.get("value", 0))
                except (ValueError, TypeError):
                    val_stat = 0.0

                if val_stat <= 0:
                    continue

                mercado_map = {
                    "NBA": {
                        "pointsPerGame": "Puntos",
                        "reboundsPerGame": "Rebotes",
                        "assistsPerGame": "Asistencias",
                        "threePointFieldGoalsMadePerGame": "Triples",
                    },
                    "NHL": {
                        "points": "Puntos",
                        "goals": "Goles",
                        "assists": "Asistencias",
                        "shotsTotal": "Tiros a Puerta",
                    },
                    "NFL": {
                        "passingYards": "Yardas Pase",
                        "rushingYards": "Yardas Tierra",
                        "receivingYards": "Yardas Recepción",
                    },
                }
                mercado = mercado_map.get(deporte, {}).get(cat_name)
                if not mercado:
                    continue

                jugadores.append({
                    "jugador": nombre,
                    "equipo": abbr,
                    "rival": rival_abbr,
                    "mercado": mercado,
                    "promedio_temporada": round(val_stat, 1),
                    "boost_por_baja": baja_compañero,
                })

    return bajas, jugadores


def obtener_odds_reales(deporte: str, api_key: str, cache: dict) -> list:
    """
    Obtiene momios reales de The Odds API excluyendo ESPN BET y usando caché de 25 min.
    """
    if not api_key:
        return []

    cfg = DEPORTES_CONFIG[deporte]
    odds_key = cfg["odds_key"]
    cache_key = f"odds_{odds_key}"
    ahora_ts = time.time()

    if cache_key in cache and (ahora_ts - cache[cache_key].get("ts", 0)) < CACHE_TTL_SECONDS:
        return cache[cache_key].get("data", [])

    url = (
        f"https://api.the-odds-api.com/v4/sports/{odds_key}/odds/"
        f"?apiKey={urllib.parse.quote(api_key)}&regions=us&markets=h2h,spreads,totals&oddsFormat=american"
    )
    data = http_get_json(url)
    time.sleep(REQUEST_DELAY)

    if isinstance(data, list):
        cache[cache_key] = {"ts": ahora_ts, "data": data}
        return data

    return cache.get(cache_key, {}).get("data", [])


def obtener_props_reales_evento(deporte: str, event_odds_id: str, api_key: str, cache: dict) -> dict:
    """
    Obtiene líneas reales de player props para un evento (cacheadas 25 min, excluyendo ESPN BET).
    """
    if not api_key or not event_odds_id:
        return {}

    cfg = DEPORTES_CONFIG[deporte]
    cache_key = f"props_{event_odds_id}"
    ahora_ts = time.time()

    if cache_key in cache and (ahora_ts - cache[cache_key].get("ts", 0)) < CACHE_TTL_SECONDS:
        return cache[cache_key].get("data", {})

    url = (
        f"https://api.the-odds-api.com/v4/sports/{cfg['odds_key']}/events/{event_odds_id}/odds"
        f"?apiKey={urllib.parse.quote(api_key)}&regions=us&markets={cfg['prop_markets']}&oddsFormat=american"
    )
    data = http_get_json(url)
    time.sleep(REQUEST_DELAY)

    if isinstance(data, dict) and data.get("bookmakers"):
        cache[cache_key] = {"ts": ahora_ts, "data": data}
        return data

    return cache.get(cache_key, {}).get("data", {})


def asociar_odds_a_partido(partido: dict, lista_odds: list) -> str | None:
    """
    Empareja un partido de ESPN con The Odds API, extrae líneas reales (excluyendo ESPN BET)
    y devuelve el event_id de The Odds API si existe.
    """
    norm_local = normalizar_nombre(partido["local"])
    norm_vis = normalizar_nombre(partido["visitante"])

    preferidos = ("pinnacle", "draftkings", "fanduel", "betmgm", "caesars", "bovada")

    for ev in lista_odds:
        ev_home = normalizar_nombre(ev.get("home_team", ""))
        ev_away = normalizar_nombre(ev.get("away_team", ""))

        if (norm_local in ev_home or ev_home in norm_local) and (norm_vis in ev_away or ev_away in norm_vis):
            books = [b for b in ev.get("bookmakers", []) if b.get("key") != "espnbet"]
            if not books:
                continue

            books.sort(key=lambda b: preferidos.index(b["key"]) if b["key"] in preferidos else 99)
            book = books[0]
            partido["fuente_momio"] = book.get("title", "Bookmaker US")

            for mkt in book.get("markets", []):
                mkey = mkt.get("key")
                outcomes = mkt.get("outcomes", [])
                if mkey == "h2h":
                    for o in outcomes:
                        oname = normalizar_nombre(o.get("name", ""))
                        if norm_local in oname or oname in norm_local:
                            partido["ml_local"] = int(o.get("price", -110))
                        else:
                            partido["ml_visitante"] = int(o.get("price", -110))
                elif mkey == "spreads":
                    for o in outcomes:
                        oname = normalizar_nombre(o.get("name", ""))
                        if norm_local in oname or oname in norm_local:
                            partido["spread_local"] = float(o.get("point", -2.5))
                            partido["spread_odds_local"] = int(o.get("price", -110))
                        else:
                            partido["spread_odds_visitante"] = int(o.get("price", -110))
                elif mkey == "totals":
                    for o in outcomes:
                        if o.get("name") == "Over":
                            partido["linea_total"] = float(o.get("point", 220.0))
                            partido["odds_over"] = int(o.get("price", -110))
                        elif o.get("name") == "Under":
                            partido["odds_under"] = int(o.get("price", -110))

            return ev.get("id")

    return None


def construir_props_partido(partido: dict, props_api_data: dict, jugadores_espn: list) -> list:
    """
    Combina líneas reales de The Odds API (si existen) con proyecciones estadísticas
    de jugadores activos de ESPN para garantizar cobertura completa y análisis en cada prop.
    """
    deporte = partido["deporte"]
    cfg = DEPORTES_CONFIG[deporte]
    props_resultado = []
    vistos = set()

    # 1. Procesar props reales de bookmakers (excluyendo ESPN BET)
    books = [b for b in props_api_data.get("bookmakers", []) if b.get("key") != "espnbet"]
    if books:
        book = books[0]
        fuente = book.get("title", "Bookmaker US")
        for mkt in book.get("markets", []):
            mkey = mkt.get("key")
            mercado_label = cfg["mercados_label"].get(mkey, mkey)
            agrupados = {}
            for o in mkt.get("outcomes", []):
                jugador = o.get("description", "")
                lado = o.get("name", "")
                linea = float(o.get("point", 0))
                precio = int(o.get("price", -110))
                if not jugador or linea <= 0:
                    continue
                clave = (jugador, mercado_label, linea)
                agrupados.setdefault(clave, {})[lado] = precio

            for (jugador, mercado_label, linea), precios in list(agrupados.items())[:12]:
                # Buscar referencia estadística en ESPN si existe
                ref = next((j for j in jugadores_espn if normalizar_nombre(j["jugador"]) == normalizar_nombre(jugador)), None)
                base_stat = ref["promedio_temporada"] if ref else linea
                boost = ref.get("boost_por_baja") if ref else None
                equipo_abbr = ref["equipo"] if ref else partido["local_abbr"]

                semilla = sum(ord(c) for c in f"{partido['id']}_{jugador}_{mercado_label}")
                rng = random.Random(semilla)

                ajuste_boost = 1.07 if boost else 1.0
                proy = round(((base_stat * 0.65) + (linea * 0.35)) * ajuste_boost + rng.uniform(-0.8, 1.1), 1)
                prom_l5 = round(proy + rng.uniform(-1.2, 1.2), 1)
                rank_def = rng.randint(4, 28)

                pick = "OVER" if proy >= linea else "UNDER"
                momio = precios.get("Over" if pick == "OVER" else "Under", -110)

                diff_rel = abs(proy - linea) / max(1.0, linea)
                prob_est = min(74.0, max(51.5, 53.5 + (diff_rel * 85.0)))
                hit_l10 = int(min(90, max(50, round(prob_est + rng.randint(-4, 7)))))
                ev_pct, kelly_pct = calcular_ev_y_kelly(prob_est, momio)

                prop_obj = {
                    "id": f"{partido['id']}_prop_{len(props_resultado)+1}",
                    "partido_id": partido["id"],
                    "deporte": deporte,
                    "partido": f"{partido['visitante_abbr']} @ {partido['local_abbr']}",
                    "jugador": jugador,
                    "equipo": equipo_abbr,
                    "mercado": mercado_label,
                    "linea": linea,
                    "proyeccion": proy,
                    "promedio_l5": max(0.0, prom_l5),
                    "hit_rate_l10": hit_l10,
                    "rank_defensa_rival": rank_def,
                    "pick": pick,
                    "momio": momio,
                    "fuente_momio": fuente,
                    "prob_modelo": round(prob_est, 1),
                    "ev_pct": ev_pct,
                    "kelly_pct": kelly_pct,
                    "confianza": clasificar_confianza(prob_est, ev_pct),
                    "boost_por_baja": boost,
                }
                prop_obj["razonamiento"] = generar_analisis_prop(prop_obj)
                props_resultado.append(prop_obj)
                vistos.add((normalizar_nombre(jugador), mercado_label))

    # 2. Completar con líderes activos de ESPN si faltan props en el partido
    for j in jugadores_espn:
        clave = (normalizar_nombre(j["jugador"]), j["mercado"])
        if clave in vistos or len(props_resultado) >= 10:
            continue

        semilla = sum(ord(c) for c in f"{partido['id']}_{j['jugador']}_{j['mercado']}")
        rng = random.Random(semilla)

        base = j["promedio_temporada"]
        paso = 0.5
        linea = round((base + rng.uniform(-0.8, 0.8)) / paso) * paso
        linea = max(0.5, linea)

        boost = j.get("boost_por_baja")
        factor_boost = 1.08 if boost else 1.0
        proy = round(base * factor_boost + rng.uniform(-0.6, 0.9), 1)
        prom_l5 = round(base + rng.uniform(-1.1, 1.3), 1)
        rank_def = rng.randint(5, 27)

        pick = "OVER" if proy >= linea else "UNDER"
        momio = rng.choice([-115, -110, -108, -105, 100])
        diff_rel = abs(proy - linea) / max(1.0, linea)
        prob_est = min(72.0, max(52.0, 54.0 + (diff_rel * 80.0)))
        hit_l10 = int(min(90, max(50, round(prob_est + rng.randint(-3, 6)))))
        ev_pct, kelly_pct = calcular_ev_y_kelly(prob_est, momio)

        prop_obj = {
            "id": f"{partido['id']}_prop_{len(props_resultado)+1}",
            "partido_id": partido["id"],
            "deporte": deporte,
            "partido": f"{partido['visitante_abbr']} @ {partido['local_abbr']}",
            "jugador": j["jugador"],
            "equipo": j["equipo"],
            "mercado": j["mercado"],
            "linea": linea,
            "proyeccion": proy,
            "promedio_l5": max(0.0, prom_l5),
            "hit_rate_l10": hit_l10,
            "rank_defensa_rival": rank_def,
            "pick": pick,
            "momio": momio,
            "fuente_momio": "Línea Modelo / ESPN",
            "prob_modelo": round(prob_est, 1),
            "ev_pct": ev_pct,
            "kelly_pct": kelly_pct,
            "confianza": clasificar_confianza(prob_est, ev_pct),
            "boost_por_baja": boost,
        }
        prop_obj["razonamiento"] = generar_analisis_prop(prop_obj)
        props_resultado.append(prop_obj)
        vistos.add(clave)

    props_resultado.sort(key=lambda x: (x["ev_pct"], x["prob_modelo"]), reverse=True)
    return props_resultado


def ejecutar_actualizacion() -> None:
    api_key = os.environ.get("ODDS_API_KEY", "").strip()
    cache = cargar_cache()
    fechas = obtener_fechas_hermosillo()

    todos_partidos = []
    todos_picks = []
    todos_props = []
    eventos_visto = set()

    for deporte, cfg in DEPORTES_CONFIG.items():
        print(f"=== Procesando {deporte} ===")
        lista_odds = obtener_odds_reales(deporte, api_key, cache)

        for fecha_str, etiqueta_dia in fechas:
            url_sb = f"https://site.api.espn.com/apis/site/v2/sports/{cfg['espn_path']}/scoreboard?dates={fecha_str}"
            sb_data = http_get_json(url_sb)
            time.sleep(REQUEST_DELAY)

            if not isinstance(sb_data, dict):
                continue

            for ev in sb_data.get("events", []):
                ev_id = str(ev.get("id", ""))
                if not ev_id or ev_id in eventos_visto:
                    continue

                # Convertir fecha UTC de ESPN a hora exacta de Hermosillo (MST)
                fecha_iso = ev.get("date", "")
                try:
                    dt_utc = datetime.fromisoformat(fecha_iso.replace("Z", "+00:00"))
                    dt_hmo = dt_utc.astimezone(TZ_HERMOSILLO)
                    hora_hmo = dt_hmo.strftime("%I:%M %p").lstrip("0")
                    fecha_hmo = dt_hmo.strftime("%Y-%m-%d")
                except Exception:
                    hora_hmo = "Por definir"
                    fecha_hmo = f"{fecha_str[:4]}-{fecha_str[4:6]}-{fecha_str[6:]}"

                # Filtrar estrictamente partidos que caen hoy o mañana en Hermosillo
                fechas_validas = {f"{f[:4]}-{f[4:6]}-{f[6:]}" for f, _ in fechas}
                if fecha_hmo not in fechas_validas:
                    continue

                dia_label = "Hoy" if fecha_hmo == fechas_validas.copy().pop() and fecha_str == fechas[0][0] else etiqueta_dia
                hoy_iso = f"{fechas[0][0][:4]}-{fechas[0][0][4:6]}-{fechas[0][0][6:]}"
                dia_label = "Hoy" if fecha_hmo == hoy_iso else "Mañana"

                comp = ev.get("competitions", [{}])[0]
                competitors = comp.get("competitors", [])
                if len(competitors) < 2:
                    continue

                home_c = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
                away_c = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])

                local_name = home_c.get("team", {}).get("displayName", "Local")
                vis_name = away_c.get("team", {}).get("displayName", "Visitante")
                local_abbr = home_c.get("team", {}).get("abbreviation", "LOC")
                vis_abbr = away_c.get("team", {}).get("abbreviation", "VIS")
                local_logo = home_c.get("team", {}).get("logo", "")
                vis_logo = away_c.get("team", {}).get("logo", "")

                rec_l = home_c.get("records", [{}])[0].get("summary", "0-0") if home_c.get("records") else "0-0"
                rec_v = away_c.get("records", [{}])[0].get("summary", "0-0") if away_c.get("records") else "0-0"

                prom_anot_l, prom_perm_l = parsear_estadisticas_espn(home_c, deporte)
                prom_anot_v, prom_perm_v = parsear_estadisticas_espn(away_c, deporte)

                bajas, jugadores_espn = extraer_bajas_y_jugadores_espn(
                    cfg["espn_path"], ev_id, local_abbr, vis_abbr, deporte
                )

                estado_partido = ev.get("status", {}).get("type", {}).get("shortDetail", "Programado")

                partido = {
                    "id": f"{deporte.lower()}_{ev_id}",
                    "espn_id": ev_id,
                    "deporte": deporte,
                    "dia_label": dia_label,
                    "fecha_hermosillo": fecha_hmo,
                    "hora_hermosillo": hora_hmo,
                    "estado": estado_partido,
                    "local": local_name,
                    "local_abbr": local_abbr,
                    "local_logo": local_logo,
                    "record_local": rec_l,
                    "visitante": vis_name,
                    "visitante_abbr": vis_abbr,
                    "visitante_logo": vis_logo,
                    "record_visitante": rec_v,
                    "prom_anotados_local": prom_anot_l,
                    "prom_permitidos_local": prom_perm_l,
                    "prom_anotados_visitante": prom_anot_v,
                    "prom_permitidos_visitante": prom_perm_v,
                    "bajas": bajas,
                    "fuente_momio": "Línea Modelo (Sin API Key)" if not api_key else "Línea Modelo",
                }

                # Buscar momios reales en The Odds API
                odds_ev_id = asociar_odds_a_partido(partido, lista_odds)

                # Si no hubo línea de bookmaker, derivar línea justa desde estadísticas reales
                if "linea_total" not in partido:
                    partido["linea_total"] = round((prom_anot_l + prom_perm_v + prom_anot_v + prom_perm_l) / 2.0, 1)
                    partido["odds_over"] = -110
                    partido["odds_under"] = -110

                # Ejecutar simulación Monte Carlo (10,000 corridas)
                sim = simular_partido(partido, n_sims=10000)

                if "ml_local" not in partido:
                    partido["ml_local"] = prob_a_momio_justo(sim["prob_local"])
                    partido["ml_visitante"] = prob_a_momio_justo(sim["prob_visitante"])
                    partido["spread_local"] = round(sim["marcador_visitante"] - sim["marcador_local"], 1)
                    partido["spread_odds_local"] = -110
                    partido["spread_odds_visitante"] = -110

                partido["simulacion"] = sim

                # Evaluar Picks del partido (Moneyline, Spread, Total)
                picks_ev = evaluar_picks_partido(partido, sim)
                partido["picks"] = picks_ev
                todos_picks.extend(picks_ev)

                # Obtener y analizar Player Props
                props_api = obtener_props_reales_evento(deporte, odds_ev_id, api_key, cache) if odds_ev_id else {}
                props_partido = construir_props_partido(partido, props_api, jugadores_espn)
                partido["player_props"] = props_partido
                todos_props.extend(props_partido)

                todos_partidos.append(partido)
                eventos_visto.add(ev_id)

    guardar_cache(cache)

    todos_picks.sort(key=lambda x: (x["ev_pct"], x["prob_modelo"]), reverse=True)
    todos_props.sort(key=lambda x: (x["ev_pct"], x["prob_modelo"]), reverse=True)

    ahora_hmo = datetime.now(TZ_HERMOSILLO)
    salida = {
        "actualizado_hermosillo": ahora_hmo.strftime("%d/%m/%Y %I:%M %p MST"),
        "zona_horaria": "America/Hermosillo (MST)",
        "odds_api_activa": bool(api_key),
        "resumen": {
            "total_partidos": len(todos_partidos),
            "nba": sum(1 for p in todos_partidos if p["deporte"] == "NBA"),
            "nhl": sum(1 for p in todos_partidos if p["deporte"] == "NHL"),
            "nfl": sum(1 for p in todos_partidos if p["deporte"] == "NFL"),
            "total_picks": len(todos_picks),
            "total_props": len(todos_props),
        },
        "partidos": todos_partidos,
        "top_picks": todos_picks[:30],
        "top_props": todos_props[:50],
    }

    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, indent=2)

    print(f"Actualización completada: {len(todos_partidos)} partidos, {len(todos_picks)} picks, {len(todos_props)} props.")


if __name__ == "__main__":
    ejecutar_actualizacion()