import math
import os
import sys
import unicodedata
from datetime import date
from typing import Any, Dict, List, Tuple

from jinja2 import Template

from graph_explorer.api.model import Edge, Graph, Node
from graph_explorer.api.services import NodeLabeller, VisualizerPlugin

# `[tool.setuptools.data-files]` installs the template under the environment, and it is read
# back from there, as in the exercises (`11-app/core/.../shop_tree_view.py`). That folder is
# flat and shared by every installed component, so the file name carries the plugin name.
TEMPLATE_PATH = os.path.join(sys.prefix, "templates", "block-visualizer.html")

# How the platform's CSS sets the text of a block (`.node-title`, `.node-attribute` in
# `style.css`). Only a browser can measure a text, but in a fixed-width font every character
# is this share of the size wide. So from these the plugin knows how large the block is.
TITLE_SIZE = 10
ATTRIBUTE_SIZE = 9
CHARACTER_WIDTH = 0.602
# The space left and right of the text, and the one above and under the attributes together.
PADDING = 6
TITLE_HEIGHT = 20
LINE_HEIGHT = 12

# A longer attribute is shortened, and all of it is in the details.
MAX_LINE_LENGTH = 32
# With this many lines a block is about as tall as the widest one is wide. The layout keeps
# a circle around it free, so up to that height more attributes cost the graph little room.
MAX_LINES = 12

ELLIPSIS = "…"


class BlockVisualizer(VisualizerPlugin):
    """
    Draws a graph as an SVG fragment in which every node is a rectangle with its name and,
    under it, its attributes (spec 2.3.2).

    It keeps the markup contract every visualizer keeps (README, "Ugovor o oznakama"), so
    the platform lays the blocks out, moves them and draws the edges between them without
    knowing which plugin they came from. Only the inside of a node is different from the
    simple visualizer.

    A block is as large as what is written on it, and that is the size it gives the layout.
    What does not fit within `MAX_LINES` and `MAX_LINE_LENGTH` is shortened, so that one
    node with a hundred attributes does not cover the graph. Its details have everything.
    """

    def name(self) -> str:
        return "Block visualizer"

    def identifier(self) -> str:
        return "block_visualizer"

    def visualize(self, graph: Graph, **kwargs) -> str:
        """
        Generates the SVG fragment of the given graph.

        :param graph: The graph to visualize.
        :type graph: Graph
        :param kwargs: Not used by this plugin.
        :type kwargs: dict
        :return: The markup of the graph.
        :rtype: str
        :raises TypeError: If `graph` is not a `Graph`.
        :raises FileNotFoundError: If the template was not installed with the plugin.
        """
        if not isinstance(graph, Graph):
            raise TypeError("Value must be type of Graph")

        with open(TEMPLATE_PATH, "r", encoding="utf-8") as template_file:
            # The values come from a document of the user. Without autoescape, a `<` in one
            # of them would break the markup, and a `<script>` would run on the page.
            template = Template(template_file.read(), autoescape=True)

        labeller = NodeLabeller(graph)
        labels = {node.id: labeller.label(node) for node in graph.nodes}
        return template.render(
            nodes=[self.__node_data(node, labels[node.id]) for node in graph.nodes],
            edges=[self.__edge_data(edge, labels) for edge in graph.edges],
        )

    @classmethod
    def __node_data(cls, node: Node, label: str) -> Dict[str, Any]:
        lines, hidden = cls.__lines(node.attributes)
        rows = len(lines) + (1 if hidden else 0)
        widths = [cls.__width(label, TITLE_SIZE)]
        widths += [cls.__width(f"{line['name']}: {line['value']}", ATTRIBUTE_SIZE)
                   for line in lines]
        return {
            "id": node.id,
            "label": label,
            "details": cls.__details(f"id: {node.id}", node.attributes),
            "width": math.ceil(max(widths) + 2 * PADDING),
            # Without attributes there is only the title.
            "height": TITLE_HEIGHT + (rows * LINE_HEIGHT + PADDING if rows else 0),
            "lines": lines,
            "hidden": hidden,
        }

    @classmethod
    def __lines(cls, attributes: Dict[str, Any]) -> Tuple[List[Dict[str, str]], int]:
        """
        Picks what is written on the block.

        :param attributes: The attributes of the node.
        :type attributes: Dict[str, Any]
        :return: The name, the value and the type of every attribute that is written, in the
            order of the document, and how many are left out. If any are, one line fewer is
            written, since the last one says how many.
        :rtype: Tuple[List[Dict[str, str]], int]
        """
        written = len(attributes) if len(attributes) <= MAX_LINES else MAX_LINES - 1
        lines = []
        for name, value in list(attributes.items())[:written]:
            name, text = cls.__fit(name, cls.__text(value))
            lines.append({"name": name, "value": text, "type": cls.__type(value)})
        return lines, len(attributes) - written

    @classmethod
    def __fit(cls, name: str, value: str) -> Tuple[str, str]:
        """
        Shortens an attribute to one line of the block. The name gives way to the value, but
        not below half of the line, so neither of the two is ever lost.

        :return: The name and the value, as they are written on the block.
        :rtype: Tuple[str, str]
        """
        # HTML writes a line break and a row of spaces as one space.
        name, value = " ".join(name.split()), " ".join(value.split())
        room = MAX_LINE_LENGTH - len(": ")
        name = cls.__shorten(name, max(room - len(value), room // 2))
        return name, cls.__shorten(value, room - len(name))

    @staticmethod
    def __shorten(text: str, length: int) -> str:
        return text if len(text) <= length else text[:length - len(ELLIPSIS)] + ELLIPSIS

    @staticmethod
    def __width(text: str, size: int) -> float:
        """
        :return: How wide the text is in a fixed-width font of the given size.
        :rtype: float
        """
        cells = len(text)
        if not text.isascii():
            # A Chinese character or an emoji takes two places, and a mark that is written
            # over another character takes none.
            cells = sum(0 if unicodedata.category(character) in ("Mn", "Me", "Cf")
                        else 2 if unicodedata.east_asian_width(character) in ("W", "F")
                        else 1 for character in text)
        return cells * CHARACTER_WIDTH * size

    @staticmethod
    def __type(value: Any) -> str:
        """
        :return: What the value is, for the platform's CSS to tell a date from a text that
            looks like one: `boolean`, `number`, `date` or `text`.
        :rtype: str
        """
        # Asked first, because in Python a `bool` is an `int`.
        if isinstance(value, bool):
            return "boolean"
        if isinstance(value, (int, float)):
            return "number"
        return "date" if isinstance(value, date) else "text"

    @classmethod
    def __edge_data(cls, edge: Edge, labels: Dict[str, str]) -> Dict[str, Any]:
        source, target = (cls.__end(node, labels[node.id]) for node in (edge.source, edge.target))
        return {
            "source": edge.source.id,
            "target": edge.target.id,
            "directed": cls.__text(edge.directed),
            "details": cls.__details(f"{source} {'->' if edge.directed else '--'} {target}",
                                     edge.attributes),
        }

    @staticmethod
    def __end(node: Node, label: str) -> str:
        # An id is often made up by the data source (`node_57`) and says nothing by itself,
        # and two nodes can share a label, so the end of an edge is named by both.
        return node.id if label == node.id else f"{label} ({node.id})"

    @classmethod
    def __details(cls, heading: str, attributes: Dict[str, Any]) -> str:
        """
        :return: The heading, then every attribute as `name: value`, one per line.
        :rtype: str
        """
        return "\n".join([heading] + [f"{name}: {cls.__text(value)}"
                                      for name, value in attributes.items()])

    @staticmethod
    def __text(value: Any) -> str:
        # Python writes `True`. The document, the filter and JavaScript all write `true`.
        if isinstance(value, bool):
            return "true" if value else "false"
        return str(value)
