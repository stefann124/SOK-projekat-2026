from dataclasses import dataclass

from graph_explorer.api.model import Graph, Node

from .graph_query import GraphQuery, QueryError, induced_subgraph


@dataclass(frozen=True)
class Search(GraphQuery):
    """
    Keeps the nodes that contain a text in the name or in the value of one of their
    attributes (spec 2.1.2), ignoring case.

    A value that is not a string is searched as the text it is shown as: `21000` as
    `"21000"`, a date as `"1990-03-14"`, a float as `"1.68"`. The id of a node is not
    searched, only its attributes, and only the attributes of nodes, not of edges.

    The text is trimmed, and a text with nothing in it is refused, since it would keep
    every node and say nothing about what the user wanted.

    :param text: The text to look for.
    :type text: str
    :raises QueryError: If the text is empty.
    """

    text: str

    def __post_init__(self):
        if not isinstance(self.text, str):
            raise TypeError('Search text must be type of str')
        text = self.text.strip()
        if not text:
            raise QueryError('The search query is empty. Enter the text to search for.')
        # The only way to set a field of a frozen dataclass.
        object.__setattr__(self, 'text', text)

    @property
    def kind(self) -> str:
        return 'search'

    def __str__(self) -> str:
        return self.text

    def apply(self, graph: Graph) -> Graph:
        """
        Applies the search to a graph.

        :param graph: The graph to search. It is not changed.
        :type graph: Graph
        :return: The subgraph induced by the nodes that contain the text.
        :rtype: Graph
        """
        needle = self.text.casefold()
        return induced_subgraph(graph, (node.id for node in graph.nodes if _contains(node, needle)))


def _contains(node: Node, needle: str) -> bool:
    return any(needle in name.casefold() or needle in str(value).casefold()
               for name, value in node.attributes.items())
