"""Train on chess positions, save and reload the model, then test its recall.

Run with ordinary Python (not Jython), after installing pychrest (see README.md):

    python scripts/chess_recall.py [data file] [number of positions]
"""

import random
import sys
from itertools import islice
from pathlib import Path

from pychrest import ChessDomain, Chrest, Scene, load_model, read_scenes, save_model

# These are found from this file's location, so it can be run from any folder.
PROJECT = Path(__file__).resolve().parents[1]
DATA_FILE = PROJECT / "data" / "positions" / "lichess_games_chrest10k.txt"
MODEL_FILE = PROJECT / "models" / "chess_model.json"
FIXATIONS = 20

TEST_BOARD = [
    "r.......",
    "pp.k....",
    "b..p.p.p",
    "...R....",
    "....P...",
    ".P...P..",
    "P.....PP",
    "R.....K.",
]


def main() -> None:
    data_file = sys.argv[1] if len(sys.argv) > 1 else DATA_FILE
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 2000

    model = Chrest(domain=ChessDomain(), rng=random.Random(1))
    trained = 0
    for scene in islice(read_scenes(data_file), limit):
        model.learn_scene(scene, FIXATIONS)
        trained += 1
    templates = model.construct_templates()
    print(f"Trained on {trained} positions: {model.ltm.size} nodes, {templates} templates")

    MODEL_FILE.parent.mkdir(exist_ok=True)
    save_model(model, MODEL_FILE)
    model = load_model(MODEL_FILE, domain=ChessDomain())
    print(f"Saved to {MODEL_FILE} and reloaded: {model.ltm.size} nodes")

    scene = Scene.from_rows("test board", TEST_BOARD)
    recalled = model.scan_scene(scene, FIXATIONS)
    print(f"\nPrecision: {scene.precision(recalled):.1%}")
    print(f"Recall:    {scene.recall(recalled):.1%}")
    print(f"Omissions: {scene.errors_of_omission(recalled)}")
    print(f"Wrong:     {scene.errors_of_commission(recalled)}")
    print("\nOriginal    Recalled")
    for original_row, recalled_row in zip(scene.rows(), recalled.rows()):
        print(f"{original_row}    {recalled_row}")


if __name__ == "__main__":
    main()
