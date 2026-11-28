import subprocess
import sys
import unittest

from injector import Injector

from graph_explorer.api.model import Node
from graph_explorer.platform.composition import GraphExplorer, PlatformModule
from graph_explorer.platform.use_cases import Filter, PluginService, WorkspaceService

from graphs import ids


def assemble() -> Injector:
    """An injector built the way the application builds it, from `PlatformModule`."""
    return Injector([PlatformModule()])


class TestAssembly(unittest.TestCase):
    """
    How the platform is put together: what one injector shares, and that two injectors
    share nothing. Talking to plugins through the assembled platform is tested with stub
    plugins, in the communication tests.
    """

    def test_the_platform_assembles_in_a_plain_script(self):
        # In a new interpreter, so that nothing another test imported is counted. `-I`
        # keeps the folder of the tests off the path.
        script = (
            "import sys\n"
            "from injector import Injector\n"
            "from graph_explorer.platform.composition import GraphExplorer, PlatformModule\n"
            "explorer = Injector([PlatformModule()]).get(GraphExplorer)\n"
            "explorer.start()\n"
            "print(explorer.active.graph)\n"
            "print(' '.join(m for m in ('django', 'flask') if m in sys.modules) or 'none')\n"
        )
        result = subprocess.run(
            [sys.executable, "-I", "-c", script], capture_output=True, text=True, check=True
        )
        graph, frameworks = result.stdout.split()

        self.assertEqual(graph, "None")
        self.assertEqual(frameworks, "none")

    def test_the_services_are_bound_as_singletons(self):
        injector = assemble()
        self.assertIs(injector.get(PluginService), injector.get(PluginService))
        self.assertIs(injector.get(WorkspaceService), injector.get(WorkspaceService))

    def test_the_facade_is_handed_the_services_of_its_injector(self):
        injector = assemble()
        explorer = injector.get(GraphExplorer)
        self.assertIs(explorer.plugins, injector.get(PluginService))
        self.assertIs(explorer.workspaces, injector.get(WorkspaceService))

    def test_the_facade_holds_no_state_of_its_own(self):
        # Two facades from one injector are two objects over the same services, so what
        # one of them does, the other sees.
        injector = assemble()
        first, second = injector.get(GraphExplorer), injector.get(GraphExplorer)
        first.active.start_graph()

        self.assertIs(second.active, first.active)
        self.assertIs(second.active.graph, first.active.graph)

    def test_two_injectors_give_two_independent_platforms(self):
        first, second = assemble().get(GraphExplorer), assemble().get(GraphExplorer)

        self.assertIsNot(first.plugins, second.plugins)
        self.assertIsNot(first.workspaces, second.workspaces)

        first.active.start_graph()
        first.workspaces.create()
        self.assertIsNone(second.active.graph)
        self.assertEqual(len(second.workspaces.workspaces), 1)


class TestActiveWorkspace(unittest.TestCase):
    """What the facade does, it does to the active workspace, and to no other."""

    def setUp(self):
        self.explorer = assemble().get(GraphExplorer)
        self.first = self.explorer.active
        graph = self.first.start_graph()
        graph.add_node(Node("a", {"age": 20}))
        graph.add_node(Node("b", {"age": 40}))

    def test_active_is_the_active_workspace_of_the_service(self):
        self.assertIs(self.explorer.active, self.explorer.workspaces.active)
        second = self.explorer.workspaces.create()
        self.assertIs(self.explorer.active, second)

    def test_apply_narrows_the_graph_of_the_active_workspace(self):
        result = self.explorer.apply(Filter.parse("age > 30"))

        self.assertEqual(ids(result), {"b"})
        self.assertIs(self.first.graph, result)
        self.assertEqual(len(self.first.queries), 1)

    def test_apply_leaves_the_other_workspaces_alone(self):
        second = self.explorer.workspaces.create()
        graph = second.start_graph()
        graph.add_node(Node("c", {"age": 60}))

        self.explorer.apply(Filter.parse("age > 50"))
        self.explorer.workspaces.switch(self.first.id)

        self.assertEqual(ids(second.graph), {"c"})
        self.assertEqual(ids(self.first.graph), {"a", "b"})
        self.assertEqual(self.first.queries, ())

    def test_with_no_plugins_the_registries_are_empty(self):
        # Nothing is discovered before `start`, so this holds whatever is installed.
        self.assertEqual(self.explorer.data_sources, [])
        self.assertEqual(self.explorer.visualizers, [])


if __name__ == "__main__":
    unittest.main()
