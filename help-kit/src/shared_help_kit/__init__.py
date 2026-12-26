"""The help kit: the page format, the templates and the page checks every product's help uses."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("shared-help-kit")
except PackageNotFoundError:  # run from a source tree that was never installed
    __version__ = "0.0.0"
