"""
Questions the tests ask of a parsed graph that the model does not answer itself: which
edges it has, and whether it has a cycle.

Edges are compared by the ids of their ends. The parser makes up an id for an object that
declares none, so a test that needs such a node finds it by an attribute instead of
depending on how the id was made up.
"""
from typing import Any, Dict, List, Set, Tuple

from graph_explorer.api.model import Graph


def links(graph: Graph, label: str = None) -> List[Tuple[str, str]]:
    """
    Names the edges of a graph by the ids of their ends.

    :param graph: The graph.
    :type graph: Graph
    :param label: Only the edges with this label, or every edge if None.
    :type label: str
    :return: (source id, target id) of every such edge, sorted.
    :rtype: List[Tuple[str, str]]
    """
    return sorted(
        (edge.source.id, edge.target.id)
        for edge in graph.edges
        if label is None or edge.get_attribute("label") == label
    )


def labels(graph: Graph) -> Set[str]:
    """
    :return: The labels the edges of a graph carry.
    :rtype: Set[str]
    """
    return {edge.get_attribute("label") for edge in graph.edges}


def node_with(graph: Graph, attribute: str, value: Any) -> str:
    """
    Finds the one node that holds an attribute with the given value.

    :return: The id of that node.
    :rtype: str
    :raises AssertionError: If no node, or more than one, holds it.
    """
    found = [node.id for node in graph.nodes if node.get_attribute(attribute) == value]
    if len(found) != 1:
        raise AssertionError(f"expected one node with {attribute} == {value!r}, found {found}")
    return found[0]


def has_cycle(graph: Graph) -> bool:
    """
    Tells whether a directed graph has a cycle, a self-loop included.

    A depth-first search without recursion, so that a long chain in a graph of a few hundred
    nodes cannot run into the limit of the stack.

    :param graph: A directed graph.
    :type graph: Graph
    :return: True if some node can be reached from itself.
    :rtype: bool
    """
    successors: Dict[str, List[str]] = {node.id: [] for node in graph.nodes}
    for edge in graph.edges:
        successors[edge.source.id].append(edge.target.id)

    on_path, done = set(), set()
    for start in successors:
        if start in done:
            continue
        on_path.add(start)
        stack = [(start, iter(successors[start]))]
        while stack:
            node, remaining = stack[-1]
            for child in remaining:
                if child in on_path:
                    return True
                if child not in done:
                    on_path.add(child)
                    stack.append((child, iter(successors[child])))
                    break
            else:
                on_path.discard(node)
                done.add(node)
                stack.pop()
    return False
