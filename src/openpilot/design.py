import json
from importlib.resources import files

TOKENS = json.loads(files("openpilot").joinpath("design.tokens.json").read_text())
