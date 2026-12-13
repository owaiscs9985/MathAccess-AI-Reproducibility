"""
MathAccess-AI: Shared utility functions.
"""

import json
import os
import logging
from datetime import datetime


def setup_logger(name: str, log_dir: str = "output") -> logging.Logger:
    """Create a logger that writes to both console and file."""
    os.makedirs(log_dir, exist_ok=True)
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)

    fh = logging.FileHandler(
        os.path.join(log_dir, f"{name}_{datetime.now():%Y%m%d_%H%M%S}.log")
    )
    fh.setLevel(logging.DEBUG)

    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)

    formatter = logging.Formatter(
        '[%(asctime)s] [%(levelname)s] %(message)s'
    )
    fh.setFormatter(formatter)
    ch.setFormatter(formatter)

    logger.addHandler(fh)
    logger.addHandler(ch)
    return logger


def load_json(path: str) -> dict:
    """Load a JSON file safely."""
    with open(path, 'r') as f:
        return json.load(f)


def save_json(data: dict, path: str) -> None:
    """Save data as JSON with pretty formatting."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        json.dump(data, f, indent=2)


def find_node_by_id(ast: dict, node_id: str) -> dict | None:
    """Recursively search the AST for a node with the given ID."""
    if ast.get("id") == node_id:
        return ast
    for child in ast.get("children", []):
        result = find_node_by_id(child, node_id)
        if result is not None:
            return result
    return None


def get_node_path(ast: dict, node_id: str) -> list[str]:
    """Return the path of node types from root to the target node."""
    if ast.get("id") == node_id:
        return [ast.get("type", "Unknown")]
    for child in ast.get("children", []):
        path = get_node_path(child, node_id)
        if path:
            return [ast.get("type", "Unknown")] + path
    return []


def count_nodes(ast: dict) -> int:
    """Count total nodes in the AST."""
    count = 1
    for child in ast.get("children", []):
        count += count_nodes(child)
    return count


def ast_depth(ast: dict) -> int:
    """Get maximum depth of the AST."""
    if not ast.get("children"):
        return 1
    return 1 + max(ast_depth(child) for child in ast["children"])


class Timer:
    """Simple context manager for timing code blocks."""
    def __init__(self, name: str = ""):
        self.name = name
        self.start = None
        self.end = None

    def __enter__(self):
        self.start = datetime.now()
        return self

    def __exit__(self, *args):
        self.end = datetime.now()

    @property
    def elapsed_ms(self) -> float:
        return (self.end - self.start).total_seconds() * 1000


LLM_CACHE = {}

def get_llm(model_name: str):
    """Lazy-load and cache LLM instances."""
    if model_name not in LLM_CACHE:
        LLM_CACHE[model_name] = None
    return LLM_CACHE[model_name]
