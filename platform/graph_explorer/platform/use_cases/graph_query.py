from abc import ABC, abstractmethod
from typing import Iterable

from graph_explorer.api.model import Edge, Graph, Node


class QueryError(ValueError):
    """
    A query the user got wrong: an empty search, a filter that is not of the form
    `<attribute> <comparator> <value>`, or a value of the wrong type for the attribute.

    Its message is written for the user, so the web application and the CLI show it
    as it is. It is a `ValueError`, but a separate class, so that they can catch exactly
    this and not hide a `ValueError` raised by a bug somewhere else.
    """


class GraphQuery(ABC):
    """
    A query over a graph that answers with a subgraph (spec 2.1.2).

    This is the Strategy of the search and filter feature: `Search` and `Filter` are
    interchangeable ways of choosing the nodes to keep, and whoever applies a query (the
    workspace, which holds a chain of them) calls only `apply` and does not care which one
    it has. A new kind of query is a new subclass, and nothing that applies queries changes.

    A query is a value: it is built once, applied to any number of graphs, and never
    changes. That is what lets a workspace replay its chain on the initial graph.

    A query describes itself, so that the chain of applied queries can be listed back to
    the user (spec 2.1.2): `kind` says what it is, and `str` gives it as it was written.
    """

    @property
    @abstractmethod
    def kind(self) -> str:
        """
        Retrieves what the query is, e.g. `search` or `filter`.

        :return: The kind of the query.
        :rtype: str
        """
        pass

    @abstractmethod
    def apply(self, graph: Graph) -> Graph:
        """
        Applies the query to a graph.

        :param graph: The graph to query. It is not changed.
        :type graph: Graph
        :return: A new graph holding the part of `graph` that satisfies the query.
        :rtype: Graph
        :raises QueryError: If the query cannot be applied to this graph.
        """
        pass


def induced_subgraph(graph: Graph, node_ids: Iterable[str]) -> Graph:
    """
    Builds the subgraph of a graph induced by a set of its nodes: those nodes, and every
    edge of the graph whose two ends are both among them. An edge with one end outside the
    set is dropped, since an edge without a node to end at cannot be drawn.

    The result has the direction of the graph (an empty result of a directed graph is
    still a directed graph, so that a query can be applied to it) and the edges keep
    theirs. Self-loops and parallel edges survive like any other edge.

    The nodes and edges are copies. `Node.attributes` is the live dictionary, so sharing
    the objects would let an edit made on the subgraph change the graph it came from, and
    with it the initial graph a workspace goes back to.

    :param graph: The graph to take the subgraph of. It is not changed.
    :type graph: Graph
    :param node_ids: The ids of the nodes to keep. An id the graph does not hold is ignored.
    :type node_ids: Iterable[str]
    :return: The induced subgraph, with the nodes and edges in the order of `graph`.
    :rtype: Graph
    """
    keep = set(node_ids)
    subgraph = Graph(directed=graph.directed)

    copies = {}
    for node in graph.nodes:
        if node.id in keep:
            copies[node.id] = Node(node.id, dict(node.attributes))
            subgraph.add_node(copies[node.id])

    for edge in graph.edges:
        if edge.source.id in copies and edge.target.id in copies:
            subgraph.add_edge(Edge(copies[edge.source.id], copies[edge.target.id],
                                   edge.directed, dict(edge.attributes)))
    return subgraph
