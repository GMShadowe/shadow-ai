import os

BRAIN = os.path.dirname(os.path.abspath(__file__))
# The app sets SHADOW_DATA: its own folder is replaced by every update and can't be written to.
DATA = os.path.abspath(os.environ.get("SHADOW_DATA") or os.path.join(BRAIN, "data"))
