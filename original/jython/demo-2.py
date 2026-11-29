import sys
import random

# Ensure chrest.jar is in the classpath
sys.path.append("chrest.jar")

from jchrest.architecture import Chrest
from jchrest.lib import Pattern


# 4.3 Example Model: Implicit Learning

# --- Data Definition ---
VALID_STRINGS = [
    "TTS", "VXS", "TPTS", "VXXS", "VXPS", "TPPTS", "TTVXS", "VXXXS", "VXXPS",
    "TPPPTS", "TPTVXS", "TTVXXS", "TTVXPS", "VXXXXS", "VXXXPS", "VXPVXS",
    "TPPPPTS", "TPPTVXS", "TPTVXXS", "TPTVXPS", "TTVXXXS", "TTVXXPS", "VXXXXXS",
    "VXXXXPS", "VXXPVXS", "VXPVXXS", "VXPVXPS", "TPPPPPTS", "TPPPTVXS", "TPPTVXXS",
    "TPPTVXPS", "TPTVXXXS", "TPTVXXPS", "TTVXXXXS", "TTVXXXPS", "TTVXPVXS",
    "VXXXXXXS", "VXXXXXPS", "VXXXPVXS", "VXXPVXXS", "VXXPVXPS", "VXPVXXXS", "VXPVXXPS"
]


def create_data():
    """Converts strings to ListPatterns and returns a train/test split."""
    patterns = [Pattern.makeVerbalList(list(s)) for s in VALID_STRINGS]
    random.shuffle(patterns)
    # 18 for training, remainder for testing valid strings
    return patterns[:18], patterns[21:]


def random_string(n):
    """Generates a random string of length n that is NOT in the valid set."""
    letters = ["T", "X", "P", "V"]
    while True:
        word = "".join(random.choice(letters) for _ in range(n - 1))
        result = word + "S"
        if result not in VALID_STRINGS:
            return result


def get_rnd_tests():
    """Creates a set of 22 invalid (random) strings."""
    result = []
    for _ in range(7):
        for size in [6, 7, 8]:
            result.append(Pattern.makeVerbalList(list(random_string(size))))
    result.append(Pattern.makeVerbalList(list(random_string(7))))
    return result


# --- Model Logic ---

def retrieve_chunks(model, pattern):
    """Simulates scanning a string and retrieving familiar chunks."""
    chunks = []
    current_pat = pattern
    while True:
        node = model.recognise(current_pat)
        chunks.append(node.getContents())
        new_pat = current_pat.remove(node.getContents())

        if new_pat.equals(current_pat) or new_pat.size() == 0:
            break
        current_pat = new_pat
    return chunks


def train_implicit_model(patterns):
    """Trains the CHREST model using the sequential scanning method."""
    model = Chrest()
    for pattern in patterns:
        current_pat = pattern
        while True:
            model.recogniseAndLearn(current_pat)
            node = model.recognise(current_pat)
            new_pat = current_pat.remove(node.getContents())

            if new_pat.equals(current_pat) or new_pat.size() == 0:
                break
            current_pat = new_pat
    return model


def test_implicit_model(model, patterns, is_valid_set):
    """Classifies patterns based on chunk count and size."""
    hits, misses = 0, 0
    # Run tests twice per pattern to simulate recall stability
    for _ in range(2):
        for pat in patterns:
            chunks = retrieve_chunks(model, pat)

            # Heuristic conditions to REJECT string:
            # 1. Too many small chunks (under-learned)
            # 2. Total chunks exceed articulatory loop (capacity limit)
            small_chunks = sum(1 for c in chunks if c.size() <= 1)

            if small_chunks > 2 or len(chunks) > 5:
                # Rejected as "Invalid"
                if is_valid_set:
                    misses += 1
                else:
                    hits += 1
            else:
                # Accepted as "Valid"
                if is_valid_set:
                    hits += 1
                else:
                    misses += 1
    return hits, misses


# --- Execution ---

num_runs = 100
results = {"tp": 0, "fn": 0, "tn": 0, "fp": 0}

for _ in range(num_runs):
    train_set, test_valid = create_data()
    test_invalid = get_rnd_tests()

    model = train_implicit_model(train_set)

    tp, fn = test_implicit_model(model, test_valid, True)
    tn, fp = test_implicit_model(model, test_invalid, False)

    results["tp"] += tp
    results["fn"] += fn
    results["tn"] += tn
    results["fp"] += fp


# --- Results Output ---

def fmt(val, total_of_pair):
    avg_score = float(val) / num_runs
    avg_total = float(val + total_of_pair) / num_runs
    return "{0:5.2f} / {1:5.2f}".format(avg_score, avg_total)


print("\n*** Results (Averaged over {} runs) ***".format(num_runs))
print("\nCondition          | Human | ACT-R | CHREST")
print("-------------------|-------|-------|----------")
print("Hits               | 33/44 | 34/44 | {}".format(fmt(results["tp"], results["fn"])))
print("Correct Rejections | 36/44 | 39/44 | {}".format(fmt(results["tn"], results["fp"])))
print("Misses             | 11/44 | 10/44 | {}".format(fmt(results["fn"], results["tp"])))
print("False Alarms       |  8/44 |  5/44 | {}".format(fmt(results["fp"], results["tn"])))