from typing import Dict, Optional, Set

from graph_explorer.api.model import Graph, Node

# The conventional keys for a node's own name, tried in this order.
NAME_ATTRIBUTES = ("name", "label", "title")

# The conventional keys for what sort of thing a node is. Never its name, however much the
# values differ: once a filter leaves a single address, its `type` is as distinct as its
# `street`, and the address would be named "Address".
KIND_ATTRIBUTES = ("type", "kind", "category")

# The share of distinct values from which an attribute counts as naming its node.
# `street`, with 135 values across 140 addresses, does. `department`, with 5 values across
# 15 companies, does not.
MIN_DISTINCTNESS = 0.5

# A long label runs over the neighbouring nodes. The whole value belongs in the details a
# visualizer shows on mouseover.
MAX_LENGTH = 24

ELLIPSIS = "…"


class NodeLabeller(object):
    """
    Picks the text that names a node.

    A data source parses an **arbitrary** document (spec 2.2), so every visualizer gets
    nodes whose attributes it has never seen and has to find something to write on them.
    The rule is here, in the library every visualizer depends on, so that each plugin does
    not make up its own and the same node has the same name in all of them.

    The rule, in order:

    1. the conventional name keys: `name`, `label`, `title`
    2. the string attribute whose values vary most across the graph. What identifies a
       node is not the key but a value that is the node's own (spec 2.3.1), and this finds
       such a value under any key except `type`, `kind` and `category`, which say what sort
       of node it is and not which one
    3. the id of the node, which is unique by definition

    Only strings are names. A number or a date can be just as distinct, but `21000` says
    nothing about what the node is.

    The constructor reads the whole graph, so one labeller is made for a graph and then
    asked about each of its nodes:

        labeller = NodeLabeller(graph)
        texts = [labeller.label(node) for node in graph.nodes]
    """

    def __init__(self, graph: Graph, max_length: int = MAX_LENGTH):
        """
        :param graph: The graph whose nodes will be named.
        :type graph: Graph
        :param max_length: The most characters a label may have. A circle and a block have
            room for different amounts of text, so each visualizer gives its own.
        :type max_length: int
        :raises TypeError: If `graph` is not a `Graph` or `max_length` is not an `int`.
        :raises ValueError: If `max_length` is less than 1.
        """
        if not isinstance(graph, Graph):
            raise TypeError("Value must be type of Graph")
        if not isinstance(max_length, int) or isinstance(max_length, bool):
            raise TypeError("Value must be type of int")
        if max_length < 1:
            raise ValueError("The maximum length of a label must be at least 1")
        self.__max_length = max_length
        self.__distinctness = self.__measure_distinctness(graph)

    def label(self, node: Node) -> str:
        """
        Retrieves the text that names the given node, by the rule above.

        :param node: The node to name, one of the graph this labeller was made for.
        :type node: Node
        :return: The label, at most `max_length` characters long.
        :rtype: str
        """
        text = self.__conventional_name(node) or self.__most_distinct_value(node) or node.id
        return self.__shorten(text)

    def __conventional_name(self, node: Node) -> Optional[str]:
        for name in NAME_ATTRIBUTES:
            text = self.__text_of(node.get_attribute(name))
            if text:
                return text
        return None

    def __most_distinct_value(self, node: Node) -> Optional[str]:
        best_text = None
        best_share = 0.0
        for name, value in node.attributes.items():
            text = self.__text_of(value)
            if not text:
                continue
            share = self.__distinctness.get(name, 0.0)
            # Strictly greater, so of two equally distinct attributes the one the document
            # writes first wins, and the same graph always gets the same labels.
            if share >= MIN_DISTINCTNESS and share > best_share:
                best_text, best_share = text, share
        return best_text

    def __shorten(self, text: str) -> str:
        if len(text) <= self.__max_length:
            return text
        return text[:self.__max_length - len(ELLIPSIS)] + ELLIPSIS

    @staticmethod
    def __text_of(value) -> Optional[str]:
        """
        :return: The value on one line, with the spaces around it dropped and those inside
            it, line breaks included, made single. None if it is not a string or has
            nothing but spaces in it.
        :rtype: Optional[str]
        """
        if not isinstance(value, str):
            return None
        return " ".join(value.split()) or None

    @classmethod
    def __measure_distinctness(cls, graph: Graph) -> Dict[str, float]:
        """
        Measures how far each string attribute that can name a node tells the nodes apart:
        its distinct values over the nodes that carry it. Nodes without the attribute do not count, since a
        `street` names addresses however few of the nodes are addresses.

        :param graph: The graph to measure.
        :type graph: Graph
        :return: The share of distinct values, above 0 and at most 1, by attribute name.
        :rtype: Dict[str, float]
        """
        values: Dict[str, Set[str]] = {}
        carriers: Dict[str, int] = {}
        for node in graph.nodes:
            for name, value in node.attributes.items():
                text = cls.__text_of(value)
                if text and name not in KIND_ATTRIBUTES:
                    values.setdefault(name, set()).add(text)
                    carriers[name] = carriers.get(name, 0) + 1
        return {name: len(seen) / carriers[name] for name, seen in values.items()}
