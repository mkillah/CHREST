import sys
import os

sys.path.append("chrest.jar")
from jchrest.architecture import Chrest
from jchrest.lib import Scene

# Initialize model
model = Chrest()
chess_file_path = "../../data/positions/chess_data.txt"

if not os.path.exists(chess_file_path):
    print("Error: Could not find " + chess_file_path)
    sys.exit()

# --- MULTI-BOARD PARSER ---
all_scenes = []

with open(chess_file_path, "r") as f:
    lines = [line.strip() for line in f.readlines() if line.strip()]

    if len(lines) > 0 and lines[0] == "visual-search":
        dimensions = lines[1].split()
        h, w = int(dimensions[0]), int(dimensions[1])

        current_line = 2
        board_count = 1
        while current_line < len(lines):
            board_data = lines[current_line: current_line + h]

            scene_name = "Position_" + str(board_count)
            scene = Scene(scene_name, h, w)

            for r, row_str in enumerate(board_data):
                for c, piece in enumerate(row_str):
                    scene.setItem(r, c, piece)

            all_scenes.append(scene)
            current_line += h
            board_count += 1

# --- TRAINING ---
print("Training on " + str(len(all_scenes)) + " positions...")
for scene in all_scenes:
    # Grab the whole board pattern
    board_pattern = scene.getItems(4, 4, 8)
    # Standard learning iterations
    for i in range(10):
        model.recogniseAndLearn(board_pattern)

# --- RECALL AND COMPARISON ---
print("\n" + "=" * 55)
print("FINAL RECALL REPORT (Total LTM Nodes: " + str(model.getTotalLtmNodes()) + ")")
print("=" * 55)

for original_scene in all_scenes[:10]:
    # scanScene (line 815 of Chrest.java) simulates eye fixations
    # Increasing fixations (e.g., 40) improves the chance of recall
    recalled_scene = model.scanScene(original_scene, 20)

    precision = round(scene.computePrecision(recalled_scene) * 100, 1)
    recall = round(scene.computeRecall(recalled_scene) * 100, 1)
    omissions = original_scene.computeErrorsOfOmission(recalled_scene)
    commissions = original_scene.computeErrorsOfCommission(recalled_scene)

    print("\nRECALLING: " + original_scene.getName())
    print("Precision: " + str(precision) + "%")
    print("Recall Accuracy: " + str(recall) + "%")
    print("Errors of Omission:    " + str(omissions) + " (Pieces forgotten)")
    print("Errors of Commission:  " + str(commissions) + " (Incorrect pieces placed)")
    print("ORIGINAL" + " " * 12 + "RECALLED")
    print("-" * 8 + " " * 12 + "-" * 8)

    # Print the boards side-by-side
    for r in range(original_scene.getHeight()):
        orig_row = ""
        recalled_row = ""
        for c in range(original_scene.getWidth()):
            orig_row += original_scene.getItem(r, c)
            recalled_row += recalled_scene.getItem(r, c)

        print(orig_row + " " * 10 + recalled_row)
    print("-" * 30)