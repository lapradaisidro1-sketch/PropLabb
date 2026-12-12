import math
import random

from momios import (
    american_to_decimal,
    american_to_implied,
    norm_text,
    prob_to_american,
    remove_vig,
)

N_SIMS = 10000

LEAGUE_BASELINES = {
    "NBA": {"mean_pts": 114.5, "std_pts": 11.8, "pace": 99.2},
    "NHL": {"mean_goals": 3.12, "shared_lambda": 0.42},
    "NFL": {"mean_pts": 22.8, "std_pts": 9.6, "pace": 63.5},
}


def _parse_win_pct(record_str):
    try:
        parts = [int(x) for x in str(record_str).split("-")[:2]]
        total = sum(parts)
        if total <= 0:
            return 0.50
        return max(0.20, min(0.82, parts[0] / total))
    except Exception:
        return 0.50


def _poisson_sample(lam, rng):
    if lam <= 0:
        return 0
    if lam < 30.0:
        l_bound = math.exp(-lam)
        k = 0
        p = 1.0
        while p > l_bound:
            k += 1
            p *= rng.random()
        return k - 1
    return max(0, int(round(rng.gauss(lam, math.sqrt(lam)))))


def _evaluate_injury_boost(team_abbr, injuries_map, league):
    team_injs = injuries_map.get(team_abbr, [])
    key_outs = []
    for inj in team_injs:
        st = inj.get("status", "").lower()
        if "out" in st or "doubtful" in st:
            key_outs.append(inj.get("name", "Titular"))

    if not key_outs:
        return {
            "has_boost": False,
            "multiplier": 1.0,
            "missing_players": [],
            "note": "",
        }

    capped = key_outs[:2]
    if league == "NBA":
        mult = 1.0 + (0.065 * len(capped))
        note = f"+{int(round((mult - 1) * 100))}% Usage/Minutos por baja de {', '.join(capped)}"
    elif league == "NHL":
        mult = 1.0 + (0.055 * len(capped))
        note = f"+{int(round((mult - 1) * 100))}% Tiempo hielo/Tiros por baja de {', '.join(capped)}"
    else:
        mult = 1.0 + (0.06 * len(capped))
        note = f"+{int(round((mult - 1) * 100))}% Targets/Acarreos por baja de {', '.join(capped)}"

    return {
        "has_boost": True,
        "multiplier": round(mult, 4),
        "missing_players": capped,
        "note": note,
    }


def simulate_game(game, book_odds, rng):
    league = game["league"]
    home_wp = _parse_win_pct(game.get("home_record", "0-0"))
    away_wp = _parse_win_pct(game.get("away_record", "0-0"))

    home_inj = _evaluate_injury_boost(game["home_abbr"], game.get("injuries", {}), league)
    away_inj = _evaluate_injury_boost(game["away_abbr"], game.get("injuries", {}), league)

    # Penalización ligera de eficiencia ofensiva del equipo con bajas clave
    home_penalty = 0.975 if home_inj["has_boost"] else 1.0
    away_penalty = 0.975 if away_inj["has_boost"] else 1.0

    # Extraer líneas reales (The Odds API -> ESPN pickcenter -> Modelo)
    active_odds = book_odds if book_odds else game.get("espn_odds", {})
    is_real_odds = bool(active_odds and (active_odds.get("h2h") or active_odds.get("totals") or active_odds.get("spreads")))
    bookmaker = active_odds.get("bookmaker", "Modelo PropLab") if is_real_odds else "Modelo PropLab"

    totals_info = active_odds.get("totals", {})
    market_total = (totals_info.get("over") or totals_info.get("under") or {}).get("point")

    spreads_info = active_odds.get("spreads", {})
    market_home_spread = (spreads_info.get("home") or {}).get("point")

    if league in ("NBA", "NFL"):
        base = LEAGUE_BASELINES[league]
        mean_pts = base["mean_pts"]
        std_pts = base["std_pts"]
        home_adv = 2.6 if league == "NBA" else 1.8

        strength_diff = (home_wp - away_wp) * (16.0 if league == "NBA" else 11.0)
        raw_home = (mean_pts + (home_adv / 2.0) + (strength_diff / 2.0)) * home_penalty
        raw_away = (mean_pts - (home_adv / 2.0) - (strength_diff / 2.0)) * away_penalty

        # Anclar ligeramente al total del mercado si existe para calibrar ritmo
        if market_total and market_total > 0:
            raw_sum = raw_home + raw_away
            scale = (0.65 * market_total + 0.35 * raw_sum) / raw_sum
            raw_home *= scale
            raw_away *= scale

        pace_est = round(base["pace"] * ((raw_home + raw_away) / (2.0 * mean_pts)), 1)

        home_wins = 0
        home_covers = 0
        overs = 0
        sum_h = 0.0
        sum_a = 0.0

        line_total = float(market_total) if market_total else round(raw_home + raw_away - 0.5, 1)
        line_spread = float(market_home_spread) if market_home_spread is not None else round(-(raw_home - raw_away), 1)

        for _ in range(N_SIMS):
            pace_shock = rng.gauss(0.0, std_pts * 0.35)
            hs = max(0.0, rng.gauss(raw_home + pace_shock, std_pts * 0.92))
            as_ = max(0.0, rng.gauss(raw_away + pace_shock, std_pts * 0.92))
            sum_h += hs
            sum_a += as_
            if hs > as_:
                home_wins += 1
            elif hs == as_ and rng.random() < 0.5:
                home_wins += 1
            if (hs + line_spread) > as_:
                home_covers += 1
            if (hs + as_) > line_total:
                overs += 1

        proj_home = int(round(sum_h / N_SIMS))
        proj_away = int(round(sum_a / N_SIMS))
        if proj_home == proj_away:
            proj_home += 1

    else:  # NHL Poisson Bivariado
        base = LEAGUE_BASELINES["NHL"]
        shared = base["shared_lambda"]
        strength_diff = (home_wp - away_wp) * 0.85
        lam_home = max(1.6, (base["mean_goals"] + 0.14 + strength_diff / 2.0 - shared) * home_penalty)
        lam_away = max(1.5, (base["mean_goals"] - 0.14 - strength_diff / 2.0 - shared) * away_penalty)

        if market_total and market_total > 0:
            raw_sum = lam_home + lam_away + 2 * shared
            scale = (0.60 * market_total + 0.40 * raw_sum) / raw_sum
            lam_home *= scale
            lam_away *= scale

        pace_est = round((lam_home + lam_away + 2 * shared) * 9.8, 1)  # Tiros/ritmo proyectado
        line_total = float(market_total) if market_total else 6.0
        line_spread = float(market_home_spread) if market_home_spread is not None else -1.5

        home_wins = 0
        home_covers = 0
        overs = 0
        sum_h = 0
        sum_a = 0

        for _ in range(N_SIMS):
            g0 = _poisson_sample(shared, rng)
            hs = _poisson_sample(lam_home, rng) + g0
            as_ = _poisson_sample(lam_away, rng) + g0
            sum_h += hs
            sum_a += as_
            if hs > as_:
                home_wins += 1
            elif hs == as_ and rng.random() < 0.52:
                home_wins += 1
            if (hs + line_spread) > as_:
                home_covers += 1
            if (hs + as_) > line_total:
                overs += 1

        proj_home = int(round(sum_h / N_SIMS))
        proj_away = int(round(sum_a / N_SIMS))
        if proj_home == proj_away:
            proj_home += 1

    p_home_win = home_wins / N_SIMS
    p_away_win = 1.0 - p_home_win
    p_home_cov = home_covers / N_SIMS
    p_away_cov = 1.0 - p_home_cov
    p_over = overs / N_SIMS
    p_under = 1.0 - p_over

    h2h = active_odds.get("h2h", {})
    home_ml_odds = h2h.get("home") if h2h.get("home") is not None else prob_to_american(p_home_win)
    away_ml_odds = h2h.get("away") if h2h.get("away") is not None else prob_to_american(p_away_win)

    sp_home_odds = (spreads_info.get("home") or {}).get("price", -110)
    sp_away_odds = (spreads_info.get("away") or {}).get("price", -110)
    ov_odds = (totals_info.get("over") or {}).get("price", -110)
    un_odds = (totals_info.get("under") or {}).get("price", -110)

    game_picks = []

    def build_market_pick(pick_id, market_label, selection, line_val, prob_model, odds_am, opp_odds_am, real_flag):
        dec = american_to_decimal(odds_am)
        if real_flag and opp_odds_am is not None:
            imp_fair, _ = remove_vig(odds_am, opp_odds_am)
        else:
            imp_fair = american_to_implied(odds_am)
        edge = (prob_model - imp_fair) * 100.0
        ev = ((prob_model * dec) - 1.0) * 100.0
        b = dec - 1.0
        kelly_full = ((b * prob_model) - (1.0 - prob_model)) / b if b > 0 else 0.0
        kelly_quarter = max(0.0, min(0.05, kelly_full * 0.25))

        return {
            "id": pick_id,
            "type": "game",
            "league": game["league"],
            "game_id": game["id"],
            "matchup": f"{game['away_abbr']} @ {game['home_abbr']}",
            "day_offset": game["day_offset"],
            "day_label": game["day_label"],
            "time_mst": game["time_mst"],
            "entity": selection,
            "market": market_label,
            "line": line_val,
            "projection": f"{proj_away}-{proj_home}",
            "odds": int(odds_am),
            "decimal_odds": dec,
            "bookmaker": bookmaker if real_flag else "Modelo PropLab",
            "real_odds": real_flag,
            "model_prob": round(prob_model * 100.0, 1),
            "implied_prob": round(imp_fair * 100.0, 1),
            "edge": round(edge, 1),
            "ev": round(ev, 1),
            "kelly_pct": round(kelly_quarter * 100.0, 2),
            "has_injury_boost": home_inj["has_boost"] or away_inj["has_boost"],
            "injury_note": home_inj["note"] or away_inj["note"],
            "streak_hits": 0,
            "streak_sample": 0,
            "is_streak_4": False,
        }

    # Mejor lado Moneyline
    if p_home_win >= p_away_win:
        game_picks.append(
            build_market_pick(
                f"{game['id']}_ml_h", "Moneyline", f"{game['home_name']} ML", 0,
                p_home_win, home_ml_odds, away_ml_odds, bool(h2h.get("home") is not None)
            )
        )
    else:
        game_picks.append(
            build_market_pick(
                f"{game['id']}_ml_a", "Moneyline", f"{game['away_name']} ML", 0,
                p_away_win, away_ml_odds, home_ml_odds, bool(h2h.get("away") is not None)
            )
        )

    # Mejor lado Spread
    if p_home_cov >= p_away_cov:
        lbl = f"{game['home_abbr']} {line_spread:+g}"
        game_picks.append(
            build_market_pick(
                f"{game['id']}_sp_h", "Spread", lbl, line_spread,
                p_home_cov, sp_home_odds, sp_away_odds, bool(spreads_info.get("home"))
            )
        )
    else:
        away_sp = -line_spread
        lbl = f"{game['away_abbr']} {away_sp:+g}"
        game_picks.append(
            build_market_pick(
                f"{game['id']}_sp_a", "Spread", lbl, away_sp,
                p_away_cov, sp_away_odds, sp_home_odds, bool(spreads_info.get("away"))
            )
        )

    # Mejor lado Total
    if p_over >= p_under:
        game_picks.append(
            build_market_pick(
                f"{game['id']}_tot_o", "Total Puntos", f"Over {line_total}", line_total,
                p_over, ov_odds, un_odds, bool(totals_info.get("over"))
            )
        )
    else:
        game_picks.append(
            build_market_pick(
                f"{game['id']}_tot_u", "Total Puntos", f"Under {line_total}", line_total,
                p_under, un_odds, ov_odds, bool(totals_info.get("under"))
            )
        )

    game_summary = {
        "id": game["id"],
        "league": game["league"],
        "day_offset": game["day_offset"],
        "day_label": game["day_label"],
        "time_mst": game["time_mst"],
        "status_detail": game["status_detail"],
        "home_abbr": game["home_abbr"],
        "away_abbr": game["away_abbr"],
        "home_name": game["home_name"],
        "away_name": game["away_name"],
        "home_logo": game["home_logo"],
        "away_logo": game["away_logo"],
        "home_record": game["home_record"],
        "away_record": game["away_record"],
        "proj_home": proj_home,
        "proj_away": proj_away,
        "proj_total": round(proj_home + proj_away, 1),
        "pace_est": pace_est,
        "home_win_prob": round(p_home_win * 100.0, 1),
        "away_win_prob": round(p_away_win * 100.0, 1),
        "market_spread": line_spread,
        "market_total": line_total,
        "real_odds": is_real_odds,
        "bookmaker": bookmaker,
        "injuries": game.get("injuries", {}),
        "home_injury_boost": home_inj,
        "away_injury_boost": away_inj,
    }

    return game_summary, game_picks


def simulate_player_props(game, real_props_list, rng):
    league = game["league"]
    injuries_map = game.get("injuries", {})
    real_by_key = {(p["player_norm"], p["market_key"]): p for p in (real_props_list or [])}

    prop_picks = []
    players_out = []

    stat_defaults = {
        "NBA": [
            ("player_points", "Puntos"),
            ("player_rebounds", "Rebotes"),
            ("player_assists", "Asistencias"),
            ("player_threes", "Triples"),
            ("player_points_rebounds_assists", "Pts + Reb + Ast"),
        ],
        "NHL": [
            ("player_shots_on_goal", "Tiros a Puerta"),
            ("player_points", "Puntos"),
            ("player_goals", "Goles"),
            ("player_assists", "Asistencias"),
        ],
        "NFL": [
            ("player_pass_yds", "Yardas Pase"),
            ("player_rush_yds", "Yardas Carrera"),
            ("player_reception_yds", "Yardas Recepción"),
            ("player_receptions", "Recepciones"),
        ],
    }

    for player in game.get("players", []):
        logs = player.get("logs", {})
        if not logs:
            continue

        boost_info = _evaluate_injury_boost(player["team"], injuries_map, league)
        mult = boost_info["multiplier"]

        player_card = {
            "id": f"{game['id']}_{player['id']}",
            "league": league,
            "game_id": game["id"],
            "matchup": f"{game['away_abbr']} @ {game['home_abbr']}",
            "day_offset": game["day_offset"],
            "day_label": game["day_label"],
            "name": player["name"],
            "team": player["team"],
            "opponent": player["opponent"],
            "position": player.get("position", ""),
            "headshot": player.get("headshot", ""),
            "has_injury_boost": boost_info["has_boost"],
            "injury_note": boost_info["note"],
            "props": [],
        }

        for mkey, mlabel in stat_defaults.get(league, []):
            series = logs.get(mkey)
            if not series or len(series) < 3:
                continue

            l5 = series[:5]
            avg_l10 = sum(series) / len(series)
            avg_l5 = sum(l5) / len(l5)
            weighted_mean = ((0.60 * avg_l5) + (0.40 * avg_l10)) * mult

            variance = sum((x - avg_l10) ** 2 for x in series) / max(1, len(series) - 1)
            std_dev = max(0.65, math.sqrt(variance))

            real_entry = real_by_key.get((player["norm"], mkey))
            if real_entry:
                line = real_entry["line"]
                over_odds = real_entry["over_odds"] if real_entry["over_odds"] is not None else -110
                under_odds = real_entry["under_odds"] if real_entry["under_odds"] is not None else -110
                book_name = real_entry["bookmaker"]
                is_real = True
            else:
                # Línea justa redondeada a .5 cuando el libro aún no abre ese prop
                base_line = round((0.5 * avg_l5 + 0.5 * avg_l10) * 2.0) / 2.0
                if base_line == int(base_line):
                    base_line += 0.5
                line = max(0.5, base_line)
                over_odds = -110
                under_odds = -110
                book_name = "Modelo PropLab"
                is_real = False

            # Simulación Monte Carlo de 10,000 escenarios para el jugador
            over_hits = 0
            under_hits = 0
            use_poisson = league == "NHL" or mkey in ("player_threes", "player_receptions", "player_anytime_td")

            for _ in range(N_SIMS):
                if use_poisson:
                    sim_val = _poisson_sample(max(0.1, weighted_mean), rng)
                else:
                    sim_val = max(0.0, rng.gauss(weighted_mean, std_dev))
                if sim_val > line:
                    over_hits += 1
                elif sim_val < line:
                    under_hits += 1

            valid_sims = max(1, over_hits + under_hits)
            p_over = over_hits / valid_sims
            p_under = under_hits / valid_sims

            if p_over >= p_under:
                side = "Over"
                prob_model = p_over
                odds_am = over_odds
                opp_am = under_odds
                l5_hits = sum(1 for v in l5 if v > line)
            else:
                side = "Under"
                prob_model = p_under
                odds_am = under_odds
                opp_am = over_odds
                l5_hits = sum(1 for v in l5 if v < line)

            dec = american_to_decimal(odds_am)
            if is_real:
                imp_fair, _ = remove_vig(odds_am, opp_am)
            else:
                imp_fair = 0.50

            edge = (prob_model - imp_fair) * 100.0
            ev = ((prob_model * dec) - 1.0) * 100.0
            b = dec - 1.0
            kelly_full = ((b * prob_model) - (1.0 - prob_model)) / b if b > 0 else 0.0
            kelly_quarter = max(0.0, min(0.05, kelly_full * 0.25))
            is_streak_4 = len(l5) >= 4 and l5_hits >= 4

            pick_obj = {
                "id": f"{game['id']}_{player['id']}_{mkey}",
                "type": "prop",
                "league": league,
                "game_id": game["id"],
                "matchup": f"{game['away_abbr']} @ {game['home_abbr']}",
                "day_offset": game["day_offset"],
                "day_label": game["day_label"],
                "time_mst": game["time_mst"],
                "entity": f"{player['name']} ({player['team']})",
                "player_name": player["name"],
                "team": player["team"],
                "market": mlabel,
                "selection": f"{side} {line} {mlabel}",
                "side": side,
                "line": line,
                "projection": round(weighted_mean, 1),
                "l5_values": l5,
                "l5_avg": round(avg_l5, 1),
                "l10_avg": round(avg_l10, 1),
                "odds": int(odds_am),
                "decimal_odds": dec,
                "bookmaker": book_name,
                "real_odds": is_real,
                "model_prob": round(prob_model * 100.0, 1),
                "implied_prob": round(imp_fair * 100.0, 1),
                "edge": round(edge, 1),
                "ev": round(ev, 1),
                "kelly_pct": round(kelly_quarter * 100.0, 2),
                "has_injury_boost": boost_info["has_boost"],
                "injury_note": boost_info["note"],
                "streak_hits": l5_hits,
                "streak_sample": len(l5),
                "is_streak_4": is_streak_4,
            }

            prop_picks.append(pick_obj)
            player_card["props"].append(pick_obj)

        if player_card["props"]:
            players_out.append(player_card)

    return players_out, prop_picks
