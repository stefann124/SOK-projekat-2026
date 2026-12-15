import os
import re
import shutil
import tempfile

from django.test import Client, TestCase
from django.urls import reverse

from .views import explorer

REPOSITORY = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEMO = os.path.join(REPOSITORY, "datasource_json", "data")
ACYCLIC = os.path.join(DEMO, "registry_acyclic.json")
CYCLIC = os.path.join(DEMO, "registry_cyclic.json")
JSON = "datasource_json"


class PageTest(TestCase):
    """
    A test that goes through the pages the way a user does, against the one platform
    `WebAppConfig` assembled for the whole process. Each test leaves the workspace empty,
    as it found it.
    """

    def setUp(self):
        self.directory = tempfile.mkdtemp()

    def tearDown(self):
        explorer().active.clear()
        shutil.rmtree(self.directory)

    def page(self, **query) -> str:
        response = self.client.get(reverse("index"), query)
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def load(self, path, datasource=JSON, follow=True):
        return self.client.post(reverse("load"), {"datasource": datasource, "file_path": path},
                                follow=follow)

    def write(self, content: str) -> str:
        path = os.path.join(self.directory, "document.json")
        with open(path, "w", encoding="utf-8") as target:
            target.write(content)
        return path


class TestPlugins(PageTest):

    def test_the_plugins_found_at_start_are_listed(self):
        page = self.page()

        self.assertIn(JSON, [plugin.identifier() for plugin in explorer().data_sources])
        self.assertIn("JSON data source", page)
        self.assertIn(f'<option value="{JSON}"', page)

    def test_the_form_asks_for_what_the_data_source_declares(self):
        page = self.page(datasource=JSON)

        for parameter in explorer().parameters_of(JSON):
            self.assertRegex(page, rf'<input type="text" name="{parameter}"')

    def test_a_data_source_that_is_not_installed_falls_back_to_one_that_is(self):
        page = self.page(datasource="nothing_like_it")

        self.assertIn(f'name="datasource" value="{JSON}"', page)

    def test_the_visualizers_are_listed_or_their_absence_is_said(self):
        page = self.page()

        visualizers = explorer().visualizers
        for plugin in visualizers:
            self.assertIn(plugin.name(), page)
        if not visualizers:
            self.assertIn("No visualizer plugin is installed yet.", page)


class TestLoad(PageTest):

    def test_nothing_is_loaded_at_first(self):
        self.assertIn("Nothing loaded yet.", self.page())

    def test_loading_a_document_shows_its_graph(self):
        response = self.load(ACYCLIC, follow=False)
        self.assertRedirects(response, reverse("index"))

        page = self.page()
        self.assertIn("306 nodes, 305 edges", page)
        self.assertIn("loaded with JSON data source", page)
        self.assertIn("people -&gt; person_0:", page)

    def test_a_cyclic_document_renders_without_endless_recursion(self):
        self.load(CYCLIC)

        page = self.page()
        self.assertIn("306 nodes, 1021 edges", page)
        self.assertIn("mentor -&gt; person_0: (already shown)", page)

    def test_every_node_is_shown_in_full_once(self):
        self.load(CYCLIC)

        text = re.search(r'<pre class="text-view">(.*?)</pre>', self.page(), re.S).group(1)
        headings = [line.rsplit(" ", 1)[-1][:-1] for line in text.split("\n")
                    if line.endswith(":") and not line.startswith("#")]
        self.assertEqual(len(headings), 306)
        self.assertEqual(len(set(headings)), 306)

    def test_the_form_says_what_the_graph_was_loaded_with(self):
        self.load(ACYCLIC)

        self.assertIn(f'value="{ACYCLIC}"', self.page())

    def test_the_graph_belongs_to_the_active_workspace(self):
        self.load(ACYCLIC)

        self.assertEqual(len(explorer().active.graph.nodes), 306)
        self.assertEqual(explorer().active.parameters, {"file_path": ACYCLIC})

    def test_a_document_without_objects_is_an_empty_graph(self):
        self.load(self.write("[1, 2, 3]"))

        page = self.page()
        self.assertIn("0 nodes, 0 edges", page)
        self.assertIn("(empty graph)", page)

    def test_a_get_loads_nothing(self):
        response = self.client.get(reverse("load"), {"datasource": JSON, "file_path": ACYCLIC})

        self.assertRedirects(response, reverse("index"))
        self.assertIsNone(explorer().active.graph)


class TestErrors(PageTest):
    """
    Whatever the user types wrong is told on the page, never as a server error, and leaves
    the graph that was there.
    """

    def assert_reported(self, response, *fragments):
        self.assertEqual(response.status_code, 200)
        page = response.content.decode()
        self.assertIn('class="error"', page)
        for fragment in fragments:
            self.assertIn(fragment, page)
        return page

    def test_a_path_to_no_file(self):
        path = os.path.join(self.directory, "nowhere.json")

        self.assert_reported(self.load(path), "FileNotFoundError", "nowhere.json")

    def test_a_malformed_document(self):
        path = self.write('{"name": "Ana",')

        self.assert_reported(self.load(path), "ValueError", "not a valid JSON document")

    def test_a_reference_to_nothing(self):
        path = self.write('{"@id": "a", "boss": {"@ref": "ghost"}}')

        self.assert_reported(self.load(path), "ValueError", "ghost")

    def test_an_empty_path(self):
        self.assert_reported(self.load(""), "ValueError", "file_path")

    def test_a_data_source_that_is_not_installed(self):
        page = self.assert_reported(self.load(ACYCLIC, datasource="nothing_like_it"),
                                    "KeyError", "nothing_like_it")
        self.assertNotIn("KeyError: &quot;", page)

    def test_the_typed_path_stays_in_the_form_to_be_corrected(self):
        path = os.path.join(self.directory, "typo.json")

        page = self.load(path).content.decode()
        self.assertIn(f'value="{path}"', page)

    def test_the_message_is_shown_once(self):
        self.load(os.path.join(self.directory, "nowhere.json"))

        self.assertNotIn('class="error"', self.page())

    def test_a_failed_load_keeps_the_graph_that_was_there(self):
        self.load(ACYCLIC)
        page = self.load(os.path.join(self.directory, "nowhere.json")).content.decode()

        self.assertIn("306 nodes, 305 edges", page)
        self.assertEqual(explorer().active.parameters, {"file_path": ACYCLIC})


class TestClear(PageTest):

    def test_clear_drops_the_graph(self):
        self.load(ACYCLIC)

        response = self.client.post(reverse("clear"))

        self.assertRedirects(response, reverse("index"))
        self.assertIn("Nothing loaded yet.", self.page())
        self.assertIsNone(explorer().active.graph)

    def test_a_get_clears_nothing(self):
        self.load(ACYCLIC)

        response = self.client.get(reverse("clear"))

        self.assertRedirects(response, reverse("index"))
        self.assertIsNotNone(explorer().active.graph)


class TestForms(PageTest):
    """
    Every action is a POST that carries the CSRF token of the page it was sent from. The
    test client skips the check unless asked to make it.
    """

    TOKEN = re.compile(r'name="csrfmiddlewaretoken" value="([^"]+)"')

    def test_the_forms_carry_a_token_that_lets_the_action_through(self):
        client = Client(enforce_csrf_checks=True)
        token = self.TOKEN.search(client.get(reverse("index")).content.decode()).group(1)
        fields = {"datasource": JSON, "file_path": ACYCLIC}

        refused = client.post(reverse("load"), fields)
        self.assertEqual(refused.status_code, 403)
        self.assertIsNone(explorer().active.graph)

        accepted = client.post(reverse("load"), {**fields, "csrfmiddlewaretoken": token})
        self.assertRedirects(accepted, reverse("index"))
        self.assertIsNotNone(explorer().active.graph)

        page = client.get(reverse("index")).content.decode()
        token = self.TOKEN.search(page.split(reverse("clear"))[1]).group(1)
        client.post(reverse("clear"), {"csrfmiddlewaretoken": token})
        self.assertIsNone(explorer().active.graph)
