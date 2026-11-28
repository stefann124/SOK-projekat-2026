"""
Stub plugins for the tests of how the platform and the plugins talk to each other
(spec 3.6), and the platform assembled around them.

A stub is a plugin that does the least a plugin can and records what the platform did
to it, so a test can say what crossed the boundary: which parameters `load` was given,
which graph `visualize` was handed. Nothing here depends on an installed plugin, and a
real one that is installed is never found: the platform is assembled with entry points
that lead to the classes below, not to what the environment holds.

The first group are the stubs a test is written against, one of each kind of plugin.
The second are plugins that misbehave in one particular way, for the tests of what the
platform does when a plugin does.
"""
from importlib.metadata import EntryPoint
from typing import Any, Callable, Dict, Iterable, List, Type
from unittest.mock import patch

from injector import Injector

from graph_explorer.api.model import Edge, Graph, Node
from graph_explorer.api.services import DataSourcePlugin, Plugin, VisualizerPlugin
from graph_explorer.platform.composition import GraphExplorer, PlatformModule
from graph_explorer.platform.use_cases import DATASOURCE_GROUP, VISUALIZER_GROUP

#: The name the platform looks entry points up by, where `PluginService` imported it.
ENTRY_POINTS = "graph_explorer.platform.use_cases.plugin_recognition.entry_points"


def stub_graph() -> Graph:
    """
    The graph the stub data source returns, small enough to read at a glance.

    ::

        s1 Alpha  rank 1  ->  s2 Beta  rank 2  ->  s3 Gamma  rank 3

    It is directed and acyclic. `rank > 1` leaves s2 and s3 and the edge between them,
    a search for `gamma` leaves s3 alone.

    :return: A new graph; every call builds its own.
    :rtype: Graph
    """
    graph = Graph(directed=True)
    nodes = [Node("s1", {"name": "Alpha", "rank": 1}),
             Node("s2", {"name": "Beta", "rank": 2}),
             Node("s3", {"name": "Gamma", "rank": 3})]
    for node in nodes:
        graph.add_node(node)
    graph.add_edge(Edge(nodes[0], nodes[1], directed=True))
    graph.add_edge(Edge(nodes[1], nodes[2], directed=True))
    return graph


def stub_html(*node_ids: str) -> str:
    """
    What the stub visualizer returns for a graph with the given nodes, so a test can state
    what it expects to be drawn without repeating the format.

    :param node_ids: The ids of the nodes of the graph that was drawn, in any order.
    :type node_ids: str
    :return: The HTML string.
    :rtype: str
    """
    return '<div class="stub-graph">' + " ".join(sorted(node_ids)) + "</div>"


# --- The stubs a test is written against ---------------------------------------------------


class StubDataSource(DataSourcePlugin):
    """
    A data source that returns `stub_graph()` whatever it is given, and remembers what it
    was given and what it returned.

    :ivar calls: The parameters of every call to `load`, in order.
    :ivar graphs: The graph every call returned, in order.
    """

    IDENTIFIER = "stub_datasource"
    PARAMETERS = ["path", "encoding"]

    def __init__(self):
        self.calls: List[Dict[str, Any]] = []
        self.graphs: List[Graph] = []

    def name(self) -> str:
        return "Stub data source"

    def identifier(self) -> str:
        return self.IDENTIFIER

    def get_parameters(self) -> List[str]:
        return list(self.PARAMETERS)

    def load(self, **kwargs) -> Graph:
        self.calls.append(dict(kwargs))
        graph = stub_graph()
        self.graphs.append(graph)
        return graph


class StubVisualizer(VisualizerPlugin):
    """
    A visualizer that answers with `stub_html` of the nodes it was handed, and remembers
    the graph it was handed.

    :ivar graphs: The graph of every call to `visualize`, in order. They are the objects
        the platform passed, not copies, so a test can tell which graph it was.
    """

    IDENTIFIER = "stub_visualizer"

    def __init__(self):
        self.graphs: List[Graph] = []

    def name(self) -> str:
        return "Stub visualizer"

    def identifier(self) -> str:
        return self.IDENTIFIER

    def visualize(self, graph: Graph, **kwargs) -> str:
        self.graphs.append(graph)
        return stub_html(*(node.id for node in graph.nodes))


class OtherStubDataSource(StubDataSource):
    """A second well-behaved data source, so that a test can tell which one was chosen."""

    IDENTIFIER = "other_datasource"


class OtherStubVisualizer(StubVisualizer):
    """A second well-behaved visualizer, which draws something else than the first."""

    IDENTIFIER = "other_visualizer"

    def visualize(self, graph: Graph, **kwargs) -> str:
        self.graphs.append(graph)
        return "<other/>"


# --- Plugins that misbehave ----------------------------------------------------------------


class SameIdentifierDataSource(StubDataSource):
    """Shares the identifier of `StubDataSource`, which the platform cannot allow."""


class SameIdentifierVisualizer(StubVisualizer):
    """Shares the identifier of `StubVisualizer`, which the platform cannot allow."""


class SharedIdentifierVisualizer(StubVisualizer):
    """
    Has the identifier of `StubDataSource`. That is allowed: an identifier has to be unique
    among plugins of one kind only.
    """

    IDENTIFIER = StubDataSource.IDENTIFIER


class FailingDataSource(StubDataSource):
    """A data source that cannot read its source. It raises `error`, the same object each time."""

    IDENTIFIER = "failing_datasource"
    error = ValueError("The file does not exist")

    def load(self, **kwargs) -> Graph:
        self.calls.append(dict(kwargs))
        raise self.error


class FailingVisualizer(StubVisualizer):
    """A visualizer that cannot draw. It raises `error`, the same object each time."""

    IDENTIFIER = "failing_visualizer"
    error = RuntimeError("The graph cannot be drawn")

    def visualize(self, graph: Graph, **kwargs) -> str:
        self.graphs.append(graph)
        raise self.error


class NoGraphDataSource(StubDataSource):
    """A data source that breaks its contract and returns something that is not a graph."""

    IDENTIFIER = "no_graph_datasource"

    def load(self, **kwargs):
        self.calls.append(dict(kwargs))
        return {"nodes": [], "edges": []}


class BrokenConstructor(StubDataSource):
    """A plugin that cannot even be created."""

    IDENTIFIER = "broken_constructor"

    def __init__(self):
        raise OSError("The configuration is missing")


class IncompleteDataSource(DataSourcePlugin):
    """A data source that leaves out `load`, so it cannot be instantiated."""

    def name(self) -> str:
        return "Incomplete"

    def identifier(self) -> str:
        return "incomplete_datasource"

    def get_parameters(self) -> List[str]:
        return []


class NotAPlugin(object):
    """
    Has every method of a data source, but does not implement the abstraction, so the
    platform has no reason to take it for one.
    """

    def name(self) -> str:
        return "Not a plugin"

    def identifier(self) -> str:
        return "not_a_plugin"

    def get_parameters(self) -> List[str]:
        return []

    def load(self, **kwargs) -> Graph:
        return stub_graph()


# --- The platform around them --------------------------------------------------------------


def _entry_point(plugin_class: Type, group: str) -> EntryPoint:
    # Named after the class, which is what the platform names a plugin by in its messages.
    # The value leads to the class, so `load()` does what it does for an installed plugin.
    return EntryPoint(name=plugin_class.__name__,
                      value=f"{plugin_class.__module__}:{plugin_class.__qualname__}",
                      group=group)


def stub_entry_points(data_sources: Iterable[Type[Plugin]] = (),
                      visualizers: Iterable[Type[Plugin]] = ()) -> Callable[..., List[EntryPoint]]:
    """
    Builds what stands in for `importlib.metadata.entry_points`: entry points that lead
    to the given classes, and to nothing else that is installed.

    :param data_sources: The classes to register under the data source group.
    :type data_sources: Iterable[Type[Plugin]]
    :param visualizers: The classes to register under the visualizer group.
    :type visualizers: Iterable[Type[Plugin]]
    :return: A function that takes `group=` and returns the entry points of that group.
    :rtype: Callable[..., List[EntryPoint]]
    """
    registered = {
        DATASOURCE_GROUP: [_entry_point(c, DATASOURCE_GROUP) for c in data_sources],
        VISUALIZER_GROUP: [_entry_point(c, VISUALIZER_GROUP) for c in visualizers],
    }

    def entry_points(*, group: str) -> List[EntryPoint]:
        return registered.get(group, [])

    return entry_points


def patched_entry_points(data_sources: Iterable[Type[Plugin]] = (),
                         visualizers: Iterable[Type[Plugin]] = ()):
    """
    A context manager inside which the platform finds the given classes as the installed
    plugins. Plugins are looked up when `GraphExplorer.start` runs, so that is what has to
    be called inside it.

    :param data_sources: The classes to register under the data source group.
    :type data_sources: Iterable[Type[Plugin]]
    :param visualizers: The classes to register under the visualizer group.
    :type visualizers: Iterable[Type[Plugin]]
    :return: The context manager.
    """
    return patch(ENTRY_POINTS, stub_entry_points(data_sources, visualizers))


def assemble(data_sources: Iterable[Type[Plugin]] = (),
             visualizers: Iterable[Type[Plugin]] = ()) -> GraphExplorer:
    """
    Assembles the platform the way the application does, from `PlatformModule`, and
    starts it with the given classes as its plugins. Every call gives a platform of its
    own, which shares nothing with the others.

    :param data_sources: The classes to register under the data source group.
    :type data_sources: Iterable[Type[Plugin]]
    :param visualizers: The classes to register under the visualizer group.
    :type visualizers: Iterable[Type[Plugin]]
    :return: The started platform.
    :rtype: GraphExplorer
    :raises Exception: Whatever `GraphExplorer.start` raises for a plugin it refuses.
    """
    explorer = Injector([PlatformModule()]).get(GraphExplorer)
    with patched_entry_points(data_sources, visualizers):
        explorer.start()
    return explorer
