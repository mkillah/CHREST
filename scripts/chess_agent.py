"""Train a CHREST model on chess positions, then test its recall of a board.

Run with ordinary Python (not Jython), after installing pychrest (see README.md):

    python scripts/chess_agent.py
"""

import os
import random
import time
from itertools import islice
from pathlib import Path

from pychrest import (
    ChessDomain, Chrest, Scene, load_model, read_scenes, save_model, write_dot,
)

# These are found from this file's location, so it can be run from any folder.
PROJECT = Path(__file__).resolve().parents[1]
DATA = PROJECT / "data" / "positions"
MODELS = PROJECT / "models"


def count_boards(filepath):
    """About how many boards a positions file holds.

    Each board is 8 rows and a blank line, after a 3-line header. Used only to
    show progress, so an approximate count is fine.
    """
    with open(filepath, encoding="utf-8") as file:
        lines = sum(1 for _ in file)
    return max(0, (lines - 3) // 9)


def progress_line(done, total, learned_here, elapsed):
    """One line of training progress, with speed and time left if known."""
    text = f"{done:,} positions learned"
    if total:
        text += f" of about {total:,} ({min(done / total, 1):.1%})"
    if learned_here and elapsed > 0:
        rate = learned_here / elapsed
        text += f", {rate:,.0f} per second"
        if total and rate > 0 and done < total:
            text += f", about {(total - done) / rate / 60:.0f} min left"
    return text


class ChessAgent:
    def __init__(self, checkpoint_file=MODELS / "chess_agent.json",
                 dot_file=MODELS / "chess_brain.dot", fixations=20, seed=1):
        """``fixations`` is the number of eye movements per board in training.

        ``seed`` makes a new model's runs repeatable. A loaded model continues
        from its saved random state instead.
        """
        self.model = Chrest(domain=ChessDomain(), rng=random.Random(seed))
        self.fixations = fixations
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

    def train_from_file(self, filepath, limit=None, silent=False, save_every=None):
        """Learn new positions from a file, then create the templates.

        Positions already learned from the file are skipped.

        ``limit`` is the total to have learned from this file, including in
        earlier sessions. Progress is matched by file name, so give a file a
        new name if you change the positions at its start.

        ``save_every`` saves the model to the checkpoint file after every that
        many positions, so a run that stops partway can resume from the last
        save. Templates are built only at the end, so a mid-run save has none
        until the run finishes.
        """
        name = os.path.basename(filepath)
        done = self.progress.get(name, 0)
        if not silent and done:
            print(f"Skipping {done} positions already learned from {name}")

        # Slots affect which chunks stay in STM, so remove any from an earlier
        # session. Otherwise, resuming would differ from training without a break.
        for node in self.model.ltm.nodes():
            node.item_slots.clear()
            node.position_slots.clear()

        total = None if silent else count_boards(filepath)
        started = time.time()
        learned_here = 0

        for scene in islice(read_scenes(filepath), done, limit):
            # Look around the board, learning from what is seen
            self.model.learn_scene(scene, self.fixations)
            done += 1
            learned_here += 1
            self.progress[name] = done
            if not silent and done % 5000 == 0:
                print(progress_line(done, total, learned_here, time.time() - started),
                      flush=True)
            if save_every and done % save_every == 0:
                self.save()

        templates = self.model.construct_templates()
        if not silent:
            print(f"Training session complete. Nodes: {self.model.ltm.size}, "
                  f"templates: {templates}")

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
    agent.train_from_file(DATA_FILE3, limit=20000)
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
