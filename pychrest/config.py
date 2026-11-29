"""All of the model's numeric parameters. Defaults are those of jchrest."""

from dataclasses import dataclass


@dataclass
class ChrestConfig:
    # Learning times, in milliseconds of simulated time
    add_link_time: int = 10_000
    discrimination_time: int = 10_000
    familiarisation_time: int = 2_000

    # Probability that a learning opportunity is taken
    rho: float = 1.0

    # Short-term memory capacities, in chunks
    visual_stm_size: int = 4
    verbal_stm_size: int = 2
    action_stm_size: int = 4

    # Semantic links join nodes whose images share this many items
    create_semantic_links: bool = True
    similarity_threshold: int = 4

    # A template needs contents *larger* than min_template_level, and an item
    # or square that occurs at least min_template_occurrences times
    create_templates: bool = True
    min_template_level: int = 3
    min_template_occurrences: int = 2

    # Perception: squares seen on each side of the fixation (2 -> 5x5 window)
    field_of_view: int = 2
    initial_fixations: int = 4

    # LTM size above which the model uses expert eye-movement heuristics
    experienced_nodes: int = 2_000
