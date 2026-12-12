import os
import json
import random

from equipos import ZONA_MST, fetch_schedule_and_context
from momios import fetch_all_odds, norm_text
from picks import N_SIMS, simulate_game, simulate_player_props

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_JSON = os.path.join(BASE_DIR, "data.json")


def _match_game_odds(game, odds_games_map):
    league = game["league"]
    h_n = norm_text(game["home_name"])
    a_n = norm_text(game["away_name"])
    exact = f"{league}:{a_n}@{h_n}"
    if exact in odds_games_map:
        return odds_games_map[exact]

    h_last = h_n.split()[-1] if h_n else ""
    a_last = a_n.split()[-1] if a_n else ""
    for k, v in odds_games_map.items():
        if not k.startswith(f"{league}:"):
            continue
        if h_last and a_last and h_last in k and a_last in k:
            return v
    return {}


def main():
    print("[PropLab] Iniciando actualización en horario Hermosillo, Sonora (MST)...")
    now_mst, games_by_league = fetch_schedule_and_context(days_ahead=2)

    total_games = sum(len(v) for v in games_by_league.values())
    print(f"[PropLab] Partidos detectados (Hoy/+2 días): {total_games}")

    odds_bundle = fetch_all_odds(games_by_league)
    rng = random.Random(int(now_mst.strftime("%Y%m%d%H")))

    all_game_summaries = []
    all_picks = []
    all_players = []

    for league in ("NBA", "NHL", "NFL"):
        for game in games_by_league.get(league, []):
            book_odds = _match_game_odds(game, odds_bundle["games"])
            g_summary, g_picks = simulate_game(game, book_odds, rng)
            all_game_summaries.append(g_summary)
            all_picks.extend(g_picks)

            real_props = odds_bundle["props"].get(game["id"], [])
            p_cards, p_picks = simulate_player_props(game, real_props, rng)
            all_players.extend(p_cards)
            all_picks.extend(p_picks)

    # Ordenar picks por EV % descendente
    all_picks.sort(key=lambda x: (x["real_odds"], x["ev"], x["edge"]), reverse=True)
    streaks = [p for p in all_picks if p["type"] == "prop" and p["is_streak_4"]]
    streaks.sort(key=lambda x: (x["streak_hits"], x["model_prob"]), reverse=True)

    real_picks_count = sum(1 for p in all_picks if p["real_odds"])

    payload = {
        "meta": {
            "updated_at_mst": now_mst.strftime("%d/%m/%Y %I:%M %p MST"),
            "updated_label": f"Hoy {now_mst.strftime('%I:%M %p MST')}",
            "simulations": N_SIMS,
            "api_configured": odds_bundle["api_configured"],
            "credits_remaining": odds_bundle["credits_remaining"],
            "real_picks_count": real_picks_count,
            "counts": {
                "NBA": len(games_by_league["NBA"]),
                "NHL": len(games_by_league["NHL"]),
                "NFL": len(games_by_league["NFL"]),
            },
        },
        "games": all_game_summaries,
        "picks": all_picks,
        "players": all_players,
        "streaks": streaks,
    }

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(
        f"[PropLab] Listo -> {OUTPUT_JSON} | "
        f"Partidos: {len(all_game_summaries)} | Picks: {len(all_picks)} | "
        f"Momios reales: {real_picks_count}"
    )


if __name__ == "__main__":
    main()
