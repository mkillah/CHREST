import sys

sys.path.append("chrest.jar")  # Ensure chrest.jar is in the same folder

from jchrest.architecture import Chrest
from jchrest.lib import Pattern
from jchrest.gui import ChrestView

# 4.5 Classification / Categorisation Example


# 1. Initialize the model
model = Chrest()

# 2. Dataset: Features (Visual) and Labels (Verbal)
weather_data = [
    ["sunny", "hot", "high", "false", "no"],
    ["sunny", "hot", "high", "true", "no"],
    ["overcast", "hot", "high", "false", "yes"],
    ["rainy", "mild", "high", "false", "yes"],
    ["rainy", "cool", "normal", "false", "yes"],
    ["rainy", "cool", "normal", "true", "no"],
    ["overcast", "cool", "normal", "true", "yes"],
    ["sunny", "mild", "high", "false", "no"],
    ["sunny", "cool", "normal", "false", "yes"],
    ["rainy", "mild", "normal", "false", "yes"],
    ["sunny", "mild", "normal", "true", "yes"],
    ["overcast", "mild", "high", "true", "yes"],
    ["overcast", "hot", "normal", "false", "yes"],
    ["rainy", "mild", "high", "true", "no"]
]


# 3. Helper to build CHREST Patterns
def construct_patterns(data):
    formatted = []
    for item in data:
        # Features are learned as a "Visual" list
        features = ["outlook-%s" % item[0], "temp-%s" % item[1],
                    "hum-%s" % item[2], "wind-%s" % item[3]]
        visual_pat = Pattern.makeVisualList(features)

        # Labels are learned as a "Verbal" name
        label_pat = Pattern.makeVerbalList([item[4]])

        formatted.append([visual_pat, label_pat])
    return formatted


patterns = construct_patterns(weather_data)

# 4. Training and Performance Evaluation
for cycle in range(12):
    # Training: Build naming links
    for visual, label in patterns:
        model.learnAndNamePatterns(visual, label)

    # Testing: Check how many the model identifies correctly
    correct = 0
    for visual, label in patterns:
        # namePattern looks up the verbal label linked to the visual node
        assigned_name = model.namePattern(visual)
        if assigned_name and assigned_name.equals(label):
            correct += 1

    print("Performance on cycle %d: %d / %d" % (cycle, correct, len(patterns)))

# 5. Visualise the resulting discrimination net with naming links
ChrestView(model)