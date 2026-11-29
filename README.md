# CHREST

`pychrest` is a pure-Python version of the core of CHREST (Chunk Hierarchy and
REtrieval STructures), made to be built on. It is based on the Java program
`jchrest`, but is not an exact copy: the known differences are listed at the top of
[pychrest/\_\_init\_\_.py](pychrest/__init__.py).

For a full explanation with examples, see the
[guide](notebooks/pychrest_guide.ipynb).

## Folders

| Folder | Contents |
|---|---|
| `pychrest/` | The model |
| `scripts/` | Programs to run |
| `tests/` | Tests |
| `notebooks/` | The guide |
| `data/raw/` | Original data: do not edit |
| `data/positions/` | Board positions to train on |
| `models/` | Saved models and graphs (not in Git) |
| `original/` | The Java version: source, desktop app and Jython demos |

## Setup

You need Python 3.10 or later. From this folder, with a virtual environment in `venv`:

```powershell
venv\Scripts\python.exe -m pip install -e .
```

This lets the scripts import `pychrest`. Changes to the code take effect without
installing it again. To include the package needed to prepare chess data, use
`-e ".[data]"` instead of `-e .`.

## Use

Run the tests:

```powershell
venv\Scripts\python.exe -m unittest
```

Train on the example data, then test recall:

```powershell
venv\Scripts\python.exe scripts\chess_recall.py
```

Train on `persona_1000elo.txt` (this takes several minutes the first time), then test
recall. Later runs continue from the saved model:

```powershell
venv\Scripts\python.exe scripts\chess_agent.py
```

Turn games into positions. This never replaces an existing file. With all the games,
it makes a file of about 84 MB, so use `--limit` or `--every` for a smaller one:

```powershell
venv\Scripts\python.exe scripts\preparing_chess_data.py data\raw\lichess_games.csv data\positions\lichess_every10.txt --every 10
```

Don't name a script `chess.py`: it would be imported instead of the `chess` package.

## Data

| File | Contents |
|---|---|
| `raw/lichess_games.csv` | 20,058 rows, 945 of which repeat an earlier game |
| `positions/lichess_games_chrest.txt` | The final position from each row, **including the repeats** |
| `positions/lichess_games_chrest10k.txt` | 10,000 positions, not checked for repeated games |
| `positions/lichess_games_chrest100.txt` | 100 positions, not checked for repeated games |
| `positions/persona_1000elo.txt` | 359,339 complete positions. The file stops partway through the next one, which is skipped with a warning. How it was made is not recorded |
| `positions/chess_data.txt` | 77 positions |

## The original Java version

Run the Jython demos from their own folder, as they look for `chrest.jar` there:

```powershell
cd original\jython
jython demo-1.py
```

The desktop app is in `original/chrest_desktop_app/`, with its user guide in
`documentation/`.
