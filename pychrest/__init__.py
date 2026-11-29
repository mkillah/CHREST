"""CHREST (Chunk Hierarchy and REtrieval STructures) in pure Python.

A port of the core of jchrest, divided up so that each part can be replaced.
Modules, from the bottom up:

    patterns     Pattern, ItemSquare, Modality: the data the model works with
    config       ChrestConfig: all of the numeric parameters
    scene        Scene, Square, read_scenes: 2-D input and recall scoring
    memory       Node, LongTermMemory, ShortTermMemory: storage and retrieval
    domains      Domain, ChessDomain: knowledge about the task
    learning     Learner: discrimination and familiarisation
    templates    forming templates, filling slots, rebuilding scenes
    perception   Perceiver and the eye-movement heuristics
    model        Chrest: connects everything, and is the main interface
    persistence  save_model, load_model
    export       write_dot: draw the network with Graphviz

How a scene is processed:

    Scene -> Perceiver (fixations) -> Domain.normalise -> Pattern
          -> LongTermMemory.sort -> Node -> ShortTermMemory
          -> Learner (when training) or reconstruct_scene (when recalling)

Differences from jchrest, apart from missing features (emotions, the GUI and
VNA export):

  * Perceiver.java mixes up rows and columns, so it can look at the wrong
    square. Here, a Square is always (row, column).
  * Salient-square fixations move the eye. In jchrest they are only recorded.
  * The field_of_view setting applies everywhere. jchrest mostly uses 2.
  * The create_semantic_links setting is respected. jchrest ignores it.
  * White pawns can move two squares from their starting row. jchrest checks
    for the wrong row.
  * write_dot draws action links to the right node. jchrest uses the
    associated node instead, and crashes if there is none.
  * predict_moves has no colour filter, and skips moves not yet fully learnt.
  * Numbers are ordinary Python numbers. In jchrest, the clock wraps round to
    negative values after about 2.1 billion ms (which can affect learning when
    presentation times are given, or when learning associations and names),
    and rho and the recall scores are less precise.
  * is_experienced counts only learnt nodes. jchrest also counts the 3 roots.
  * ChessDomain.normalise only accepts pieces on squares. jchrest also lets
    through a pattern with a single item of any kind.
  * Recalled items that do not fit in the scene are skipped. They are an error
    in jchrest.

This list covers the known differences, and may not be complete. The aim is
the same model with a clear Python design, not a copy of every detail of the
Java code. Because of the changes to perception, learn_scene and scan_scene
results are not directly comparable with those of jchrest.
"""

from .config import ChrestConfig
from .domains import ChessDomain, Domain
from .export import write_dot
from .learning import Learner
from .memory import Link, LongTermMemory, Node, ShortTermMemory
from .model import Chrest
from .patterns import ItemSquare, Modality, Pattern
from .perception import Fixation, FixationType, Perceiver
from .persistence import load_model, save_model
from .scene import Scene, Square, read_scenes

__all__ = [
    "ChessDomain", "Chrest", "ChrestConfig", "Domain", "Fixation",
    "FixationType", "ItemSquare", "Learner", "Link", "LongTermMemory",
    "Modality", "Node", "Pattern", "Perceiver", "Scene", "ShortTermMemory",
    "Square", "load_model", "read_scenes", "save_model",
    "write_dot",
]
