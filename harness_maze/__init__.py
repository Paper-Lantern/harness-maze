"""harness-maze: read your agent's instruction files as an algorithm and as data."""
import os, sys

try:
    from ._scripts.scan import VERSION as __version__
except ModuleNotFoundError:
    _scripts = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            'skills', 'harness-maze', 'scripts')
    if _scripts not in sys.path:
        sys.path.insert(0, _scripts)
    from scan import VERSION as __version__

__all__ = ['__version__']
