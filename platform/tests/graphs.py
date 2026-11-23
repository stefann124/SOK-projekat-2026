"""
Graphs the tests are run against, built by hand so that nothing depends on an installed
data source and every expected result can be worked out by reading this file.

Between them they cover every kind of graph the model has to support for the
checkpoint (spec 3.6): connected and disconnected, cyclic and acyclic, directed and
undirected. Attribute values carry every type the model allows (int, float, str, date),
since the order a filter applies is decided by the type (spec 2.1.2).
"""
from datetime import date

from graph_explorer.api.model import Edge, Graph, Node


def people() -> Graph:
    """
    A directed graph that is **cyclic and disconnected**.

    ::

        p1 Ana    Person  age 34  height 1.68  born 1990-03-14  city "Novi Sad"
        p2 Marko  Person  age 28  height 1.82  born 1996-07-01
        p3 Jovana Person  age 41  height 1.75  born 1983-11-30
        c1 Novi Sad    City  postal_code 21000
        c2 Beograd     City  postal_code 11000
        c3 Kragujevac  City  postal_code 34000
        f1 Acme   Company  founded 2001-05-20  employees 120
        n1        Note     text "remember the milk"       (isolated)

        p1 -> p2 -> p1                 a cycle of two
        p1 -> p2 -> p3 -> p1           a cycle of three
        p1 -> p1                       a self-loop
        p1 -> c1, p2 -> c2, p3 -> c3, f1 -> c1

    No attribute value contains a node id, which is what lets a test show that the
    search does not look at ids.

    :return: A new graph; every call builds its own.
    :rtype: Graph
    """
    graph = Graph(directed=True)
    nodes = {
        "p1": Node("p1", {"type": "Person", "name": "Ana", "age": 34, "height": 1.68,
                          "born": date(1990, 3, 14), "city": "Novi Sad"}),
        "p2": Node("p2", {"type": "Person", "name": "Marko", "age": 28, "height": 1.82,
                          "born": date(1996, 7, 1)}),
        "p3": Node("p3", {"type": "Person", "name": "Jovana", "age": 41, "height": 1.75,
                          "born": date(1983, 11, 30)}),
        "c1": Node("c1", {"type": "City", "name": "Novi Sad", "postal_code": 21000}),
        "c2": Node("c2", {"type": "City", "name": "Beograd", "postal_code": 11000}),
        "c3": Node("c3", {"type": "City", "name": "Kragujevac", "postal_code": 34000}),
        "f1": Node("f1", {"type": "Company", "name": "Acme", "founded": date(2001, 5, 20),
                          "employees": 120}),
        "n1": Node("n1", {"type": "Note", "text": "remember the milk"}),
    }
    for node in nodes.values():
        graph.add_node(node)

    for source, target in [("p1", "p2"), ("p2", "p1"), ("p2", "p3"), ("p3", "p1"),
                           ("p1", "p1"), ("p1", "c1"), ("p2", "c2"), ("p3", "c3"),
                           ("f1", "c1")]:
        graph.add_edge(Edge(nodes[source], nodes[target], directed=True))
    return graph


def roads() -> Graph:
    """
    An **undirected** graph that is cyclic and connected: four cities and the roads
    between them.

    ::

        ns Novi Sad    postal_code 21000  population 368967
        bg Beograd     postal_code 11000  population 1681405
        kg Kragujevac  postal_code 34000  population 171197
        su Subotica    postal_code 24000  population 105681

        ns -- bg -- kg -- ns           a cycle of three
        ns -- su

    :return: A new graph; every call builds its own.
    :rtype: Graph
    """
    graph = Graph(directed=False)
    nodes = {
        "ns": Node("ns", {"name": "Novi Sad", "postal_code": 21000, "population": 368967}),
        "bg": Node("bg", {"name": "Beograd", "postal_code": 11000, "population": 1681405}),
        "kg": Node("kg", {"name": "Kragujevac", "postal_code": 34000, "population": 171197}),
        "su": Node("su", {"name": "Subotica", "postal_code": 24000, "population": 105681}),
    }
    for node in nodes.values():
        graph.add_node(node)

    for source, target in [("ns", "bg"), ("bg", "kg"), ("kg", "ns"), ("ns", "su")]:
        graph.add_edge(Edge(nodes[source], nodes[target], directed=False))
    return graph


def company() -> Graph:
    """
    A directed graph that is **acyclic and connected**: who reports to whom.

    ::

        ceo   Mila    level 1  salary 9000.0
        cto   Petar   level 2  salary 7000.0
        cfo   Ivana   level 2  salary 6800.0
        dev1  Luka    level 3  salary 4200.0
        dev2  Sara    level 3  salary 4500.0

        ceo -> cto -> dev1
        ceo -> cfo
        cto -> dev2

    :return: A new graph; every call builds its own.
    :rtype: Graph
    """
    graph = Graph(directed=True)
    nodes = {
        "ceo": Node("ceo", {"name": "Mila", "level": 1, "salary": 9000.0}),
        "cto": Node("cto", {"name": "Petar", "level": 2, "salary": 7000.0}),
        "cfo": Node("cfo", {"name": "Ivana", "level": 2, "salary": 6800.0}),
        "dev1": Node("dev1", {"name": "Luka", "level": 3, "salary": 4200.0}),
        "dev2": Node("dev2", {"name": "Sara", "level": 3, "salary": 4500.0}),
    }
    for node in nodes.values():
        graph.add_node(node)

    for source, target in [("ceo", "cto"), ("ceo", "cfo"), ("cto", "dev1"), ("cto", "dev2")]:
        graph.add_edge(Edge(nodes[source], nodes[target], directed=True))
    return graph


#: Every kind of graph above, by name, for tests that must hold on all of them.
ALL_KINDS = {
    "directed, cyclic, disconnected": people,
    "undirected, cyclic, connected": roads,
    "directed, acyclic, connected": company,
}


def ids(graph: Graph) -> set:
    """
    Names the nodes of a graph, which is what most assertions compare.

    :param graph: The graph.
    :type graph: Graph
    :return: The ids of its nodes.
    :rtype: set
    """
    return {node.id for node in graph.nodes}


def edge_pairs(graph: Graph) -> set:
    """
    Names the edges of a graph as `(source id, target id)` pairs.

    :param graph: The graph.
    :type graph: Graph
    :return: The ends of its edges.
    :rtype: set
    """
    return {(edge.source.id, edge.target.id) for edge in graph.edges}
