import subprocess
import sys
import unittest

from graph_explorer.api.model import Graph
from graph_explorer.api.services import DataSourcePlugin, Plugin, VisualizerPlugin


def implementing(abstraction: type, leaving_out: str = None) -> type:
    """
    Builds a subclass of the abstraction that implements every abstract method of it,
    except for the one named.

    :param abstraction: The abstraction to subclass.
    :type abstraction: type
    :param leaving_out: The name of the method not to implement, or None for none.
    :type leaving_out: str
    :return: The subclass.
    :rtype: type
    """
    methods = {
        name: (lambda self, *args, **kwargs: None)
        for name in abstraction.__abstractmethods__
        if name != leaving_out
    }
    return type(f"Partial{abstraction.__name__}", (abstraction,), methods)


class TestPluginAbstractions(unittest.TestCase):
    """
    The contract every plugin implements. A plugin that leaves out part of it fails when
    the platform creates it, at start, and not later, when the user picks it.
    """

    CONTRACTS = {
        Plugin: {"name", "identifier"},
        DataSourcePlugin: {"name", "identifier", "get_parameters", "load"},
        VisualizerPlugin: {"name", "identifier", "visualize"},
    }

    def test_each_abstraction_requires_its_methods(self):
        for abstraction, methods in self.CONTRACTS.items():
            with self.subTest(abstraction=abstraction.__name__):
                self.assertEqual(abstraction.__abstractmethods__, frozenset(methods))

    def test_a_class_that_leaves_out_a_method_cannot_be_created(self):
        for abstraction, methods in self.CONTRACTS.items():
            for method in methods:
                with self.subTest(abstraction=abstraction.__name__, method=method):
                    with self.assertRaises(TypeError) as raised:
                        implementing(abstraction, leaving_out=method)()
                    self.assertIn(method, str(raised.exception))

    def test_a_class_that_implements_every_method_can_be_created(self):
        for abstraction in self.CONTRACTS:
            with self.subTest(abstraction=abstraction.__name__):
                self.assertIsInstance(implementing(abstraction)(), abstraction)

    def test_both_kinds_of_plugin_are_plugins(self):
        self.assertTrue(issubclass(DataSourcePlugin, Plugin))
        self.assertTrue(issubclass(VisualizerPlugin, Plugin))
        self.assertFalse(issubclass(DataSourcePlugin, VisualizerPlugin))
        self.assertFalse(issubclass(VisualizerPlugin, DataSourcePlugin))

    def test_the_methods_are_typed_with_the_model(self):
        self.assertIs(DataSourcePlugin.load.__annotations__["return"], Graph)
        self.assertIs(VisualizerPlugin.visualize.__annotations__["graph"], Graph)
        self.assertIs(VisualizerPlugin.visualize.__annotations__["return"], str)

    def test_api_imports_nothing_from_the_platform_or_a_plugin(self):
        # In a new interpreter, since this one has already imported whatever the other
        # tests needed. `-I` keeps the folder of the tests off the path.
        script = (
            "import sys\n"
            "import graph_explorer.api.model, graph_explorer.api.services\n"
            "print('\\n'.join(sorted(m for m in sys.modules if m.startswith('graph_explorer'))))\n"
        )
        result = subprocess.run(
            [sys.executable, "-I", "-c", script], capture_output=True, text=True, check=True
        )
        imported = result.stdout.split()

        self.assertIn("graph_explorer.api.services", imported)
        outside = [m for m in imported if m != "graph_explorer" and not m.startswith("graph_explorer.api")]
        self.assertEqual(outside, [])


if __name__ == "__main__":
    unittest.main()
