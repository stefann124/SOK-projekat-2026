import os
import sys
from typing import Any, Dict

from jinja2 import Template

from graph_explorer.api.model import Edge, Graph, Node
from graph_explorer.api.services import NodeLabeller, VisualizerPlugin

# `[tool.setuptools.data-files]` installs the template under the environment, and it is read
# back from there, as in the exercises (`11-app/core/.../shop_tree_view.py`). That folder is
# flat and shared by every installed component, so the file name carries the plugin name.
TEMPLATE_PATH = os.path.join(sys.prefix, "templates", "simple-visualizer.html")

NODE_RADIUS = 9
# How far under the centre of the circle the baseline of the label is. The arrowhead of an edge
# that comes from below fits between the two.
LABEL_OFFSET = NODE_RADIUS + 16
# Roughly how wide one character of the label is. The text is measured by the browser and
# not here, so this only has to be close enough for the box the layout keeps free.
CHARACTER_WIDTH = 6.5


class SimpleVisualizer(VisualizerPlugin):
    """
    Draws a graph as an SVG fragment in which every node is a circle with the one label
    that identifies it (spec 2.3.1). Everything else about a node is in its details, which
    the platform shows on mouseover.

    The fragment says what the graph **looks like, not where it is**. It holds no
    coordinates, because the platform places the nodes. The layout is therefore the same
    for every visualizer, and only the design is the plugin's own.

    The platform reads the graph back out of the markup, so the markup is a contract that
    every visualizer keeps:

    - `<g class="links">` first and `<g class="nodes">` after it, so the nodes are painted
      over the edges
    - one `<path class="link">` per edge, with `data-source`, `data-target`,
      `data-directed` (`true` or `false`) and `data-details`, and without `d`, which the
      platform computes
    - one `<g class="node">` per node, with `data-id`, `data-label`, `data-details`,
      `data-width` and `data-height`. The last two are the box the layout keeps other
      nodes out of
    - exactly one element in every node has the class `node-shape`: the outline of the node,
      drawn around the origin
    - no `<svg>`, no `<style>` and no `<script>`: all static content is in the platform
      (spec 2.3)
    """

    def name(self) -> str:
        return "Simple visualizer"

    def identifier(self) -> str:
        return "simple_visualizer"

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
            radius=NODE_RADIUS,
            label_offset=LABEL_OFFSET,
        )

    @classmethod
    def __node_data(cls, node: Node, label: str) -> Dict[str, Any]:
        return {
            "id": node.id,
            "label": label,
            "details": cls.__details(f"id: {node.id}", node.attributes),
            "width": max(2 * NODE_RADIUS, round(len(label) * CHARACTER_WIDTH)),
            "height": LABEL_OFFSET + NODE_RADIUS,
        }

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
