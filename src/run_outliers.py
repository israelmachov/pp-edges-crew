# src/run_outliers.py
from dotenv import load_dotenv
from src.pipeline_market_outliers import build_market_outliers_board

load_dotenv()

if __name__ == "__main__":
    df = build_market_outliers_board(
        season="2025-26",
        books_list=["draftkings","fanduel","betmgm"],
        min_books_required=3,
        line_outlier_threshold=1.0
    )
    print(
        df.head(25)[
            [
                "commence_time","away_team","home_team",
                "player_norm","book","line","fair_line",
                "line_delta_vs_fair","abs_delta",
                "minutes_risk","score"
            ]
        ]
    )

