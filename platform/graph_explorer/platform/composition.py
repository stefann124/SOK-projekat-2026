from typing import Any, Dict, List, Optional

from injector import Module, inject, singleton

from graph_explorer.api.model import Graph
from graph_explorer.api.services import DataSourcePlugin, VisualizerPlugin

from .use_cases import GraphQuery, PluginService, Workspace, WorkspaceService


class PlatformModule(Module):
    """
    Says how the platform is put together: which of its services exist once and are
    shared by everything an injector built from this module gives out.

    This is the one place that decides it. The services themselves are plain classes
    that know nothing about how many of them there are, so a test that builds its own
    injector gets its own, clean platform.

    Both services are shared for the same reason: they hold state the whole application
    reads. `PluginService` is the registry filled once at start, and `WorkspaceService`
    holds the graphs that are open.

    Nothing here mentions a web framework, so the same module assembles the platform
    under Django, under Flask, or in a plain script.
    """

    def configure(self, binder):
        binder.bind(PluginService, scope=singleton)
        binder.bind(WorkspaceService, scope=singleton)


class GraphExplorer(object):
    """
    The assembled platform: everything the application does to the workspace being
    worked in, behind one object. A web framework is handed this and nothing else.

    The services arrive through the constructor instead of being created or looked up
    here, so whoever builds the injector decides which ones this object works with.

    The facade is deliberately thin: it holds no state of its own and reimplements
    nothing. What it adds is the phrase every caller would otherwise repeat, *against
    the active workspace*.
    """

    @inject
    def __init__(self, plugins: PluginService, workspaces: WorkspaceService):
        self.__plugins = plugins
        self.__workspaces = workspaces

    @property
    def plugins(self) -> PluginService:
        """
        Retrieves the registry of the plugins installed in the environment.

        :return: The plugin registry.
        :rtype: PluginService
        """
        return self.__plugins

    @property
    def workspaces(self) -> WorkspaceService:
        """
        Retrieves the open workspaces.

        :return: The workspace registry.
        :rtype: WorkspaceService
        """
        return self.__workspaces

    @property
    def active(self) -> Workspace:
        """
        Retrieves the workspace being worked in, the one every operation below acts on.
        Never None, since there is always at least one workspace.

        :return: The active workspace.
        :rtype: Workspace
        """
        return self.__workspaces.active

    @property
    def data_sources(self) -> List[DataSourcePlugin]:
        """
        Retrieves the loaded data source plugins.

        :return: The data source plugins.
        :rtype: List[DataSourcePlugin]
        """
        return self.__plugins.data_sources

    @property
    def visualizers(self) -> List[VisualizerPlugin]:
        """
        Retrieves the loaded visualizer plugins.

        :return: The visualizer plugins.
        :rtype: List[VisualizerPlugin]
        """
        return self.__plugins.visualizers

    def start(self):
        """
        Discovers the installed plugins. Called once, when the application starts, by
        whichever composition root assembled this object.

        :raises RuntimeError: If a plugin cannot be loaded or instantiated.
        :raises TypeError: If a plugin does not implement the abstraction its group requires.
        :raises ValueError: If two plugins of one group share an identifier.
        """
        self.__plugins.load_all()

    def parameters_of(self, identifier: str) -> List[str]:
        """
        Retrieves the parameters the named data source plugin declares, which the user
        is asked for before loading.

        :param identifier: The identifier of the data source plugin.
        :type identifier: str
        :return: The names of the parameters.
        :rtype: List[str]
        :raises KeyError: If no loaded data source plugin has that identifier.
        """
        return self.__plugins.get_data_source(identifier).get_parameters()

    def load(self, identifier: str, parameters: Dict[str, Any]) -> Graph:
        """
        Loads a graph into the active workspace through the named data source plugin,
        with the values the user entered for the parameters it declares.

        :param identifier: The identifier of the data source plugin.
        :type identifier: str
        :param parameters: The values of the parameters, by name.
        :type parameters: Dict[str, Any]
        :return: The loaded graph.
        :rtype: Graph
        :raises KeyError: If no loaded data source plugin has that identifier.
        :raises Exception: Whatever the plugin raises on a source it cannot read.
        """
        plugin = self.__plugins.get_data_source(identifier)
        return self.active.load(plugin, **parameters)

    def apply(self, query: GraphQuery) -> Graph:
        """
        Applies a search or a filter on top of the queries already applied in the active
        workspace (spec 2.1.2).

        :param query: The query to apply.
        :type query: GraphQuery
        :return: The resulting subgraph.
        :rtype: Graph
        :raises QueryError: If the workspace holds no graph, or the query cannot be applied.
        """
        return self.active.apply(query)

    def render(self, identifier: str) -> Optional[str]:
        """
        Draws the current graph of the active workspace with the named visualizer plugin
        and returns the HTML string the plugin produced.

        This is the exchange the specification describes (2.5): the platform hands the
        graph it keeps to a visualizer plugin and receives HTML back, which the web layer
        puts into its template. The graph handed over is the **current** one, what is left
        after the applied searches and filters, so the subgraph is what gets drawn and not
        the graph as it was loaded.

        It lives here and not in a view so that the exchange can be tested with a stub
        plugin and no web framework, and so that a Flask application calls the same
        method instead of repeating it (spec 3.1).

        Whatever the plugin raises is passed on unchanged. How a failure is shown is the
        web layer's decision, and deciding it here would mean swallowing it.

        :param identifier: The identifier of the visualizer plugin.
        :type identifier: str
        :return: The HTML of the drawn graph, or None if the workspace holds no graph.
        :rtype: Optional[str]
        :raises KeyError: If no loaded visualizer plugin has that identifier.
        :raises Exception: Whatever the plugin raises while drawing.
        """
        plugin = self.__plugins.get_visualizer(identifier)
        graph = self.active.graph
        if graph is None:
            return None
        return plugin.visualize(graph)
