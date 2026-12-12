import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

ODDS_BASE = "https://api.the-odds-api.com/v4/sports"

SPORT_KEYS = {
    "NBA": "basketball_nba",
    "NHL": "icehockey_nhl",
    "NFL": "americanfootball_nfl",
}

PROP_MARKETS = {
    "NBA": "player_points,player_rebounds,player_assists,player_threes,player_points_rebounds_assists",
    "NHL": "player_points,player_shots_on_goal,player_goals,player_assists",
    "NFL": "player_pass_yds,player_rush_yds,player_reception_yds,player_receptions,player_anytime_td",
}

PROP_LABELS = {
    "player_points": "Puntos",
    "player_rebounds": "Rebotes",
    "player_assists": "Asistencias",
    "player_threes": "Triples",
    "player_points_rebounds_assists": "Pts + Reb + Ast",
    "player_shots_on_goal": "Tiros a Puerta",
    "player_goals": "Goles",
    "player_pass_yds": "Yardas Pase",
    "player_rush_yds": "Yardas Carrera",
    "player_reception_yds": "Yardas Recepción",
    "player_receptions": "Recepciones",
    "player_anytime_td": "Touchdown",
}


def norm_text(text):
    if not text:
        return ""
    text = text.lower().strip()
    replacements = {
        "á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u", "ñ": "n",
        "la clippers": "los angeles clippers",
        "la lakers": "los angeles lakers",
        "ny rangers": "new york rangers",
        "ny islanders": "new york islanders",
        "ny giants": "new york giants",
        "ny jets": "new york jets",
        "nj devils": "new jersey devils",
        "tb lightning": "tampa bay lightning",
        "sj sharks": "san jose sharks",
        "stl blues": "st louis blues",
        "st. louis": "st louis",
        "utah hockey club": "utah mammoth",
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    text = re.sub(r"[^a-z0-9\s]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def american_to_decimal(odds):
    try:
        o = int(odds)
    except (ValueError, TypeError):
        return 1.91
    if o > 0:
        return round(1.0 + (o / 100.0), 4)
    elif o < 0:
        return round(1.0 + (100.0 / abs(o)), 4)
    return 1.91


def american_to_implied(odds):
    try:
        o = int(odds)
    except (ValueError, TypeError):
        return 0.5238
    if o > 0:
        return 100.0 / (o + 100.0)
    elif o < 0:
        return abs(o) / (abs(o) + 100.0)
    return 0.5238


def decimal_to_american(dec):
    if dec <= 1.01:
        return -10000
    if dec >= 2.0:
        return int(round((dec - 1.0) * 100))
    return int(round(-100.0 / (dec - 1.0)))


def prob_to_american(prob):
    p = max(0.02, min(0.98, float(prob)))
    if p >= 0.5:
        return int(round(-(p / (1.0 - p)) * 100))
    return int(round(((1.0 - p) / p) * 100))


def remove_vig(odds_a, odds_b):
    pa = american_to_implied(odds_a)
    pb = american_to_implied(odds_b)
    total = pa + pb
    if total <= 0:
        return 0.5, 0.5
    return pa / total, pb / total


def fetch_json(url, timeout=15):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "PropLab-Analytics/2.0",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            remaining = resp.headers.get("x-requests-remaining", "?")
            raw = resp.read().decode("utf-8")
            return json.loads(raw), remaining
    except urllib.error.HTTPError as e:
        print(f"[Momios] HTTP {e.code} en {url.split('?')[0]}")
        return None, None
    except Exception as e:
        print(f"[Momios] Error de red: {e}")
        return None, None


def _select_best_bookmaker(bookmakers):
    priority = ["draftkings", "fanduel", "betmgm", "caesars", "pointsbetus", "bovada", "betonlineag"]
    by_key = {b.get("key", ""): b for b in bookmakers}
    for p in priority:
        if p in by_key:
            return by_key[p]
    return bookmakers[0] if bookmakers else None


def fetch_all_odds(games_by_league):
    api_key = os.environ.get("ODDS_API_KEY", "").strip()
    result = {
        "api_configured": bool(api_key),
        "credits_remaining": None,
        "games": {},
        "props": {},
    }

    if not api_key:
        print("[Momios] ODDS_API_KEY no configurada. Usando líneas ESPN + Modelo PropLab.")
        return result

    for league, games in games_by_league.items():
        if not games:
            continue
        sport_key = SPORT_KEYS.get(league)
        if not sport_key:
            continue

        url = (
            f"{ODDS_BASE}/{sport_key}/odds/"
            f"?apiKey={urllib.parse.quote(api_key)}"
            f"&regions=us&markets=h2h,spreads,totals&oddsFormat=american"
        )
        events_data, remaining = fetch_json(url)
        if remaining is not None:
            result["credits_remaining"] = remaining
        if not events_data or not isinstance(events_data, list):
            continue

        for ev in events_data:
            home_norm = norm_text(ev.get("home_team", ""))
            away_norm = norm_text(ev.get("away_team", ""))
            ev_id = ev.get("id", "")
            book = _select_best_bookmaker(ev.get("bookmakers", []))
            if not book:
                continue

            book_title = book.get("title", "Sportsbook")
            parsed_game = {
                "odds_event_id": ev_id,
                "bookmaker": book_title,
                "real": True,
                "h2h": {},
                "spreads": {},
                "totals": {},
            }

            for m in book.get("markets", []):
                mkey = m.get("key")
                outcomes = m.get("outcomes", [])
                if mkey == "h2h":
                    for o in outcomes:
                        oname = norm_text(o.get("name", ""))
                        if oname == home_norm or home_norm in oname or oname in home_norm:
                            parsed_game["h2h"]["home"] = int(o.get("price", -110))
                        elif oname == away_norm or away_norm in oname or oname in away_norm:
                            parsed_game["h2h"]["away"] = int(o.get("price", -110))
                elif mkey == "spreads":
                    for o in outcomes:
                        oname = norm_text(o.get("name", ""))
                        entry = {"point": float(o.get("point", 0)), "price": int(o.get("price", -110))}
                        if oname == home_norm or home_norm in oname or oname in home_norm:
                            parsed_game["spreads"]["home"] = entry
                        elif oname == away_norm or away_norm in oname or oname in away_norm:
                            parsed_game["spreads"]["away"] = entry
                elif mkey == "totals":
                    for o in outcomes:
                        oname = o.get("name", "").lower()
                        entry = {"point": float(o.get("point", 0)), "price": int(o.get("price", -110))}
                        if oname == "over":
                            parsed_game["totals"]["over"] = entry
                        elif oname == "under":
                            parsed_game["totals"]["under"] = entry

            match_key = f"{league}:{away_norm}@{home_norm}"
            result["games"][match_key] = parsed_game

        # Consultar Player Props para los partidos de hoy/mañana (máx. 6 por liga para cuidar cuota)
        matched_today = [
            g for g in games if g.get("day_offset", 9) in (0, 1)
        ][:6]

        for g in matched_today:
            h_n = norm_text(g.get("home_name", ""))
            a_n = norm_text(g.get("away_name", ""))
            g_odds = None
            for k, v in result["games"].items():
                if not k.startswith(f"{league}:"):
                    continue
                if (h_n in k or k.endswith(h_n)) and (a_n in k or a_n.split()[-1] in k):
                    g_odds = v
                    break
            if not g_odds or not g_odds.get("odds_event_id"):
                continue

            ev_id = g_odds["odds_event_id"]
            markets = PROP_MARKETS.get(league, "")
            prop_url = (
                f"{ODDS_BASE}/{sport_key}/events/{ev_id}/odds"
                f"?apiKey={urllib.parse.quote(api_key)}"
                f"&regions=us&markets={markets}&oddsFormat=american"
            )
            time.sleep(0.35)
            prop_data, rem = fetch_json(prop_url)
            if rem is not None:
                result["credits_remaining"] = rem
            if not prop_data or not isinstance(prop_data, dict):
                continue

            p_book = _select_best_bookmaker(prop_data.get("bookmakers", []))
            if not p_book:
                continue

            game_id = g["id"]
            result["props"][game_id] = []
            by_player_market = {}

            for m in p_book.get("markets", []):
                mkey = m.get("key", "")
                stat_label = PROP_LABELS.get(mkey, mkey)
                for o in m.get("outcomes", []):
                    player_raw = o.get("description") or o.get("name", "")
                    side = o.get("name", "").lower()
                    point = o.get("point")
                    price = o.get("price")
                    if not player_raw or point is None or price is None:
                        continue
                    pkey = (norm_text(player_raw), mkey, float(point))
                    if pkey not in by_player_market:
                        by_player_market[pkey] = {
                            "player_name": player_raw,
                            "player_norm": norm_text(player_raw),
                            "market_key": mkey,
                            "stat_label": stat_label,
                            "line": float(point),
                            "over_odds": None,
                            "under_odds": None,
                            "bookmaker": p_book.get("title", "Sportsbook"),
                            "real": True,
                        }
                    if side == "over":
                        by_player_market[pkey]["over_odds"] = int(price)
                    elif side == "under":
                        by_player_market[pkey]["under_odds"] = int(price)

            result["props"][game_id] = list(by_player_market.values())

    return result
