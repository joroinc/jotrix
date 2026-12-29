"""Clean isolated package loader so multiple standalone Apify Actor `src/` folders coexist in one FastAPI gateway."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[1]


def load_product_package(alias: str, product_dir_name: str) -> ModuleType:
    """Load `products/<product_dir_name>/src` under a unique top-level package name (`alias`)."""
    if alias in sys.modules:
        return sys.modules[alias]

    src_dir = REPO_ROOT / "products" / product_dir_name / "src"
    init_file = src_dir / "__init__.py"
    spec = importlib.util.spec_from_file_location(
        alias,
        init_file,
        submodule_search_locations=[str(src_dir)],
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load product package from {src_dir}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[alias] = module
    spec.loader.exec_module(module)
    return module
