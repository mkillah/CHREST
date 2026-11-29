"""Run from the project folder: python -m unittest"""

import os
import random
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from chess_agent import ChessAgent
from pychrest import (
    ChessDomain, Chrest, ChrestConfig, Fixation, FixationType, ItemSquare, Learner,
    Modality, Node, Pattern, Scene, ShortTermMemory, Square, load_model,
    read_scenes, save_model, write_dot,
)
from pychrest.templates import fill_slots

BOARD = [
    "r...k..r",
    "pp...ppp",
    "..n.....",
    "...p....",
    "...P....",
    "..N.....",
    "PP...PPP",
    "R...K..R",
]


def snapshot(model):
    """Everything about a model's LTM, in a form that can be compared."""
    def ref(node):
        return node and (node.image.modality, node.id)

    return [
        (ref(node), node.contents, node.image,
         [(link.test, ref(link.child)) for link in node.children],
         [ref(other) for other in node.semantic_links],
         ref(node.associated_node), ref(node.named_by),
         [ref(other) for other in node.action_links],
         node.item_slots, node.position_slots)
        for node in model.ltm.nodes()
    ]


class PatternTests(unittest.TestCase):
    def test_matches(self):
        ab, abc = Pattern.verbal("AB"), Pattern.verbal("ABC")
        self.assertTrue(ab.matches(abc))
        self.assertFalse(abc.matches(ab))
        self.assertFalse(ab.with_finished(True).matches(abc))
        self.assertFalse(ab.with_finished(True).matches(ab))
        self.assertTrue(ab.matches(ab.with_finished(True)))
        self.assertFalse(ab.matches(Pattern.visual("ABC")))

    def test_remove(self):
        abc = Pattern.verbal("ABC", finished=True)
        self.assertEqual(abc.remove(Pattern.verbal("AB")),
                         Pattern.verbal("C", finished=True))
        self.assertEqual(abc.remove(Pattern.verbal("AXC")),
                         Pattern.verbal("BC", finished=True))
        self.assertEqual(abc.remove(abc), Pattern.verbal(""))
        self.assertEqual(abc.remove(Pattern.verbal("ABC")),
                         Pattern.verbal("", finished=True))


class ShortTermMemoryTests(unittest.TestCase):
    def test_keeps_most_informative_match(self):
        stm = ShortTermMemory(2)
        big = Node(1, Pattern.visual("A"), Pattern.visual("ABCD"))
        stm.add(big)
        stm.add(Node(2, Pattern.visual("X"), Pattern.visual("X")))
        small = Node(3, Pattern.visual("A"), Pattern.visual("A"))
        stm.add(small)
        self.assertEqual(list(stm), [big, small])


class LearningTests(unittest.TestCase):
    def test_first_exposures(self):
        model = Chrest()
        pattern = Pattern.verbal("AB")
        node = model.recognise_and_learn(pattern)
        self.assertEqual(node.contents, Pattern.verbal("A"))
        self.assertEqual(node.image, Pattern.verbal(""))
        self.assertEqual(model.clock, 10_000)

        self.assertIs(model.recognise_and_learn(pattern), node)
        self.assertEqual(node.image, Pattern.verbal("A"))
        self.assertEqual(model.clock, 12_000)

    def test_learns_to_recall_similar_patterns(self):
        model = Chrest()
        patterns = [Pattern.verbal(word, finished=True) for word in ("DAG", "DAX", "BIF")]
        for _ in range(30):
            for pattern in patterns:
                model.recognise_and_learn(pattern)
        for pattern in patterns:
            self.assertEqual(model.recall(pattern).items, pattern.items)

    def test_learns_nothing_while_busy_or_if_rho_is_zero(self):
        model = Chrest()
        model.recognise_and_learn(Pattern.verbal("A"), time=0)
        model.recognise_and_learn(Pattern.verbal("B"), time=5_000)
        self.assertEqual(model.ltm.size, 1)

        model = Chrest(ChrestConfig(rho=0.0))
        model.recognise_and_learn(Pattern.verbal("A"))
        self.assertEqual(model.ltm.size, 0)

    def test_associations_and_names(self):
        model = Chrest()
        first, second = Pattern.verbal("AB"), Pattern.verbal("XY")
        picture, name = Pattern.visual(["round", "red"]), Pattern.verbal(["apple"])
        for _ in range(20):
            model.learn_association(first, second)
            model.learn_name(picture, name)
        self.assertEqual(model.recall_association(first), second)
        self.assertEqual(model.recall_name(picture), name)

    def test_oldest_end_marker_is_used(self):
        # Expected values are from running the same steps in chrest.jar.
        model = Chrest(domain=ChessDomain())
        ids = [model.recognise_and_learn(Pattern()).id for _ in range(5)]
        self.assertEqual(ids[:4], [1, 2, 3, 1])
        self.assertEqual((model.clock, model.ltm.size), (10_000, 3))

    def test_learner_can_be_replaced(self):
        class NoFamiliarisation(Learner):
            def familiarise(self, model, node, pattern):
                return node

        model = Chrest(learner=NoFamiliarisation())
        for _ in range(5):
            node = model.recognise_and_learn(Pattern.verbal("AB"))
        self.assertEqual(node.image, Pattern.verbal(""))


class TemplateTests(unittest.TestCase):
    def test_slots_are_formed_and_filled(self):
        core = Pattern.visual(ItemSquare("P", column, 2) for column in range(1, 5))
        model = Chrest()
        node = model.ltm.new_node(core, core)
        model.ltm.root(core).add_child(core, node)
        for item, column, row in [("N", 1, 1), ("N", 6, 3), ("B", 7, 5), ("Q", 7, 5)]:
            test = Pattern.visual([ItemSquare(item, column, row)])
            node.add_child(test, model.ltm.new_node(core.append(test), core.append(test)))

        self.assertEqual(model.construct_templates(), 1)
        self.assertEqual(node.item_slots, {"N"})
        self.assertEqual(node.position_slots, {(7, 5)})

        knight, rook, king = (
            ItemSquare("N", 3, 3), ItemSquare("R", 7, 5), ItemSquare("K", 8, 8))
        fill_slots(node, Pattern.visual([knight, rook, king]))
        self.assertEqual(node.filled_slots, [knight, rook])
        model.recognise(core)
        self.assertEqual(node.filled_slots, [])


class SceneTests(unittest.TestCase):
    def test_coordinates_and_scores(self):
        scene = Scene.from_rows("small", ["a..", "..b"])
        self.assertEqual(list(scene.view(Square(0, 1), 1)),
                         [ItemSquare("a", 1, 1), ItemSquare("b", 3, 2)])
        recalled = Scene.from_rows("recalled", ["a.x", "..."])
        self.assertEqual(scene.precision(recalled), 0.5)
        self.assertEqual(scene.recall(recalled), 0.5)
        self.assertEqual(scene.errors_of_omission(recalled), 1)
        self.assertEqual(scene.errors_of_commission(recalled), 1)

    def test_read_scenes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "scenes.txt")
            with open(path, "w") as file:
                file.write("visual-search\n2 3\n\na..\n..b\n\n...\nc..\n")
            self.assertEqual([scene.rows() for scene in read_scenes(path)],
                             [["a..", "..b"], ["...", "c.."]])

    def test_read_scenes_skips_only_a_cut_off_last_scene(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "scenes.txt")
            start = "visual-search\n2 3\n\na..\n..b\n\n"
            for ending in ("d..\n", "d", "d..\n."):
                with open(path, "w") as file:
                    file.write(start + ending)
                with self.assertWarnsRegex(UserWarning, "incomplete"):
                    self.assertEqual(len(list(read_scenes(path))), 1)
            for ending in ("d\n...\n", "d....."):
                with open(path, "w") as file:
                    file.write(start + ending)
                with self.assertRaisesRegex(ValueError, "bad row"):
                    list(read_scenes(path))


class ChessTests(unittest.TestCase):
    def setUp(self):
        self.domain = ChessDomain()
        self.scene = Scene.from_rows("board", BOARD)

    def moves(self, row, column):
        return set(self.domain.movement_squares(self.scene, Square(row, column)))

    def test_moves(self):
        self.assertEqual(self.moves(6, 0), {(5, 0), (4, 0)})  # white pawn, from start
        self.assertEqual(self.moves(1, 0), {(2, 0), (3, 0)})  # black pawn, from start
        self.assertEqual(self.moves(4, 3), set())             # blocked pawn
        self.assertEqual(self.moves(7, 7), {(7, 6), (7, 5)})  # rook
        self.assertEqual(self.moves(5, 2), {                  # knight, with a capture
            (3, 1), (3, 3), (4, 0), (4, 4), (6, 4), (7, 1), (7, 3)})
        self.assertEqual(self.moves(0, 1), set())             # empty square

    def test_normalise(self):
        knight, pawn = ItemSquare("N", 1, 1), ItemSquare("P", 5, 5)
        self.assertEqual(self.domain.normalise(Pattern.visual([knight, pawn, knight])),
                         Pattern.visual([pawn, knight]))


class PerceptionTests(unittest.TestCase):
    def test_training_improves_recall_and_is_repeatable(self):
        def train():
            model = Chrest(domain=ChessDomain(), rng=random.Random(3))
            for _ in range(100):
                model.learn_scene(scene, 20)
            return model

        scene = Scene.from_rows("board", BOARD)
        untrained = Chrest(domain=ChessDomain(), rng=random.Random(3))
        self.assertEqual(untrained.scan_scene(scene).count_items(), 0)

        model = train()
        self.assertEqual(snapshot(model), snapshot(train()))
        recalled = model.scan_scene(scene)
        self.assertGreater(scene.recall(recalled), 0.3)
        self.assertEqual(scene.precision(recalled), 1.0)  # it has seen nothing else
        self.assertEqual(len(model.perceiver.fixations), 21)

    def test_works_on_scenes_that_are_not_square(self):
        model = Chrest(rng=random.Random(1))
        scene = Scene.from_rows("wide", ["a....b..c", "..d......"])
        for _ in range(50):
            model.learn_scene(scene, 20)
            model.scan_scene(scene, 20)
        self.assertGreater(model.ltm.size, 0)

    def test_heuristics_can_be_replaced(self):
        def corner(perceiver):
            return Fixation(FixationType.GLOBAL, Square(0, 0))

        model = Chrest(heuristics=[corner])
        model.scan_scene(Scene.from_rows("board", BOARD), 3)
        self.assertEqual([f.square for f in model.perceiver.fixations],
                         [(4, 4), (0, 0), (0, 0), (0, 0)])

    def test_learns_to_predict_a_move(self):
        model = Chrest(domain=ChessDomain(), rng=random.Random(2))
        scene, move = Scene.from_rows("board", BOARD), ItemSquare("N", 5, 5)
        for _ in range(30):
            model.learn_scene_and_move(scene, move)
        self.assertEqual(model.predict_moves(scene)[0][0], move)


class PersistenceTests(unittest.TestCase):
    def test_training_resumes_exactly_where_it_stopped(self):
        scene = Scene.from_rows("board", BOARD)

        def train(model):
            for _ in range(60):
                model.learn_scene_and_move(scene, ItemSquare("N", 5, 5))
                model.learn_name(scene.view(Square(0, 0), 1), Pattern.verbal(["corner"]))
            model.construct_templates()
            model.scan_scene(scene)

        # The chess domain only accepts pieces, so use the generic one for names.
        model = Chrest(ChrestConfig(min_template_level=1), rng=random.Random(5))
        train(model)
        model.metadata["note"] = "trained"
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "model.json")
            save_model(model, path)
            loaded = load_model(path)
            with self.assertRaisesRegex(ValueError, "domain"):
                load_model(path, domain=ChessDomain())
            self.assertEqual(os.listdir(folder), ["model.json"])
        self.assertEqual(loaded.metadata, {"note": "trained"})

        for _ in range(2):  # compare straight away, then after more training
            self.assertEqual(snapshot(loaded), snapshot(model))
            self.assertEqual(loaded.clock, model.clock)
            for modality in Modality:
                self.assertEqual([(n.id, n.filled_slots) for n in loaded.stm[modality]],
                                 [(n.id, n.filled_slots) for n in model.stm[modality]])
            train(model)
            train(loaded)


class ExportTests(unittest.TestCase):
    def test_write_dot(self):
        model = Chrest()
        picture = model.recognise_and_learn(Pattern.visual(['say "hi"']))
        picture.add_action_link(model.recognise_and_learn(Pattern.action(["go"])))
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "model.dot")
            write_dot(model, path)
            with open(path, encoding="utf-8") as file:
                text = file.read()
        self.assertIn(r'vis -> n1 [label="< say \"hi\" >"]', text)
        self.assertIn("act -> n2", text)
        self.assertIn('n1 -> n2 [label="M"', text)


class ChessAgentTests(unittest.TestCase):
    def test_resumed_training_matches_uninterrupted_training(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            data, checkpoint, dot = (
                os.path.join(folder, name) for name in ("data.txt", "a.json", "a.dot"))
            boards = [BOARD, BOARD[::-1], [row[::-1] for row in BOARD]] * 10
            with open(data, "w") as file:
                file.write("visual-search\n8 8\n")
                file.writelines(row + "\n" for board in boards for row in board)

            whole = ChessAgent(checkpoint, dot)
            whole.train_from_file(data)

            agent = ChessAgent(checkpoint, dot)
            agent.load()  # there is nothing to load yet
            agent.train_from_file(data, limit=12)
            self.assertEqual(agent.progress, {"data.txt": 12})
            agent.save()

            agent = ChessAgent(checkpoint, dot)
            agent.load()
            agent.train_from_file(data, limit=5)  # already past this limit
            self.assertEqual(agent.progress, {"data.txt": 12})
            agent.train_from_file(data)
            agent.train_from_file(data)  # nothing is left to learn
            self.assertEqual(agent.progress, {"data.txt": 30})

        self.assertEqual(snapshot(agent.model), snapshot(whole.model))
        self.assertEqual(agent.model.clock, whole.model.clock)


if __name__ == "__main__":
    unittest.main()
