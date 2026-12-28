"""Sphinx configuration for yoker documentation."""

project = "yoker"
copyright = "2026, Christophe VG"
author = "Christophe VG"

extensions = [
  "myst_parser",
  "sphinx.ext.autodoc",
  "sphinx.ext.napoleon",
  "sphinx.ext.viewcode",
]

templates_path = ["_templates"]
exclude_patterns = [
  "_build",
  "Thumbs.db",
  ".DS_Store",
  # Internal working notes, not site content:
  "bug-analysis/*",
]

html_theme = "sphinx_rtd_theme"
html_static_path = ["_static"]

# MyST configuration
myst_enable_extensions = ["colon_fence", "deflist"]

# Render class-docstring `Attributes:` sections as :ivar: fields instead of
# separate .. attribute:: directives — autodoc already documents dataclass
# fields from the class annotations, so separate objects duplicate them
# ("duplicate object description" warnings on api/index).
napoleon_use_ivar = True
