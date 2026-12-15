from typing import Callable, Dict, List, Tuple

from graph_explorer.api.model import Edge, Graph, Node


def outgoing_edges(graph: Graph) -> Dict[str, List[Edge]]:
    """
    Maps the id of every node to the edges that lead out of it.

    A directed edge leads out of its source only. An undirected one leads out of
    both of its ends, so a tree can be unfolded from either side of it, except a loop,
    whose two ends are one node and which leads out of it once.

    :param graph: The graph to index.
    :type graph: Graph
    :return: A mapping of node id to its outgoing edges, in the order the graph holds them.
    :rtype: Dict[str, List[Edge]]
    """
    outgoing: Dict[str, List[Edge]] = {}
    for edge in graph.edges:
        outgoing.setdefault(edge.source.id, []).append(edge)
        if not edge.directed and edge.target.id != edge.source.id:
            outgoing.setdefault(edge.target.id, []).append(edge)
    return outgoing


def other_end(edge: Edge, node_id: str) -> Node:
    """
    Retrieves the node an edge leads to when it is followed away from the given
    node. On an undirected edge that is whichever end the walk did not come from.

    :param edge: The edge being followed.
    :type edge: Edge
    :param node_id: The id of the node the edge is followed away from.
    :type node_id: str
    :return: The node at the other end.
    :rtype: Node
    """
    return edge.target if edge.source.id == node_id else edge.source


def pick_root(graph: Graph, outgoing: Dict[str, List[Edge]]) -> Node:
    """
    Chooses the node a tree is unfolded from.

    The most connected node shows the most of the graph before the first back
    reference. Ties break on id, so the same graph always unfolds the same way.

    :param graph: The graph to choose in, with at least one node.
    :type graph: Graph
    :param outgoing: The index built by `outgoing_edges`.
    :type outgoing: Dict[str, List[Edge]]
    :return: The node to start from.
    :rtype: Node
    """
    return max(graph.nodes, key=connectivity_key(outgoing))


def by_connectivity(nodes: List[Node], outgoing: Dict[str, List[Edge]]) -> List[Node]:
    """
    Orders nodes the way `pick_root` chooses between them: most connected first.

    :param nodes: The nodes to order.
    :type nodes: List[Node]
    :param outgoing: The index built by `outgoing_edges`.
    :type outgoing: Dict[str, List[Edge]]
    :return: The nodes, most connected first.
    :rtype: List[Node]
    """
    return sorted(nodes, key=connectivity_key(outgoing), reverse=True)


def connectivity_key(outgoing: Dict[str, List[Edge]]) -> Callable[[Node], Tuple[int, str]]:
    """
    Builds the sort key that ranks a node by how connected it is.

    :param outgoing: The index built by `outgoing_edges`.
    :type outgoing: Dict[str, List[Edge]]
    :return: A key function over nodes.
    :rtype: Callable[[Node], Tuple[int, str]]
    """
    def key(node: Node) -> Tuple[int, str]:
        return len(outgoing.get(node.id, [])), node.id

    return key
