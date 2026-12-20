"""Graph the dependsOn links of DSC configuration documents."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("dsc-depgraph")
except PackageNotFoundError:  # running from a source tree that isn't installed
    __version__ = "unknown"
