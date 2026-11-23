import unittest
from datetime import date

from graph_explorer.api.model import Edge, Graph, Node

from graphs import ALL_KINDS


class TestOneNodePerId(unittest.TestCase):
    """
    A graph holds exactly one node object per id, and every edge leads to that object.

    A node is equal to any other node with its id, so a second object under a taken id
    passes every comparison while carrying different attributes. Taking it in would
    either replace the node the graph holds, losing its attributes, or leave two
    versions of one node in the graph, one seen through `nodes` and another through the
    edges. Both are silent, so the graph refuses the second object instead.
    """

    def test_a_second_node_with_a_taken_id_is_refused(self):
        graph = Graph()
        ana = Node("a", {"name": "Ana", "age": 34})
        graph.add_node(ana)

        with self.assertRaises(ValueError) as raised:
            graph.add_node(Node("a"))
        self.assertIn("'a'", str(raised.exception))

        self.assertIs(graph.get_node("a"), ana)
        self.assertEqual(graph.get_node("a").attributes, {"name": "Ana", "age": 34})

    def test_adding_the_same_node_again_changes_nothing(self):
        graph = Graph()
        ana = Node("a", {"name": "Ana"})
        graph.add_node(ana)
        graph.add_node(ana)

        self.assertEqual(len(graph.nodes), 1)
        self.assertIs(graph.get_node("a"), ana)

    def test_an_edge_brings_its_new_ends_into_the_graph(self):
        graph = Graph()
        graph.add_edge(Edge(Node("x"), Node("y")))
        self.assertEqual({node.id for node in graph.nodes}, {"x", "y"})

    def test_an_edge_between_nodes_already_in_the_graph_is_taken(self):
        graph = Graph()
        ana, boris = Node("a"), Node("b")
        graph.add_node(ana)
        graph.add_node(boris)

        graph.add_edge(Edge(ana, boris))

        self.assertEqual(len(graph.nodes), 2)
        self.assertIs(graph.edges[0].source, ana)
        self.assertIs(graph.edges[0].target, boris)

    def test_an_edge_built_from_ids_alone_is_refused(self):
        # How a data source written against the model would naturally go wrong: the
        # nodes are added with their attributes, then the edges are built from the ids
        # an edge list gives. Before, every node on an edge lost its attributes.
        graph = Graph()
        for node_id, name in [("a", "Ana"), ("b", "Boris")]:
            graph.add_node(Node(node_id, {"name": name}))

        with self.assertRaises(ValueError):
            graph.add_edge(Edge(Node("a"), Node("b")))

        self.assertEqual(graph.get_node("a").attributes, {"name": "Ana"})
        self.assertEqual(graph.get_node("b").attributes, {"name": "Boris"})

    def test_a_refused_edge_leaves_the_graph_unchanged(self):
        # The new end is not taken in on its own when the other end is refused.
        graph = Graph()
        graph.add_node(Node("a"))

        with self.assertRaises(ValueError):
            graph.add_edge(Edge(Node("x"), Node("a")))

        self.assertEqual({node.id for node in graph.nodes}, {"a"})
        self.assertEqual(graph.edges, [])

    def test_a_removed_id_can_be_taken_again(self):
        graph = Graph()
        graph.add_node(Node("a", {"name": "Ana"}))
        graph.remove_node(graph.get_node("a"))

        boris = Node("a", {"name": "Boris"})
        graph.add_node(boris)

        self.assertIs(graph.get_node("a"), boris)

    def test_every_edge_leads_to_the_node_the_graph_holds(self):
        for kind, build in ALL_KINDS.items():
            with self.subTest(graph=kind):
                graph = build()
                for edge in graph.edges:
                    self.assertIs(graph.get_node(edge.source.id), edge.source)
                    self.assertIs(graph.get_node(edge.target.id), edge.target)


class TestDirection(unittest.TestCase):
    """
    A graph is either directed or undirected (spec 2.1), and its edges agree with it.

    Every edge carries its own `directed` flag, which is what the views read to decide
    whether to draw an arrow. If the flag could differ from the graph's, an undirected
    graph could still show arrows, and `Edge(x, y)`, directed by default, would put one
    there without anyone asking.
    """

    def test_a_directed_graph_takes_directed_edges(self):
        graph = Graph(directed=True)
        graph.add_edge(Edge(Node("a"), Node("b"), directed=True))
        self.assertEqual(len(graph.edges), 1)

    def test_an_undirected_graph_takes_undirected_edges(self):
        graph = Graph(directed=False)
        graph.add_edge(Edge(Node("a"), Node("b"), directed=False))
        self.assertEqual(len(graph.edges), 1)

    def test_a_directed_graph_refuses_an_undirected_edge(self):
        graph = Graph(directed=True)
        with self.assertRaises(ValueError) as raised:
            graph.add_edge(Edge(Node("a"), Node("b"), directed=False))
        self.assertIn("undirected edge", str(raised.exception))

    def test_an_undirected_graph_refuses_a_directed_edge(self):
        graph = Graph(directed=False)
        with self.assertRaises(ValueError) as raised:
            graph.add_edge(Edge(Node("a"), Node("b"), directed=True))
        self.assertIn("directed edge", str(raised.exception))

    def test_an_undirected_graph_refuses_an_edge_left_at_its_default(self):
        # An edge is directed unless it is told otherwise.
        with self.assertRaises(ValueError):
            Graph(directed=False).add_edge(Edge(Node("a"), Node("b")))

    def test_a_refused_edge_leaves_the_graph_unchanged(self):
        # Neither end is taken in, not even one the graph did not hold yet.
        graph = Graph(directed=False)
        graph.add_node(Node("a"))

        with self.assertRaises(ValueError):
            graph.add_edge(Edge(graph.get_node("a"), Node("x"), directed=True))

        self.assertEqual({node.id for node in graph.nodes}, {"a"})
        self.assertEqual(graph.edges, [])

    def test_every_test_graph_agrees_with_its_edges(self):
        for kind, build in ALL_KINDS.items():
            with self.subTest(graph=kind):
                graph = build()
                for edge in graph.edges:
                    self.assertEqual(edge.directed, graph.directed)

    def test_a_graph_without_edges_can_change_its_direction(self):
        # Nodes alone say nothing about direction.
        graph = Graph(directed=True)
        graph.add_node(Node("a"))

        graph.directed = False

        self.assertFalse(graph.directed)

    def test_a_graph_with_edges_cannot_change_its_direction(self):
        graph = Graph(directed=True)
        graph.add_edge(Edge(Node("a"), Node("b")))

        with self.assertRaises(ValueError):
            graph.directed = False

        self.assertTrue(graph.directed)
        self.assertTrue(graph.edges[0].directed)

    def test_an_edge_cannot_change_its_direction(self):
        # It may already be in a graph, which would then hold an edge that disagrees.
        edge = Edge(Node("a"), Node("b"))
        with self.assertRaises(AttributeError):
            edge.directed = False

    def test_the_direction_of_a_graph_must_be_a_bool(self):
        with self.assertRaises(TypeError):
            Graph(directed="no")
        with self.assertRaises(TypeError):
            Graph().directed = 0

    def test_the_direction_of_an_edge_must_be_a_bool(self):
        # A non-empty string is true, so this would have been a directed edge.
        with self.assertRaises(TypeError):
            Edge(Node("a"), Node("b"), directed="false")


class TestValues(unittest.TestCase):
    """
    A value keeps the type the data gave it (spec 2.1): `int`, `float`, `str` or `date`.
    Anything else is refused, on a node and on an edge alike, instead of being stored as
    text that a filter would then compare letter by letter.
    """

    def test_every_allowed_type_is_kept_as_it_is(self):
        born = date(1990, 3, 14)
        node = Node("a", {"age": 34, "height": 1.68, "name": "Ana", "born": born})

        self.assertIs(type(node.get_attribute("age")), int)
        self.assertIs(type(node.get_attribute("height")), float)
        self.assertIs(type(node.get_attribute("name")), str)
        self.assertEqual(node.get_attribute("born"), born)

    def test_a_value_of_another_type_is_refused(self):
        for value in (None, [1, 2], {"x": 1}, (1, 2)):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    Node("a", {"x": value})
                with self.assertRaises(TypeError):
                    Edge(Node("a"), Node("b"), attributes={"x": value})

    def test_an_attribute_name_must_be_a_str(self):
        with self.assertRaises(TypeError):
            Node("a").set_attribute(1, "one")


class TestRemoval(unittest.TestCase):
    """A node goes only once no edge touches it, which the CLI relies on (spec 2.1.6)."""

    def test_a_node_on_an_edge_cannot_be_removed(self):
        graph = Graph()
        ana, boris = Node("a"), Node("b")
        graph.add_edge(Edge(ana, boris))

        with self.assertRaises(ValueError):
            graph.remove_node(ana)

        self.assertIn(ana, graph)

    def test_a_node_is_removed_once_its_edges_are(self):
        graph = Graph()
        ana, boris = Node("a"), Node("b")
        edge = Edge(ana, boris)
        graph.add_edge(edge)

        graph.remove_edge(edge)
        graph.remove_node(ana)

        self.assertNotIn(ana, graph)
        self.assertEqual({node.id for node in graph.nodes}, {"b"})


class TestEdgeEquality(unittest.TestCase):
    """In an undirected graph `A--B` and `B--A` are one edge (spec 2.1.1), and `A->B` and
    `B->A` are two."""

    def test_undirected_edges_are_equal_either_way_round(self):
        ana, boris = Node("a"), Node("b")
        one = Edge(ana, boris, directed=False)
        other = Edge(boris, ana, directed=False)

        self.assertEqual(one, other)
        self.assertEqual(hash(one), hash(other))

    def test_directed_edges_differ_by_direction(self):
        ana, boris = Node("a"), Node("b")
        self.assertNotEqual(Edge(ana, boris), Edge(boris, ana))

    def test_a_directed_and_an_undirected_edge_differ(self):
        ana, boris = Node("a"), Node("b")
        self.assertNotEqual(Edge(ana, boris), Edge(ana, boris, directed=False))


def parts(graph: Graph) -> int:
    """
    Counts the connected parts of a graph, ignoring the direction of its edges.

    :param graph: The graph.
    :type graph: Graph
    :return: The number of parts.
    :rtype: int
    """
    around = {node.id: set() for node in graph.nodes}
    for edge in graph.edges:
        around[edge.source.id].add(edge.target.id)
        around[edge.target.id].add(edge.source.id)

    seen, count = set(), 0
    for start in around:
        if start in seen:
            continue
        count += 1
        stack = [start]
        while stack:
            current = stack.pop()
            if current not in seen:
                seen.add(current)
                stack.extend(around[current] - seen)
    return count


def has_cycle(graph: Graph) -> bool:
    """
    Tells whether a graph has a cycle, following its edges the way they point.

    :param graph: The graph.
    :type graph: Graph
    :return: True when the graph has a cycle.
    :rtype: bool
    """
    if not graph.directed:
        # Without a cycle every part is a tree, with one edge fewer than it has nodes.
        return len(graph.edges) > len(graph.nodes) - parts(graph)

    finished, on_path = set(), set()

    def reaches_back(node: Node) -> bool:
        on_path.add(node.id)
        for neighbor in graph.neighbors(node):
            if neighbor.id in on_path:
                return True
            if neighbor.id not in finished and reaches_back(neighbor):
                return True
        on_path.discard(node.id)
        finished.add(node.id)
        return False

    return any(node.id not in finished and reaches_back(node) for node in graph.nodes)


class TestKinds(unittest.TestCase):
    """
    The model holds every kind of graph the checkpoint names (spec 3.6): connected and
    disconnected, cyclic and acyclic, directed and undirected. Each test graph is the
    kind its name in `ALL_KINDS` says.
    """

    def test_every_test_graph_is_the_kind_its_name_says(self):
        for kind, build in ALL_KINDS.items():
            with self.subTest(graph=kind):
                direction, cycles, connection = kind.split(", ")
                graph = build()

                self.assertEqual(graph.directed, direction == "directed")
                self.assertEqual(has_cycle(graph), cycles == "cyclic")
                self.assertEqual(parts(graph) == 1, connection == "connected")

    def test_together_they_cover_every_kind(self):
        words = {word for kind in ALL_KINDS for word in kind.split(", ")}
        self.assertEqual(words, {"directed", "undirected", "cyclic", "acyclic",
                                 "connected", "disconnected"})


class TestNamespace(unittest.TestCase):
    """
    `graph_explorer` is shared by every component, so no component may own it: it is a
    PEP 420 namespace package, with no `__init__.py` of its own.
    """

    def test_graph_explorer_is_a_namespace_package(self):
        import graph_explorer

        self.assertIsNone(graph_explorer.__file__)
        self.assertEqual(type(graph_explorer.__path__).__name__, "_NamespacePath")


if __name__ == "__main__":
    unittest.main()
