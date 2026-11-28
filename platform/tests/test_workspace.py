import unittest
from datetime import date

from graph_explorer.api.model import Graph, Node
from graph_explorer.api.services import DataSourcePlugin
from graph_explorer.platform.use_cases import (
    Filter, QueryError, Search, Workspace, WorkspaceService,
)

from graphs import edge_pairs, ids, people, roads


class StubDataSource(DataSourcePlugin):
    """
    A data source that builds one of the graphs of `graphs.py`, and remembers how it was
    called. Nothing about the workspace depends on an installed plugin.
    """

    def __init__(self, build=people, identifier="stub"):
        self.build = build
        self.calls = []
        self._identifier = identifier

    def name(self):
        return "Stub"

    def identifier(self):
        return self._identifier

    def get_parameters(self):
        return ["path"]

    def load(self, **kwargs):
        self.calls.append(kwargs)
        return self.build()


class FailingDataSource(StubDataSource):
    def load(self, **kwargs):
        raise ValueError("The file does not exist")


def snapshot(graph: Graph):
    """What a graph holds, so that two states of it can be compared."""
    return (
        {node.id: dict(node.attributes) for node in graph.nodes},
        [(e.source.id, e.target.id, e.directed, dict(e.attributes)) for e in graph.edges],
        graph.directed,
    )


# Three queries over `people()` whose order matters: dropping the middle one gives a
# different result than the full chain, so a test can tell the two apart.
#   G1 everything
#   G2 age > 30                    p1 (34), p3 (41)
#   G3 born > 1985-01-01           p1 (1990)            p3 (1983) is gone
#   G4 height > 1.6                p1 (1.68)
# Without the second query the third and fourth keep p1 and p3 (1.75).
def chain():
    return (Filter.parse("age > 30"), Filter.parse("born > 1985-01-01"), Filter.parse("height > 1.6"))


class TestWorkspaceLoad(unittest.TestCase):

    def test_a_new_workspace_holds_no_graph(self):
        workspace = Workspace(1)
        self.assertIsNone(workspace.graph)
        self.assertIsNone(workspace.loaded_graph)
        self.assertIsNone(workspace.source)
        self.assertEqual(workspace.parameters, {})
        self.assertEqual(workspace.queries, ())

    def test_load_keeps_the_graph_and_remembers_the_source_and_its_parameters(self):
        source = StubDataSource()
        workspace = Workspace(1)

        graph = workspace.load(source, path="people.json")

        self.assertEqual(source.calls, [{"path": "people.json"}])
        self.assertIs(workspace.source, source)
        self.assertEqual(workspace.parameters, {"path": "people.json"})
        self.assertIs(workspace.loaded_graph, graph)
        self.assertIs(workspace.graph, graph)

    def test_the_parameters_cannot_be_changed_from_outside(self):
        workspace = Workspace(1)
        workspace.load(StubDataSource(), path="a")
        workspace.parameters["path"] = "b"
        self.assertEqual(workspace.parameters, {"path": "a"})

    def test_loading_another_source_drops_the_chain_of_the_old_one(self):
        workspace = Workspace(1)
        workspace.load(StubDataSource(people), path="a")
        workspace.apply(Filter.parse("age > 30"))

        graph = workspace.load(StubDataSource(roads), path="b")

        self.assertEqual(workspace.queries, ())
        self.assertIs(workspace.graph, graph)
        self.assertEqual(ids(workspace.graph), {"ns", "bg", "kg", "su"})

    def test_a_source_that_fails_leaves_the_workspace_as_it_was(self):
        workspace = Workspace(1)
        loaded = workspace.load(StubDataSource(), path="a")
        workspace.apply(Filter.parse("age > 30"))
        before = snapshot(workspace.graph)

        with self.assertRaises(ValueError):
            workspace.load(FailingDataSource(), path="missing")

        self.assertIs(workspace.loaded_graph, loaded)
        self.assertEqual(snapshot(workspace.graph), before)
        self.assertEqual(len(workspace.queries), 1)
        self.assertEqual(workspace.parameters, {"path": "a"})

    def test_something_that_is_not_a_data_source_is_refused(self):
        with self.assertRaises(TypeError):
            Workspace(1).load("people.json")

    def test_a_source_that_returns_no_graph_is_refused(self):
        with self.assertRaises(TypeError) as raised:
            Workspace(1).load(StubDataSource(build=lambda: {"nodes": []}, identifier="broken"))
        self.assertIn("broken", str(raised.exception))


class TestWorkspaceChain(unittest.TestCase):

    def setUp(self):
        self.workspace = Workspace(1)
        self.workspace.load(StubDataSource(), path="people.json")

    def test_three_queries_give_g1_g2_g3(self):
        first, second, third = chain()
        g1 = self.workspace.graph
        self.assertEqual(len(g1.nodes), 8)

        g2 = self.workspace.apply(first)
        self.assertEqual(ids(g2), {"p1", "p3"})
        self.assertIs(self.workspace.graph, g2)

        g3 = self.workspace.apply(second)
        self.assertEqual(ids(g3), {"p1"})

        g4 = self.workspace.apply(third)
        self.assertEqual(ids(g4), {"p1"})
        self.assertEqual(self.workspace.queries, (first, second, third))

    def test_each_query_works_on_the_result_of_the_one_before(self):
        # p3 survives the filter, but a search for Marko is run on what it left.
        self.workspace.apply(Filter.parse("age > 30"))
        result = self.workspace.apply(Search("marko"))
        self.assertEqual(ids(result), set())

    def test_a_search_and_a_filter_can_follow_each_other(self):
        self.workspace.apply(Search("Person"))
        self.workspace.apply(Filter.parse("age < 40"))
        self.assertEqual(ids(self.workspace.graph), {"p1", "p2"})
        self.assertEqual(edge_pairs(self.workspace.graph),
                         {("p1", "p2"), ("p2", "p1"), ("p1", "p1")})

    def test_removing_the_second_query_gives_the_first_and_the_third(self):
        first, second, third = chain()
        for query in chain():
            self.workspace.apply(query)
        self.assertEqual(ids(self.workspace.graph), {"p1"})

        result = self.workspace.remove_query(1)

        # What the first and the third give when applied by hand, with no workspace.
        by_hand = third.apply(first.apply(people()))
        self.assertEqual(ids(result), {"p1", "p3"})
        self.assertEqual(snapshot(result), snapshot(by_hand))
        self.assertIs(self.workspace.graph, result)
        self.assertEqual(self.workspace.queries, (first, third))

    def test_removing_the_first_and_the_last_query(self):
        first, second, third = chain()
        for query in chain():
            self.workspace.apply(query)

        self.workspace.remove_query(0)
        self.assertEqual(self.workspace.queries, (second, third))
        self.assertEqual(snapshot(self.workspace.graph),
                         snapshot(third.apply(second.apply(people()))))

        self.workspace.remove_query(1)
        self.assertEqual(self.workspace.queries, (second,))
        self.assertEqual(snapshot(self.workspace.graph), snapshot(second.apply(people())))

    def test_removing_the_only_query_gives_the_loaded_graph_back(self):
        self.workspace.apply(Filter.parse("age > 30"))
        result = self.workspace.remove_query(0)
        self.assertIs(result, self.workspace.loaded_graph)
        self.assertEqual(self.workspace.queries, ())

    def test_the_same_query_may_be_in_the_chain_twice(self):
        query = Filter.parse("age > 30")
        self.workspace.apply(query)
        self.workspace.apply(query)
        self.workspace.remove_query(0)
        self.assertEqual(self.workspace.queries, (query,))
        self.assertEqual(ids(self.workspace.graph), {"p1", "p3"})

    def test_a_position_outside_the_chain_is_refused(self):
        self.workspace.apply(Filter.parse("age > 30"))
        for index in (-1, 1, 5):
            with self.subTest(index=index):
                with self.assertRaises(IndexError):
                    self.workspace.remove_query(index)
        self.assertEqual(len(self.workspace.queries), 1)

    def test_a_query_that_fails_leaves_the_workspace_as_it_was(self):
        self.workspace.apply(Filter.parse("age > 30"))
        graph, queries = self.workspace.graph, self.workspace.queries

        with self.assertRaises(QueryError) as raised:
            self.workspace.apply(Filter.parse("age > abc"))

        self.assertIn("int", str(raised.exception))
        self.assertIs(self.workspace.graph, graph)
        self.assertEqual(self.workspace.queries, queries)

    def test_a_remaining_query_still_applies_without_the_removed_one(self):
        # Every query was applied to the loaded graph when it was added, so removing the
        # one before it cannot turn it into an error. `x` is a number on one node and a
        # date on the other: after `kind == date` the filter `x > 0` keeps nothing, and
        # without it the number passes.
        workspace = Workspace(2)
        graph = workspace.start_graph()
        graph.add_node(Node("a", {"kind": "number", "x": 1}))
        graph.add_node(Node("b", {"kind": "date", "x": date(2020, 1, 1)}))
        workspace.apply(Filter.parse("kind == date"))
        last = workspace.apply(Filter.parse("x > 0"))
        self.assertEqual(ids(last), set())

        self.assertEqual(ids(workspace.remove_query(0)), {"a"})
        self.assertEqual([str(query) for query in workspace.queries], ["x > 0"])

    def test_the_chain_cannot_be_changed_from_outside(self):
        self.assertIsInstance(self.workspace.queries, tuple)

    def test_something_that_is_not_a_query_is_refused(self):
        with self.assertRaises(TypeError):
            self.workspace.apply("age > 30")

    def test_a_workspace_without_a_graph_refuses_a_query(self):
        with self.assertRaises(QueryError) as raised:
            Workspace(1).apply(Search("Ana"))
        self.assertIn("Load", str(raised.exception))

    def test_applying_queries_does_not_change_the_loaded_graph(self):
        before = snapshot(self.workspace.loaded_graph)
        for query in chain():
            self.workspace.apply(query)
        self.workspace.remove_query(1)
        self.assertEqual(snapshot(self.workspace.loaded_graph), before)


class TestWorkspaceReset(unittest.TestCase):

    def setUp(self):
        self.workspace = Workspace(1)
        self.loaded = self.workspace.load(StubDataSource(), path="people.json")
        self.before = snapshot(self.loaded)
        for query in chain():
            self.workspace.apply(query)

    def test_reset_returns_the_loaded_graph_unchanged(self):
        result = self.workspace.reset()

        self.assertIs(result, self.loaded)
        self.assertIs(self.workspace.graph, self.loaded)
        self.assertEqual(snapshot(result), self.before)
        self.assertEqual(self.workspace.queries, ())

    def test_reset_keeps_the_source(self):
        self.workspace.reset()
        self.assertEqual(self.workspace.parameters, {"path": "people.json"})
        self.assertIsNotNone(self.workspace.source)

    def test_queries_can_be_applied_again_after_a_reset(self):
        self.workspace.reset()
        self.workspace.apply(Filter.parse("age > 30"))
        self.assertEqual(ids(self.workspace.graph), {"p1", "p3"})

    def test_reset_of_a_workspace_without_a_graph_gives_none(self):
        self.assertIsNone(Workspace(2).reset())

    def test_clear_drops_the_graph_as_well(self):
        self.workspace.clear()

        self.assertIsNone(self.workspace.graph)
        self.assertIsNone(self.workspace.loaded_graph)
        self.assertIsNone(self.workspace.source)
        self.assertEqual(self.workspace.parameters, {})
        self.assertEqual(self.workspace.queries, ())


class TestStartGraph(unittest.TestCase):

    def test_it_starts_an_empty_directed_graph_without_a_data_source(self):
        workspace = Workspace(1)
        graph = workspace.start_graph()

        self.assertEqual((graph.nodes, graph.edges, graph.directed), ([], [], True))
        self.assertIs(workspace.graph, graph)
        self.assertIs(workspace.loaded_graph, graph)
        self.assertIsNone(workspace.source)

    def test_the_graph_may_be_undirected(self):
        self.assertFalse(Workspace(1).start_graph(directed=False).directed)

    def test_a_graph_built_by_hand_can_be_queried(self):
        workspace = Workspace(1)
        graph = workspace.start_graph()
        graph.add_node(Node("a", {"age": 20}))
        graph.add_node(Node("b", {"age": 40}))

        workspace.apply(Filter.parse("age > 30"))

        self.assertEqual(ids(workspace.graph), {"b"})
        self.assertEqual(ids(workspace.reset()), {"a", "b"})

    def test_it_replaces_what_the_workspace_held(self):
        workspace = Workspace(1)
        workspace.load(StubDataSource(), path="people.json")
        workspace.apply(Filter.parse("age > 30"))

        graph = workspace.start_graph()

        self.assertIs(workspace.graph, graph)
        self.assertEqual(workspace.queries, ())
        self.assertIsNone(workspace.source)
        self.assertEqual(workspace.parameters, {})


class TestWorkspacesAreIndependent(unittest.TestCase):

    def test_two_workspaces_keep_separate_graphs_and_chains(self):
        service = WorkspaceService()
        first = service.active
        second = service.create()
        first.load(StubDataSource(people), path="people.json")
        second.load(StubDataSource(roads), path="roads.json")

        first.apply(Filter.parse("age > 30"))
        second.apply(Filter.parse("postal_code > 20000"))
        second.apply(Search("Novi"))

        self.assertEqual(ids(first.graph), {"p1", "p3"})
        self.assertEqual(ids(second.graph), {"ns"})
        self.assertEqual(len(first.queries), 1)
        self.assertEqual(len(second.queries), 2)
        self.assertEqual(len(first.loaded_graph.nodes), 8)
        self.assertEqual(len(second.loaded_graph.nodes), 4)

    def test_resetting_one_does_not_touch_the_other(self):
        first, second = Workspace(1), Workspace(2)
        first.load(StubDataSource(), path="a")
        second.load(StubDataSource(), path="a")
        first.apply(Filter.parse("age > 30"))
        second.apply(Filter.parse("age > 30"))

        first.reset()

        self.assertEqual(ids(first.graph), set(ids(first.loaded_graph)))
        self.assertEqual(ids(second.graph), {"p1", "p3"})
        self.assertEqual(len(second.queries), 1)

    def test_a_source_that_loads_twice_gives_each_workspace_its_own_graph(self):
        source = StubDataSource()
        first, second = Workspace(1), Workspace(2)
        first.load(source, path="a")
        second.load(source, path="a")
        self.assertIsNot(first.loaded_graph, second.loaded_graph)


class TestWorkspaceService(unittest.TestCase):

    def setUp(self):
        self.service = WorkspaceService()

    def test_there_is_always_one_active_workspace(self):
        self.assertEqual(len(self.service.workspaces), 1)
        self.assertIs(self.service.active, self.service.workspaces[0])
        self.assertIsNone(self.service.active.graph)

    def test_create_opens_a_workspace_and_makes_it_active(self):
        first = self.service.active
        second = self.service.create()

        self.assertIsNot(second, first)
        self.assertEqual(self.service.workspaces, [first, second])
        self.assertIs(self.service.active, second)
        self.assertEqual({first.id, second.id}, {1, 2})

    def test_get_finds_a_workspace_without_making_it_active(self):
        first = self.service.active
        second = self.service.create()
        self.assertIs(self.service.get(first.id), first)
        self.assertIs(self.service.active, second)

    def test_switch_makes_a_workspace_active(self):
        first = self.service.active
        self.service.create()
        self.assertIs(self.service.switch(first.id), first)
        self.assertIs(self.service.active, first)

    def test_an_unknown_identifier_names_the_open_ones(self):
        self.service.create()
        for call in (self.service.get, self.service.switch, self.service.close):
            with self.subTest(call=call.__name__):
                with self.assertRaises(KeyError) as raised:
                    call(99)
                self.assertIn("99", str(raised.exception))
                self.assertIn("1, 2", str(raised.exception))

    def test_closing_another_workspace_keeps_the_active_one(self):
        first = self.service.active
        second = self.service.create()
        self.service.close(first.id)
        self.assertEqual(self.service.workspaces, [second])
        self.assertIs(self.service.active, second)

    def test_closing_the_active_workspace_activates_the_one_that_took_its_place(self):
        first = self.service.active
        second = self.service.create()
        third = self.service.create()

        self.service.switch(second.id)
        self.assertIs(self.service.close(second.id), third)
        self.assertEqual(self.service.workspaces, [first, third])

        self.assertIs(self.service.close(third.id), first)   # it was the last, so the one before
        self.assertIs(self.service.active, first)

    def test_closing_the_last_workspace_leaves_a_new_empty_one(self):
        old = self.service.active
        old.load(StubDataSource(), path="a")

        new = self.service.close(old.id)

        self.assertEqual(self.service.workspaces, [new])
        self.assertIs(self.service.active, new)
        self.assertIsNot(new, old)
        self.assertIsNone(new.graph)
        self.assertEqual(new.queries, ())

    def test_an_identifier_is_not_used_again(self):
        first = self.service.active
        self.service.close(first.id)       # leaves a new one, with the next identifier
        second = self.service.create()
        self.assertEqual(len({first.id, self.service.workspaces[0].id, second.id}), 3)
        with self.assertRaises(KeyError):
            self.service.get(first.id)

    def test_every_service_has_its_own_workspaces(self):
        other = WorkspaceService()
        self.service.active.load(StubDataSource(), path="a")
        self.assertIsNone(other.active.graph)


if __name__ == "__main__":
    unittest.main()
