"""Train a CHREST model on chess positions, then test its recall of a board.

Run with ordinary Python (not Jython), after installing pychrest (see README.md):

    python scripts/chess_agent.py
"""

import os
from itertools import islice
from pathlib import Path

from pychrest import (
    ChessDomain, Chrest, Scene, Square, load_model, read_scenes, save_model, write_dot,
)

# These are found from this file's location, so it can be run from any folder.
PROJECT = Path(__file__).resolve().parents[1]
DATA = PROJECT / "data" / "positions"
MODELS = PROJECT / "models"


class ChessAgent:
    def __init__(self, checkpoint_file=MODELS / "chess_agent.json",
                 dot_file=MODELS / "chess_brain.dot"):
        self.model = Chrest(domain=ChessDomain())
        self.checkpoint_file = checkpoint_file
        self.dot_file = dot_file

    @property
    def progress(self):
        """How many positions have been learned from each data file, by name.

        This is saved as part of the model, so the two always agree.
        """
        return self.model.metadata.setdefault("positions_learned", {})

    def save(self):
        """Save the whole model, and a drawing of its network for Graphviz."""
        for file in (self.checkpoint_file, self.dot_file):
            Path(file).parent.mkdir(parents=True, exist_ok=True)
        save_model(self.model, self.checkpoint_file)
        print(f"Model saved to: {self.checkpoint_file} {self.progress}")
        write_dot(self.model, self.dot_file)
        print(f"Structural brain exported to: {self.dot_file}")

    def load(self):
        """Load the saved model, if there is one. No retraining is needed."""
        if os.path.exists(self.checkpoint_file):
            self.model = load_model(self.checkpoint_file, domain=ChessDomain())
            print(f"Model loaded. Nodes: {self.model.ltm.size} {self.progress}")
        else:
            print("No checkpoint found. Starting with a fresh model.")

    def train_from_file(self, filepath, limit=None, silent=False):
        """Learn the positions in a file, skipping any already learned from it.

        ``limit`` is the total to have learned from this file, including in
        earlier sessions. Progress is matched by file name, so give a file a
        new name if you change the positions at its start.
        """
        name = os.path.basename(filepath)
        done = self.progress.get(name, 0)
        if not silent and done:
            print(f"Skipping {done} positions already learned from {name}")

        for scene in islice(read_scenes(filepath), done, limit):
            # Learn the whole board as one pattern
            pattern = scene.view(Square(4, 4), 8)
            self.model.recognise_and_learn(self.model.domain.normalise(pattern))
            done += 1
            self.progress[name] = done
            if not silent and done % 1000 == 0:
                print(f"Learned {done} positions...")

        if not silent:
            print(f"Training session complete. Nodes: {self.model.ltm.size}")

    def analyze_position(self, piece_map, fixations=30):
        """Recall a board, print it beside the original, and return the recall."""
        scene = Scene.from_rows("CurrentAnalysis", piece_map)
        recalled = self.model.scan_scene(scene, fixations)

        print("\n" + "=" * 50)
        print("RECALL ANALYSIS")
        print("=" * 50)
        print(f"Precision: {scene.precision(recalled):.1%}")
        print(f"Recall: {scene.recall(recalled):.1%}")
        print(f"Omissions (Missed):    {scene.errors_of_omission(recalled)}")
        print(f"Commissions (Wrong):   {scene.errors_of_commission(recalled)}")

        print(f"\n{'ORIGINAL BOARD':<26}RECALLED IMAGE")
        print(f"{'-' * 14:<26}{'-' * 14}")
        for original_row, recalled_row in zip(scene.rows(), recalled.rows()):
            print(f"{original_row:<26}{recalled_row}")
        print("-" * 40)

        # To predict moves as well, train with model.learn_scene_and_move, then
        # call model.predict_moves(scene, fixations).
        return recalled


# --- USAGE ---
if __name__ == "__main__":
    DATA_FILE = DATA / "chess_data.txt"
    DATA_FILE2 = DATA / "lichess_games_chrest.txt"
    DATA_FILE3 = DATA / "persona_1000elo.txt"

    agent = ChessAgent()

    # 1. LOAD: restore the saved model, if there is one
    agent.load()

    # 2. TRAIN: continue from where the last session stopped
    agent.train_from_file(DATA_FILE3, limit=1000000)
    agent.save()

    # 3. ANALYZE: side-by-side display
    test_board = [
        "r.......",
        "pp.k....",
        "b..p.p.p",
        "...R....",
        "....P...",
        ".P...P..",
        "P.....PP",
        "R.....K.",
    ]
    agent.analyze_position(test_board)
