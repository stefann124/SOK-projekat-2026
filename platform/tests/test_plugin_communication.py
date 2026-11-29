import unittest

from injector import Injector

from graph_explorer.platform.composition import GraphExplorer, PlatformModule
from graph_explorer.platform.use_cases import Filter, Search

from graphs import edge_pairs, ids
from plugin_stubs import (
    BrokenConstructor, FailingDataSource, FailingVisualizer, IncompleteDataSource,
    NoGraphDataSource, NotAPlugin, OtherStubDataSource, OtherStubVisualizer,
    SameIdentifierDataSource, SameIdentifierVisualizer, SharedIdentifierVisualizer,
    StubDataSource, StubVisualizer, assemble, patched_entry_points, stub_html,
)

SOURCE = StubDataSource.IDENTIFIER
VISUALIZER = StubVisualizer.IDENTIFIER


def with_stubs() -> GraphExplorer:
    """A started platform whose plugins are one stub data source and one stub visualizer."""
    return assemble(data_sources=[StubDataSource], visualizers=[StubVisualizer])


def entered(explorer: GraphExplorer, identifier: str = SOURCE) -> dict:
    """What a user would type for the parameters the named data source declares."""
    return {name: f"entered-{name}" for name in explorer.parameters_of(identifier)}


class TestLoading(unittest.TestCase):
    """
    A data source is asked for the parameters it needs, is given the values the user
    entered, and the graph it returns is what the active workspace keeps.
    """

    def setUp(self):
        self.explorer = with_stubs()
        self.source = self.explorer.plugins.get_data_source(SOURCE)

    def test_the_platform_asks_the_data_source_which_parameters_it_needs(self):
        self.assertEqual(self.explorer.parameters_of(SOURCE), ["path", "encoding"])

    def test_the_values_the_user_entered_reach_load_by_name(self):
        values = entered(self.explorer)

        self.explorer.load(SOURCE, values)

        self.assertEqual(self.source.calls, [{"path": "entered-path", "encoding": "entered-encoding"}])

    def test_the_graph_load_returns_is_what_the_active_workspace_keeps(self):
        values = entered(self.explorer)

        graph = self.explorer.load(SOURCE, values)

        self.assertIs(graph, self.source.graphs[0])
        self.assertIs(self.explorer.active.graph, graph)
        self.assertIs(self.explorer.active.loaded_graph, graph)
        self.assertEqual(ids(graph), {"s1", "s2", "s3"})
        self.assertEqual(edge_pairs(graph), {("s1", "s2"), ("s2", "s3")})

    def test_the_workspace_remembers_which_data_source_and_with_what(self):
        values = entered(self.explorer)

        self.explorer.load(SOURCE, values)

        self.assertIs(self.explorer.active.source, self.source)
        self.assertEqual(self.explorer.active.parameters, values)

    def test_it_is_the_active_workspace_that_keeps_the_graph(self):
        first = self.explorer.active
        second = self.explorer.workspaces.create()

        self.explorer.load(SOURCE, entered(self.explorer))

        self.assertIsNotNone(second.graph)
        self.assertIsNone(first.graph)

        self.explorer.workspaces.switch(first.id)
        self.explorer.load(SOURCE, entered(self.explorer))

        self.assertIsNot(first.graph, second.graph)
        self.assertEqual(len(self.source.calls), 2)

    def test_loading_again_replaces_the_graph_with_the_one_the_plugin_returns_now(self):
        first = self.explorer.load(SOURCE, entered(self.explorer))
        second = self.explorer.load(SOURCE, entered(self.explorer))

        self.assertIsNot(first, second)
        self.assertIs(self.explorer.active.graph, second)
        self.assertEqual(len(self.source.calls), 2)

    def test_drawing_does_not_ask_the_data_source_again(self):
        self.explorer.load(SOURCE, entered(self.explorer))
        self.explorer.render(VISUALIZER)
        self.explorer.render(VISUALIZER)

        self.assertEqual(len(self.source.calls), 1)


class TestVisualizing(unittest.TestCase):
    """
    The platform hands a visualizer the graph it keeps, which is the one left by the
    searches and filters applied so far, and puts what comes back into the page.
    """

    def setUp(self):
        self.explorer = with_stubs()
        self.visualizer = self.explorer.plugins.get_visualizer(VISUALIZER)
        self.explorer.load(SOURCE, entered(self.explorer))

    def test_the_visualizer_is_handed_the_current_graph(self):
        html = self.explorer.render(VISUALIZER)

        self.assertEqual(len(self.visualizer.graphs), 1)
        self.assertIs(self.visualizer.graphs[0], self.explorer.active.graph)
        self.assertEqual(html, stub_html("s1", "s2", "s3"))

    def test_after_a_query_it_is_handed_the_subgraph_and_not_the_loaded_graph(self):
        self.explorer.apply(Filter.parse("rank > 1"))

        html = self.explorer.render(VISUALIZER)

        handed = self.visualizer.graphs[-1]
        self.assertIs(handed, self.explorer.active.graph)
        self.assertIsNot(handed, self.explorer.active.loaded_graph)
        self.assertEqual(ids(handed), {"s2", "s3"})
        self.assertEqual(edge_pairs(handed), {("s2", "s3")})
        self.assertEqual(html, stub_html("s2", "s3"))

    def test_each_query_narrows_what_the_next_drawing_is_handed(self):
        self.explorer.render(VISUALIZER)
        self.explorer.apply(Filter.parse("rank > 1"))
        self.explorer.render(VISUALIZER)
        self.explorer.apply(Search("gamma"))
        self.explorer.render(VISUALIZER)

        self.assertEqual([ids(graph) for graph in self.visualizer.graphs],
                         [{"s1", "s2", "s3"}, {"s2", "s3"}, {"s3"}])

    def test_after_a_query_is_removed_it_is_handed_the_wider_graph_again(self):
        self.explorer.apply(Filter.parse("rank > 1"))
        self.explorer.apply(Search("gamma"))

        self.explorer.active.remove_query(1)
        html = self.explorer.render(VISUALIZER)

        self.assertEqual(ids(self.visualizer.graphs[-1]), {"s2", "s3"})
        self.assertEqual(html, stub_html("s2", "s3"))

    def test_the_graph_handed_over_is_the_one_of_the_active_workspace(self):
        first = self.explorer.active
        self.explorer.workspaces.create()

        # The new workspace holds no graph, so there is nothing to hand over.
        self.assertIsNone(self.explorer.render(VISUALIZER))
        self.assertEqual(self.visualizer.graphs, [])

        self.explorer.workspaces.switch(first.id)
        self.explorer.render(VISUALIZER)
        self.assertIs(self.visualizer.graphs[0], first.graph)

    def test_a_workspace_without_a_graph_draws_nothing(self):
        explorer = with_stubs()
        visualizer = explorer.plugins.get_visualizer(VISUALIZER)

        self.assertIsNone(explorer.render(VISUALIZER))
        self.assertEqual(visualizer.graphs, [])


class TestFindingPlugins(unittest.TestCase):
    """The platform picks a plugin by its identifier, and says so when there is none."""

    def setUp(self):
        self.explorer = assemble(data_sources=[StubDataSource, OtherStubDataSource],
                                 visualizers=[StubVisualizer, OtherStubVisualizer])

    def test_exactly_the_registered_plugins_are_found_whatever_else_is_installed(self):
        self.assertEqual([p.identifier() for p in self.explorer.data_sources],
                         ["stub_datasource", "other_datasource"])
        self.assertEqual([p.identifier() for p in self.explorer.visualizers],
                         ["stub_visualizer", "other_visualizer"])

    def test_a_plugin_is_found_by_its_identifier(self):
        self.assertIsInstance(self.explorer.plugins.get_data_source("other_datasource"),
                              OtherStubDataSource)
        self.assertIsInstance(self.explorer.plugins.get_data_source("stub_datasource"),
                              StubDataSource)
        self.assertIsInstance(self.explorer.plugins.get_visualizer("other_visualizer"),
                              OtherStubVisualizer)

    def test_loading_uses_the_data_source_that_was_named(self):
        chosen = self.explorer.plugins.get_data_source("other_datasource")
        left_alone = self.explorer.plugins.get_data_source("stub_datasource")

        self.explorer.load("other_datasource", entered(self.explorer, "other_datasource"))

        self.assertEqual(len(chosen.calls), 1)
        self.assertEqual(left_alone.calls, [])
        self.assertIs(self.explorer.active.source, chosen)

    def test_drawing_uses_the_visualizer_that_was_named(self):
        self.explorer.load("stub_datasource", entered(self.explorer))
        left_alone = self.explorer.plugins.get_visualizer("stub_visualizer")

        html = self.explorer.render("other_visualizer")

        self.assertEqual(html, "<other/>")
        self.assertEqual(left_alone.graphs, [])

    def test_an_unknown_data_source_is_a_key_error_that_names_what_is_available(self):
        for call in (lambda: self.explorer.plugins.get_data_source("nope"),
                     lambda: self.explorer.parameters_of("nope"),
                     lambda: self.explorer.load("nope", {})):
            with self.assertRaises(KeyError) as raised:
                call()
            self.assertIn("nope", str(raised.exception))
            self.assertIn("stub_datasource, other_datasource", str(raised.exception))

    def test_an_unknown_visualizer_is_a_key_error_that_names_what_is_available(self):
        # Even with no graph to draw: the plugin is asked for first.
        for call in (lambda: self.explorer.plugins.get_visualizer("nope"),
                     lambda: self.explorer.render("nope")):
            with self.assertRaises(KeyError) as raised:
                call()
            self.assertIn("nope", str(raised.exception))
            self.assertIn("stub_visualizer, other_visualizer", str(raised.exception))

    def test_a_failed_lookup_changes_nothing(self):
        graph = self.explorer.load("stub_datasource", entered(self.explorer))
        self.explorer.apply(Filter.parse("rank > 1"))
        current, queries = self.explorer.active.graph, self.explorer.active.queries

        with self.assertRaises(KeyError):
            self.explorer.load("nope", {})

        self.assertIs(self.explorer.active.loaded_graph, graph)
        self.assertIs(self.explorer.active.graph, current)
        self.assertEqual(self.explorer.active.queries, queries)

    def test_a_plugin_is_looked_up_among_those_of_its_own_kind(self):
        with self.assertRaises(KeyError):
            self.explorer.plugins.get_visualizer("stub_datasource")
        with self.assertRaises(KeyError):
            self.explorer.plugins.get_data_source("stub_visualizer")

    def test_one_identifier_may_belong_to_a_data_source_and_to_a_visualizer(self):
        explorer = assemble(data_sources=[StubDataSource], visualizers=[SharedIdentifierVisualizer])

        self.assertIsInstance(explorer.plugins.get_data_source("stub_datasource"), StubDataSource)
        self.assertIsInstance(explorer.plugins.get_visualizer("stub_datasource"),
                              SharedIdentifierVisualizer)

    def test_before_the_platform_starts_there_is_nothing_to_find(self):
        explorer = Injector([PlatformModule()]).get(GraphExplorer)

        self.assertEqual(explorer.data_sources, [])
        with self.assertRaises(KeyError) as raised:
            explorer.load("stub_datasource", {})
        self.assertIn("Available: none", str(raised.exception))

    def test_no_plugins_at_all_is_not_an_error(self):
        explorer = assemble()

        self.assertEqual(explorer.data_sources, [])
        self.assertEqual(explorer.visualizers, [])


class TestRefusingPlugins(unittest.TestCase):
    """The platform does not take on a plugin it cannot work with, and says which one."""

    def test_a_visualizer_registered_as_a_data_source_is_refused(self):
        with self.assertRaises(TypeError) as raised:
            assemble(data_sources=[StubVisualizer])

        self.assertIn("StubVisualizer", str(raised.exception))
        self.assertIn("DataSourcePlugin", str(raised.exception))

    def test_a_data_source_registered_as_a_visualizer_is_refused(self):
        with self.assertRaises(TypeError) as raised:
            assemble(visualizers=[StubDataSource])

        self.assertIn("StubDataSource", str(raised.exception))
        self.assertIn("VisualizerPlugin", str(raised.exception))

    def test_an_object_that_only_looks_like_a_plugin_is_refused(self):
        with self.assertRaises(TypeError) as raised:
            assemble(data_sources=[NotAPlugin])

        self.assertIn("NotAPlugin", str(raised.exception))
        self.assertIn("DataSourcePlugin", str(raised.exception))

    def test_a_class_that_leaves_out_an_abstract_method_is_refused_by_name(self):
        with self.assertRaises(RuntimeError) as raised:
            assemble(data_sources=[IncompleteDataSource])

        self.assertIn("IncompleteDataSource", str(raised.exception))
        self.assertIn("could not be loaded", str(raised.exception))
        self.assertIsInstance(raised.exception.__cause__, TypeError)

    def test_two_data_sources_with_one_identifier_are_refused(self):
        with self.assertRaises(ValueError) as raised:
            assemble(data_sources=[StubDataSource, SameIdentifierDataSource])

        message = str(raised.exception)
        for name in ("StubDataSource", "SameIdentifierDataSource", "stub_datasource"):
            self.assertIn(name, message)

    def test_two_visualizers_with_one_identifier_are_refused(self):
        with self.assertRaises(ValueError) as raised:
            assemble(visualizers=[StubVisualizer, SameIdentifierVisualizer])

        message = str(raised.exception)
        for name in ("StubVisualizer", "SameIdentifierVisualizer", "stub_visualizer"):
            self.assertIn(name, message)

    def test_a_refused_group_leaves_nothing_registered_for_it(self):
        explorer = Injector([PlatformModule()]).get(GraphExplorer)

        with patched_entry_points(data_sources=[StubDataSource, SameIdentifierDataSource]):
            with self.assertRaises(ValueError):
                explorer.start()

        self.assertEqual(explorer.data_sources, [])

    def test_a_refused_reload_keeps_the_plugins_that_were_loaded(self):
        explorer = with_stubs()
        loaded = explorer.data_sources[0]

        with patched_entry_points(data_sources=[StubDataSource, SameIdentifierDataSource]):
            with self.assertRaises(ValueError):
                explorer.start()

        self.assertEqual(len(explorer.data_sources), 1)
        self.assertIs(explorer.data_sources[0], loaded)


class TestReportingFailures(unittest.TestCase):
    """What a plugin raises reaches the caller as it is raised, and leaves the workspace as it was."""

    def setUp(self):
        self.explorer = assemble(data_sources=[StubDataSource, FailingDataSource, NoGraphDataSource],
                                 visualizers=[StubVisualizer, FailingVisualizer])
        self.explorer.load(SOURCE, entered(self.explorer))
        self.explorer.apply(Filter.parse("rank > 1"))
        self.loaded = self.explorer.active.loaded_graph
        self.current = self.explorer.active.graph
        self.queries = self.explorer.active.queries

    def assert_workspace_untouched(self):
        self.assertIs(self.explorer.active.loaded_graph, self.loaded)
        self.assertIs(self.explorer.active.graph, self.current)
        self.assertEqual(self.explorer.active.queries, self.queries)
        self.assertIs(self.explorer.active.source, self.explorer.plugins.get_data_source(SOURCE))

    def test_an_exception_of_a_data_source_is_not_swallowed(self):
        with self.assertRaises(ValueError) as raised:
            self.explorer.load("failing_datasource", {"path": "missing.json"})

        self.assertIs(raised.exception, FailingDataSource.error)

    def test_a_data_source_that_fails_leaves_the_workspace_as_it_was(self):
        with self.assertRaises(ValueError):
            self.explorer.load("failing_datasource", {"path": "missing.json"})

        self.assert_workspace_untouched()

    def test_an_exception_of_a_visualizer_is_not_swallowed(self):
        with self.assertRaises(RuntimeError) as raised:
            self.explorer.render("failing_visualizer")

        self.assertIs(raised.exception, FailingVisualizer.error)

    def test_a_visualizer_that_fails_leaves_the_workspace_as_it_was(self):
        with self.assertRaises(RuntimeError):
            self.explorer.render("failing_visualizer")

        self.assert_workspace_untouched()

    def test_a_failing_visualizer_does_not_stop_a_working_one(self):
        with self.assertRaises(RuntimeError):
            self.explorer.render("failing_visualizer")

        self.assertEqual(self.explorer.render(VISUALIZER), stub_html("s2", "s3"))

    def test_a_data_source_that_returns_no_graph_is_reported_by_name(self):
        with self.assertRaises(TypeError) as raised:
            self.explorer.load("no_graph_datasource", {})

        self.assertIn("no_graph_datasource", str(raised.exception))
        self.assert_workspace_untouched()

    def test_a_plugin_that_cannot_be_created_is_named_with_the_reason(self):
        with self.assertRaises(RuntimeError) as raised:
            assemble(data_sources=[BrokenConstructor])

        self.assertIn("BrokenConstructor", str(raised.exception))
        self.assertIn("The configuration is missing", str(raised.exception))
        self.assertIsInstance(raised.exception.__cause__, OSError)


if __name__ == "__main__":
    unittest.main()
