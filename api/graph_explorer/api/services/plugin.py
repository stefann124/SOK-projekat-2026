from abc import ABC, abstractmethod
from typing import List

from graph_explorer.api.model import Graph


class Plugin(ABC):
    """
    What every plugin has, whatever its kind: a name for people and an identifier for
    the platform.

    The platform never imports a plugin. It finds the installed ones through their
    `entry_points` and picks one by its `identifier()`, so the identifier has to be
    unique among the plugins of the same kind. `name()` is only shown to the user.
    """

    @abstractmethod
    def name(self) -> str:
        """
        Retrieves the human-readable name of the plugin, shown to the user.

        :return: The name of the plugin.
        :rtype: str
        """
        pass

    @abstractmethod
    def identifier(self) -> str:
        """
        Retrieves the identifier by which the platform picks the plugin. It is unique
        among the plugins of the same kind.

        :return: The unique identifier of the plugin.
        :rtype: str
        """
        pass


class DataSourcePlugin(Plugin):
    """
    An abstraction representing a plugin that parses a specific data source
    and builds a graph (data model) from it.
    """

    @abstractmethod
    def get_parameters(self) -> List[str]:
        """
        Retrieves the names of the mandatory input parameters the plugin
        requires (e.g. a file path, an API url/key). The platform uses these
        to prompt the user when the plugin is selected.

        :return: The list of required parameter names.
        :rtype: List[str]
        """
        pass

    @abstractmethod
    def load(self, **kwargs) -> Graph:
        """
        Parses the data source and returns it as a `Graph` object. Must
        support arbitrary documents of the given format and cyclic graphs.

        :param kwargs: The input parameters declared by `get_parameters`,
            by name, with the values the user entered.
        :type kwargs: dict
        :return: The graph built from the data source.
        :rtype: Graph
        """
        pass


class VisualizerPlugin(Plugin):
    """
    An abstraction representing a plugin that renders a graph as an HTML
    string, which the platform embeds into a web page.

    The plugin returns markup only. All static content (CSS, JavaScript,
    templates of the page) belongs to the platform.
    """

    @abstractmethod
    def visualize(self, graph: Graph, **kwargs) -> str:
        """
        Generates an HTML string representation of the given graph.

        :param graph: The graph to visualize, the current one after the
            applied searches and filters.
        :type graph: Graph
        :param kwargs: Optional rendering parameters.
        :type kwargs: dict
        :return: An HTML string representing the graph.
        :rtype: str
        """
        pass
