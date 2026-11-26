from importlib.metadata import entry_points
from typing import Dict, List, Tuple, Type

from graph_explorer.api.services import Plugin, DataSourcePlugin, VisualizerPlugin

from .const import DATASOURCE_GROUP, VISUALIZER_GROUP

# Which abstraction a plugin registered under a given group must implement.
GROUP_TYPES: Dict[str, Type[Plugin]] = {
    DATASOURCE_GROUP: DataSourcePlugin,
    VISUALIZER_GROUP: VisualizerPlugin,
}


class PluginService(object):
    """
    Discovers the plugins installed in the environment and keeps the loaded
    instances, grouped by their `entry_points` group.

    The platform never imports a plugin. A plugin registers its class under one of
    the groups in its own `pyproject.toml`, and this service finds it there, so a
    plugin is added or removed with `pip install` / `pip uninstall` alone.

    There is one of these for the whole application — plugins are discovered once,
    when it starts, and every part of the platform reads the same registry — but the
    class does not decide that itself. It is a plain class, and the place where the
    platform is assembled binds it as a singleton. How many instances exist is a
    question of assembly, not a property of the registry, and a class that answered
    it from its own `__new__` could never be handed a second, empty one in a test.

    The registry deliberately lives in the platform rather than in a Django
    `AppConfig`, so that the core stays independent of the web framework and the same
    registry works under Flask as well.
    """

    def __init__(self):
        self.__plugins: Dict[str, List[Plugin]] = {}

    @property
    def plugins(self) -> Dict[str, List[Plugin]]:
        """
        Retrieves all loaded plugins, grouped by their `entry_points` group.

        :return: A mapping of group name to the plugins loaded from it.
        :rtype: Dict[str, List[Plugin]]
        """
        return self.__plugins

    @property
    def data_sources(self) -> List[DataSourcePlugin]:
        """
        Retrieves the loaded data source plugins.

        :return: The data source plugins.
        :rtype: List[DataSourcePlugin]
        """
        return self.__plugins.get(DATASOURCE_GROUP, [])

    @property
    def visualizers(self) -> List[VisualizerPlugin]:
        """
        Retrieves the loaded visualizer plugins.

        :return: The visualizer plugins.
        :rtype: List[VisualizerPlugin]
        """
        return self.__plugins.get(VISUALIZER_GROUP, [])

    def load_plugins(self, group: str) -> List[Plugin]:
        """
        Dynamically discovers and instantiates every plugin registered under
        the given `entry_points` group, replacing what was loaded before for
        that group. If loading fails, what was loaded before stays.

        :param group: The name of the entry point group.
        :type group: str
        :return: The plugins loaded from the group.
        :rtype: List[Plugin]
        :raises RuntimeError: If an entry point cannot be loaded or instantiated.
        :raises TypeError: If a plugin does not implement the abstraction its group requires.
        :raises ValueError: If two plugins in the group share the same identifier.
        """
        expected_type = GROUP_TYPES.get(group, Plugin)
        # With the name of its entry point, which the messages below use to name it.
        loaded: List[Tuple[str, Plugin]] = []

        for entry_point in entry_points(group=group):
            try:
                plugin_class = entry_point.load()
                plugin = plugin_class()
            except Exception as error:
                # A broken plugin must name itself, otherwise the traceback points
                # at this loop and says nothing about which component is at fault.
                raise RuntimeError(
                    f"Plugin '{entry_point.name}' registered under group '{group}' "
                    f"could not be loaded: {error}"
                ) from error

            # A plugin must be of the type its group implies.
            if not isinstance(plugin, expected_type):
                raise TypeError(
                    f"Plugin '{entry_point.name}' registered under group '{group}' must "
                    f"implement {expected_type.__name__}, but {type(plugin).__name__} does not."
                )

            loaded.append((entry_point.name, plugin))

        self.__check_unique_identifiers(loaded, group)
        self.__plugins[group] = [plugin for _, plugin in loaded]
        return self.__plugins[group]

    def load_all(self) -> Dict[str, List[Plugin]]:
        """
        Loads every known plugin group. Called once on application start. No
        plugins installed is not an error: every group is then empty.

        :return: A mapping of group name to the plugins loaded from it.
        :rtype: Dict[str, List[Plugin]]
        """
        for group in GROUP_TYPES:
            self.load_plugins(group)
        return self.__plugins

    def get_data_source(self, identifier: str) -> DataSourcePlugin:
        """
        Retrieves a loaded data source plugin by its identifier.

        :param identifier: The unique identifier of the plugin.
        :type identifier: str
        :return: The matching data source plugin.
        :rtype: DataSourcePlugin
        :raises KeyError: If no loaded data source plugin has that identifier.
        """
        return self.__get(self.data_sources, identifier, DATASOURCE_GROUP)

    def get_visualizer(self, identifier: str) -> VisualizerPlugin:
        """
        Retrieves a loaded visualizer plugin by its identifier.

        :param identifier: The unique identifier of the plugin.
        :type identifier: str
        :return: The matching visualizer plugin.
        :rtype: VisualizerPlugin
        :raises KeyError: If no loaded visualizer plugin has that identifier.
        """
        return self.__get(self.visualizers, identifier, VISUALIZER_GROUP)

    def __get(self, plugins: List[Plugin], identifier: str, group: str) -> Plugin:
        for plugin in plugins:
            if plugin.identifier() == identifier:
                return plugin
        available = ", ".join(p.identifier() for p in plugins) or "none"
        raise KeyError(
            f"No plugin with identifier '{identifier}' in group '{group}'. Available: {available}."
        )

    def __check_unique_identifiers(self, plugins: List[Tuple[str, Plugin]], group: str):
        """
        Refuses two plugins of one group with the same identifier, since the platform
        could reach only one of them. The message names both entry points, which lead
        to the components to fix.

        :param plugins: The plugins loaded from the group, each with its entry point name.
        :type plugins: List[Tuple[str, Plugin]]
        :param group: The name of the entry point group.
        :type group: str
        :raises ValueError: If two plugins share an identifier.
        """
        seen: Dict[str, str] = {}
        for entry_point_name, plugin in plugins:
            identifier = plugin.identifier()
            if identifier in seen:
                raise ValueError(
                    f"Plugins '{seen[identifier]}' and '{entry_point_name}' registered under "
                    f"group '{group}' share the identifier '{identifier}'. Identifiers must be "
                    f"unique, the platform selects plugins by them."
                )
            seen[identifier] = entry_point_name
