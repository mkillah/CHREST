import sys
sys.path.append("chrest.jar")
from jchrest.architecture import Chrest
from jchrest.lib import Pattern
import java.util.ArrayList as ArrayList
from jchrest.gui import ChrestView



# 4.4 Example Model : Paired-Associate Learning

# Assuming Chrest and Pattern are already imported
model = Chrest()

# --- Setup Data ---

def make_sr_pairs(pairs_list):
    """Helper to convert raw strings into ListPattern pairs."""
    sr_pairs = []
    for s, r in pairs_list:
        stim = Pattern.makeVerbalList(list(s))
        resp = Pattern.makeVerbalList(list(r))
        sr_pairs.append((stim, resp))
    return sr_pairs


# Stimulus-Response pairs (Underwood's low-low condition)
raw_data = [
    ["xin", "vod"], ["toq", "hax"], ["wep", "cem"], ["duf", "jyl"],
    ["myd", "siq"], ["ruk", "fec"], ["nas", "baj"], ["pov", "loz"],
    ["kir", "zub"], ["gac", "yug"]
]

Pairs = make_sr_pairs(raw_data)


# --- Training Logic ---

def train_model(model, patterns, timeout=100):
    """Train model on individual patterns until it can recall them."""
    cycle = 0
    while True:
        some_unknown = False
        cycle += 1
        for pattern in patterns:
            recalled = model.recallPattern(pattern)
            if recalled is None or not recalled.equals(pattern):
                some_unknown = True
                model.recogniseAndLearn(pattern)

        if not some_unknown or cycle >= timeout:
            break
    return cycle


def train_model_pairs(model, pairs, timeout=100):
    """Train model on SR pairs until it can associate stimuli with responses."""
    cycle = 0
    while True:
        some_unknown = False
        cycle += 1
        for stimulus, response in pairs:
            associated = model.associatePattern(stimulus)
            if associated is None or not associated.equals(response):
                some_unknown = True
                model.associateAndLearn(stimulus, response)

        if not some_unknown or cycle >= timeout:
            break
    return cycle


# --- Experimental Conditions ---

def train_u_u():  # Unknown Stimulus - Unknown Response
    model = Chrest()
    return train_model_pairs(model, Pairs)


def train_f_u():  # Familiar Stimulus - Unknown Response
    model = Chrest()
    train_model(model, [p[0] for p in Pairs])
    return train_model_pairs(model, Pairs)


def train_u_f():  # Unknown Stimulus - Familiar Response
    model = Chrest()
    train_model(model, [p[1] for p in Pairs])
    return train_model_pairs(model, Pairs)


def train_f_f():  # Familiar Stimulus - Familiar Response
    model = Chrest()
    all_patterns = [p[0] for p in Pairs] + [p[1] for p in Pairs]
    train_model(model, all_patterns)
    return train_model_pairs(model, Pairs)


# --- Execution and Results ---

uu = float(train_u_u())
fu = float(train_f_u())
uf = float(train_u_f())
ff = float(train_f_f())

print("Effects of Stimulus and Response Familiarisation")
print("\nTable of Trials to learn list (Ratio to F-F)")
print("\nCondition | People | EPAM III | EPAM VI | CHREST")
print("---------|--------|----------|---------|-------")
print(" F-F     | 1.0    | 1.0      | 1.0     | {0:.1f}".format(ff / ff))
print(" U-F     | 1.2    | 1.3      | 1.9     | {0:.1f}".format(uf / ff))
print(" F-U     | 1.6    | 1.8      | 2.8     | {0:.1f}".format(fu / ff))
print(" U-U     | 1.8    | 2.5      | 3.7     | {0:.1f}".format(uu / ff))

ChrestView(model) # This opens the window showing the LTM and STM
