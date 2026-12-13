"""
MathAccess-AI: Tactile Simulator
Generates visual proxies showing what a refreshable tactile display would render.
"""

import os
import matplotlib
matplotlib.use('Agg')  # No GUI needed — save to file
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from PIL import Image, ImageDraw, ImageFont
import numpy as np
from utils import setup_logger, find_node_by_id, Timer

logger = setup_logger("tactile_simulator")


class TactileSimulator:
    """
    Simulates a refreshable tactile display by generating annotated images.

    Each image shows:
    - The full equation rendered as text
    - A highlighted region (simulating raised pins) around the focused node
    - The rest dimmed (simulating flat pins)
    - A label showing the node type
    """

    def __init__(self, output_dir: str = "output"):
        """
        Initialize the tactile simulator.

        Args:
            output_dir: Directory where tactile images will be saved
        """
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
        logger.info("Tactile Simulator initialized")

    # -----------------------------------------------------------------
    # PUBLIC API
    # -----------------------------------------------------------------

    def render_equation_overview(self, ast: dict, latex: str) -> str:
        """
        Render the full equation with all nodes visible.
        No highlighting — just the complete structure.

        Args:
            ast: The AST
            latex: The original LaTeX string

        Returns:
            Path to saved PNG file
        """
        logger.info("Rendering equation overview...")

        with Timer("Tactile overview"):
            fig, ax = self._create_figure()
            self._render_ast_nodes(ast, ax, highlight_node_id=None)
            filepath = os.path.join(self.output_dir, "tactile_overview.png")
            self._save_figure(fig, filepath)

        return filepath

    def render_focused_node(self, ast: dict, latex: str,
                            focus_node_id: str) -> str:
        """
        Render the equation with ONE node highlighted (simulating raised pins).

        Args:
            ast: The AST
            latex: The original LaTeX string
            focus_node_id: Which node to highlight

        Returns:
            Path to saved PNG file
        """
        logger.info(f"Rendering focus on node: {focus_node_id}")

        with Timer("Tactile focus render"):
            fig, ax = self._create_figure()

            # Find the focused node to get its type for the title
            focus_node = find_node_by_id(ast, focus_node_id)
            node_type = focus_node["type"] if focus_node else "Unknown"
            ax.set_title(f"Focus: {node_type} ({focus_node_id})", fontsize=14)

            self._render_ast_nodes(ast, ax, highlight_node_id=focus_node_id)

            filepath = os.path.join(self.output_dir,
                                    f"tactile_focus_{focus_node_id}.png")
            self._save_figure(fig, filepath)

        return filepath

    def render_navigation_path(self, ast: dict, latex: str,
                                from_node_id: str, to_node_id: str) -> str:
        """
        Show a navigation path from one node to another.
        Both nodes are highlighted with an arrow between them.

        Args:
            ast: The AST
            latex: The original LaTeX string
            from_node_id: Starting node
            to_node_id: Destination node

        Returns:
            Path to saved PNG file
        """
        logger.info(f"Rendering path: {from_node_id} → {to_node_id}")

        with Timer("Tactile path render"):
            fig, ax = self._create_figure()

            from_node = find_node_by_id(ast, from_node_id)
            to_node = find_node_by_id(ast, to_node_id)

            from_type = from_node["type"] if from_node else "?"
            to_type = to_node["type"] if to_node else "?"
            ax.set_title(f"Navigate: {from_type} → {to_type}", fontsize=14)

            self._render_ast_nodes(ast, ax, highlight_node_id=from_node_id,
                                   secondary_node_id=to_node_id)

            filepath = os.path.join(self.output_dir,
                                    f"tactile_path_{from_node_id}_to_{to_node_id}.png")
            self._save_figure(fig, filepath)

        return filepath

    def render_all_nodes(self, ast: dict, latex: str) -> list[str]:
        """
        Generate a focused image for EVERY node in the AST.
        Useful for creating a complete set of tactile reference cards.

        Args:
            ast: The AST
            latex: The original LaTeX string

        Returns:
            List of file paths
        """
        from utils import find_node_by_id
        all_nodes = self._flatten_ast(ast)
        filepaths = []

        for node in all_nodes:
            filepath = self.render_focused_node(ast, latex, node["id"])
            filepaths.append(filepath)

        logger.info(f"Generated {len(filepaths)} node images")
        return filepaths

    # -----------------------------------------------------------------
    # RENDERING LOGIC
    # -----------------------------------------------------------------

    def _create_figure(self):
        """Create a matplotlib figure with consistent styling."""
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.set_xlim(0, 10)
        ax.set_ylim(0, 6)
        ax.axis('off')
        ax.set_facecolor('white')
        fig.patch.set_facecolor('white')
        return fig, ax

    def _render_ast_nodes(self, ast: dict, ax,
                           highlight_node_id: str = None,
                           secondary_node_id: str = None):
        """
        Recursively render all nodes in the AST as text boxes.

        Args:
            ast: The AST to render
            ax: Matplotlib axes
            highlight_node_id: Node to highlight (bright)
            secondary_node_id: Secondary node (medium highlight, for navigation)
        """
        # Calculate layout positions
        positions = self._compute_positions(ast)

        for node_id, (x, y, width, height) in positions.items():
            node = find_node_by_id(ast, node_id)
            if node is None:
                continue

            # Determine appearance based on highlight status
            if node_id == highlight_node_id:
                facecolor = '#FFFDE7'  # Bright yellow — raised pins
                edgecolor = '#F57F17'  # Dark orange border
                alpha = 1.0
                font_weight = 'bold'
            elif node_id == secondary_node_id:
                facecolor = '#E8F5E9'  # Light green — secondary focus
                edgecolor = '#388E3C'
                alpha = 0.9
                font_weight = 'bold'
            else:
                facecolor = '#F5F5F5'  # Light gray — flat pins
                edgecolor = '#BDBDBD'
                alpha = 0.5
                font_weight = 'normal'

            # Draw the node as a box
            rect = patches.FancyBboxPatch(
                (x, y), width, height,
                boxstyle="round,pad=0.1",
                facecolor=facecolor,
                edgecolor=edgecolor,
                linewidth=2 if node_id == highlight_node_id else 1,
                alpha=alpha
            )
            ax.add_patch(rect)

            # Add text label
            label = self._node_label(node)
            fontsize = 10 if node_id == highlight_node_id else 8
            ax.text(x + width / 2, y + height / 2, label,
                    ha='center', va='center',
                    fontsize=fontsize,
                    fontweight=font_weight,
                    color='black' if node_id == highlight_node_id else '#757575')

        # Draw connector arrows from parent to children
        self._draw_connections(ast, positions, ax, highlight_node_id)

    def _compute_positions(self, ast: dict) -> dict:
        """
        Compute (x, y, width, height) for each node.
        Uses a simple tree layout algorithm.
        """
        positions = {}
        depth_map = {}  # node_id → depth
        width_map = {}  # node_id → subtree width

        # First pass: compute depths and widths
        self._compute_sizes(ast, 0, depth_map, width_map)

        # Second pass: assign positions
        self._assign_positions(ast, 0, 0, 10, depth_map, width_map, positions)

        return positions

    def _compute_sizes(self, node: dict, depth: int,
                        depth_map: dict, width_map: dict) -> int:
        """Compute depth and subtree width for each node."""
        node_id = node["id"]
        depth_map[node_id] = depth

        children = node.get("children", [])
        if not children:
            width_map[node_id] = 1
            return 1

        total_width = 0
        for child in children:
            total_width += self._compute_sizes(child, depth + 1,
                                                depth_map, width_map)
        width_map[node_id] = max(total_width, 1)
        return width_map[node_id]

    def _assign_positions(self, node: dict, x_start: float, depth: int,
                           total_width: float, depth_map: dict,
                           width_map: dict, positions: dict) -> float:
        """Assign (x, y) positions to each node."""
        node_id = node["id"]
        node_width = width_map[node_id]

        # x: proportional to subtree position
        x_span = (node_width / width_map.get("n1", node_width)) * total_width
        x = x_start + (x_span - 1.5) / 2

        # y: based on depth (root at top)
        y = 5.5 - depth * 1.2

        positions[node_id] = (x, y, 1.5, 0.7)

        # Recursively position children
        children = node.get("children", [])
        if children:
            child_x = x_start
            child_total_width = sum(width_map.get(c["id"], 1) for c in children)
            for child in children:
                child_width = width_map.get(child["id"], 1)
                child_span = (child_width / child_total_width) * x_span
                self._assign_positions(child, child_x, depth + 1,
                                        total_width, depth_map,
                                        width_map, positions)
                child_x += child_span

        return x_span

    def _draw_connections(self, node: dict, positions: dict, ax,
                           highlight_node_id: str = None):
        """Draw arrows connecting parents to children."""
        children = node.get("children", [])
        if not children:
            return

        parent_id = node["id"]
        if parent_id not in positions:
            return

        px, py, pw, ph = positions[parent_id]
        parent_bottom = (px + pw / 2, py)

        for child in children:
            child_id = child["id"]
            if child_id not in positions:
                continue

            cx, cy, cw, ch = positions[child_id]
            child_top = (cx + cw / 2, cy + ch)

            # Dim connections unless they involve the highlighted node
            if highlight_node_id in (parent_id, child_id):
                color = '#F57F17'
                alpha = 0.8
                linewidth = 1.5
            else:
                color = '#E0E0E0'
                alpha = 0.4
                linewidth = 0.8

            ax.annotate('', xy=child_top, xytext=parent_bottom,
                        arrowprops=dict(arrowstyle='->',
                                        color=color,
                                        alpha=alpha,
                                        lw=linewidth))

            # Recurse
            self._draw_connections(child, positions, ax, highlight_node_id)

    def _node_label(self, node: dict) -> str:
        """
        Create a short readable label for a node.

        Examples:
            Fraction → "Fraction"
            Superscript(x²) → "x²"
            Variable(x) → "x"
        """
        node_type = node.get("type", "?")
        value = node.get("value", "")

        # For simple types, show the value
        if node_type in ("Variable", "Number"):
            return str(value)

        # For structural types, show type: value
        short_value = str(value)[:15] if value else ""
        return f"{node_type}\n{short_value}"

    def _flatten_ast(self, ast: dict) -> list[dict]:
        """Get all nodes as a flat list."""
        nodes = [ast]
        for child in ast.get("children", []):
            nodes.extend(self._flatten_ast(child))
        return nodes

    def _save_figure(self, fig, filepath: str):
        """Save figure as PNG and close."""
        fig.savefig(filepath, dpi=150, bbox_inches='tight',
                    facecolor='white', edgecolor='none')
        plt.close(fig)
        logger.info(f"Saved: {filepath}")


# =====================================================================
# TEST
# =====================================================================
if __name__ == "__main__":
    from decomposer import SemanticDecomposer

    print("\n" + "=" * 60)
    print("  MathAccess-AI: Tactile Simulator Test")
    print("=" * 60 + "\n")

    simulator = TactileSimulator()
    decomposer = SemanticDecomposer(use_llm=False)

    # Load an equation
    latex = "\\frac{x^2 + 1}{x - 3}"
    ast = decomposer.decompose(latex)

    # --- Test 1: Full overview ---
    print("Generating full equation overview...")
    overview_path = simulator.render_equation_overview(ast, latex)
    print(f"  Overview: {overview_path}")

    # --- Test 2: Focus on specific nodes ---
    focus_nodes = [
        ("n3", "Numerator"),
        ("n7", "Exponent"),
        ("n9", "Denominator"),
        ("n2", "Fraction"),
    ]

    print("\nGenerating focused views...")
    for node_id, node_type in focus_nodes:
        filepath = simulator.render_focused_node(ast, latex, node_id)
        print(f"  Focus on {node_type} ({node_id}): {filepath}")

    # --- Test 3: Navigation path ---
    print("\nGenerating navigation path...")
    path_file = simulator.render_navigation_path(ast, latex, "n3", "n7")
    print(f"  Path numerator→exponent: {path_file}")

    # --- Open one image to verify ---
    print("\n" + "─" * 50)
    print("Opening overview image...")
    os.system(f"open {overview_path}")

    print("\n" + "=" * 60)
    print(f"  All tactile images saved to: {simulator.output_dir}/")
    print("  Test complete!")
    print("=" * 60 + "\n")
