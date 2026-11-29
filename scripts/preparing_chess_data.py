"""Convert Lichess games (CSV) into board positions for CHREST.

By default, this saves the position after every half-move (one player's turn).
The starting position is not saved, as it is the same in every game.

Give it a CSV file from data/raw, and a new file to create in data/positions.
Run it from the project folder, for example (all on one line):

    python scripts/preparing_chess_data.py data/raw/lichess_games.csv
        data/positions/lichess_every10.txt --every 10

Add --limit 1000 to stop after 1,000 games.
"""

import argparse
import csv
from collections import Counter

import chess


def board_rows(board):
    return str(board).replace(" ", "")


def game_positions(moves, every=1):
    """The position after every ``every`` half-moves.

    Raises ValueError if any move is invalid.
    """
    board = chess.Board()
    positions = []
    for number, move in enumerate(moves.split(), start=1):
        board.push_san(move)
        if number % every == 0:
            positions.append(board_rows(board))
    return positions


def convert(csv_path, output_path, limit=None, every=1):
    """Write positions from up to ``limit`` valid games, and return the counts."""
    counts = Counter()
    seen = set()
    # Mode "x" stops with an error if the output file already exists.
    with open(csv_path, encoding="utf-8", newline="") as games, \
            open(output_path, "x", encoding="utf-8", newline="\n") as output:
        output.write("visual-search\n8 8\n\n")
        for game in csv.DictReader(games):
            if limit is not None and counts["games"] >= limit:
                break
            if game["id"] in seen:
                counts["duplicates"] += 1
                continue
            seen.add(game["id"])
            try:
                positions = game_positions(game["moves"], every)
            except ValueError:
                counts["invalid"] += 1
                continue
            counts["games"] += 1
            counts["positions"] += len(positions)
            output.writelines(position + "\n\n" for position in positions)
    return counts


def positive_int(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def main():
    parser = argparse.ArgumentParser(description="Convert Lichess games for CHREST.")
    parser.add_argument("csv_path")
    parser.add_argument("output_path", help="must not exist yet")
    parser.add_argument("--limit", type=positive_int, help="maximum number of games")
    parser.add_argument("--every", type=positive_int, default=1, metavar="N",
                        help="save a position every N half-moves (default: 1, "
                             "which saves every position)")
    args = parser.parse_args()

    try:
        counts = convert(args.csv_path, args.output_path, args.limit, args.every)
    except FileExistsError:
        parser.error(f"{args.output_path} already exists: choose another name")
    print(f"Saved {counts['positions']} positions from {counts['games']} games")
    print(f"Skipped {counts['duplicates']} duplicates and {counts['invalid']} invalid games")


if __name__ == "__main__":
    main()
