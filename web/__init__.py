# Web layer (FastAPI) on top of the Music Search Mate search engine.
# It only imports the engine and never modifies it.

# Site version. Single source for the label in the bottom-right corner of every
# page (tests/web/test_version_label.py compares it with this constant) and for
# /api/health.
__version__ = "1.0.0"
