from typing import Any, Dict, List, Optional, Set, Tuple

from graph_explorer.api.model import Edge, Graph, Node

from .traversal import by_connectivity, other_end, outgoing_edges, pick_root

INDENT = "  "
EMPTY = "(empty graph)"
ALREADY_SHOWN = "(already shown)"


class GraphTextView(object):
    """
    Renders a graph as indented text: every node with its attributes, and under it the
    nodes its edges lead to, each line of an edge naming its label.

    It lives in the platform rather than in the web layer, so the same rendering works
    under any framework, and in the command line once there is one.

    A graph is not a tree: it can be cyclic, and a node can be reached along several
    paths. Every node is therefore expanded exactly once, and any later arrival at it is
    printed as a back reference. That is what keeps a cycle from turning into endless
    output, without hiding the cycle from view.

    The walk keeps its own stack instead of recursing, so a long chain, which an
    arbitrary document can have, does not run into Python's recursion limit.

    ::

        registry:
          type: Registry
          people -> person_0:
            name: Ana
            friend -> person_3:
              ...
            mentor -> person_0: (already shown)
    """

    def render(self, graph: Optional[Graph], root_id: Optional[str] = None) -> str:
        """
        Renders the graph, starting from a root node.

        Nodes the root does not lead to, in another component or only pointing at it,
        follow under a heading that says how many there are, each part again starting
        from its most connected node.

        :param graph: The graph to render.
        :type graph: Optional[Graph]
        :param root_id: The node to start from. When not given, the most connected node,
            with ties broken on id, so that the same graph always renders the same way.
        :type root_id: Optional[str]
        :return: The indented text, or `(empty graph)` for a graph with no nodes.
        :rtype: str
        :raises KeyError: If `root_id` names no node of the graph.
        """
        if graph is None or not graph.nodes:
            return EMPTY

        outgoing = outgoing_edges(graph)
        root = graph.get_node(root_id) if root_id is not None else pick_root(graph, outgoing)
        if root is None:
            raise KeyError(f"No node with id '{root_id}' in the graph.")

        lines: List[str] = []
        expanded: Set[str] = set()
        self.__unfold(root, outgoing, expanded, lines)

        remaining = [node for node in graph.nodes if node.id not in expanded]
        if remaining:
            lines.append("")
            lines.append(f"# {len(remaining)} node(s) not reachable from '{root.id}':")
            for node in by_connectivity(remaining, outgoing):
                # Unfolding one of them may already have pulled this one in.
                if node.id not in expanded:
                    self.__unfold(node, outgoing, expanded, lines)

        return "\n".join(lines)

    def __unfold(self, start: Node, outgoing: Dict[str, List[Edge]], expanded: Set[str],
                 lines: List[str]):
        """
        Writes the lines of one node and of everything it leads to, depth first, in the
        order a recursive walk would write them.

        A node's children go on the stack in reverse, so the first is taken first, and
        whether a node was already shown is asked when it is taken, not when it is put
        on the stack, after everything before it has been written.
        """
        # (node, the edge it was reached by, depth)
        stack: List[Tuple[Node, Optional[Edge], int]] = [(start, None, 0)]
        while stack:
            node, via, depth = stack.pop()
            pad = INDENT * depth
            heading = node.id if via is None else f"{self.__arrow(via)}{node.id}"

            if node.id in expanded:
                # Printed in full somewhere above. Printing it again would never end on
                # a cyclic graph.
                lines.append(f"{pad}{heading}: {ALREADY_SHOWN}")
                continue

            expanded.add(node.id)
            lines.append(f"{pad}{heading}:")
            for name, value in node.attributes.items():
                lines.append(f"{pad}{INDENT}{name}: {self.__text(value)}")

            # An undirected edge leads out of both its ends, so the one the walk came by
            # would lead straight back. It is the way here, not a second path.
            children = [(other_end(edge, node.id), edge, depth + 1)
                        for edge in outgoing.get(node.id, []) if edge is not via]
            stack.extend(reversed(children))

    @staticmethod
    def __arrow(edge: Edge) -> str:
        arrow = "->" if edge.directed else "--"
        label = edge.get_attribute("label")
        return f"{label} {arrow} " if label not in (None, "") else f"{arrow} "

    @staticmethod
    def __text(value: Any) -> str:
        # `str(True)` is how Python spells it. The filter reads `true`, so the page says it
        # the way the user writes it.
        if isinstance(value, bool):
            return "true" if value else "false"
        return str(value)
