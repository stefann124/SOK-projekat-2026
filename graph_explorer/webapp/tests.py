import os
import re
import shutil
import tempfile
from typing import List
from unittest import mock

from django.contrib.staticfiles import finders
from django.test import Client, TestCase
from django.urls import reverse

from graph_explorer.api.services import VisualizerPlugin
from graph_explorer.platform.use_cases import Filter, LayoutSettings
from graph_explorer.platform.use_cases.const import VISUALIZER_GROUP
from graph_explorer.visualizer.block import visualizer as block

from .views import explorer

REPOSITORY = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEMO = os.path.join(REPOSITORY, "datasource_json", "data")
ACYCLIC = os.path.join(DEMO, "registry_acyclic.json")
CYCLIC = os.path.join(DEMO, "registry_cyclic.json")
JSON = "datasource_json"
SIMPLE = "simple_visualizer"
BLOCK = "block_visualizer"


class SquareVisualizer(VisualizerPlugin):
    """
    Another design for the same graph, in which every node is a square. It stands in for
    whatever visualizers are installed beside the simple one.
    """

    def name(self) -> str:
        return "Square visualizer"

    def identifier(self) -> str:
        return "square"

    def visualize(self, graph, **kwargs) -> str:
        return "".join(f'<g class="node" data-id="{node.id}"><rect class="node-shape"/></g>'
                       for node in graph.nodes)


class BrokenVisualizer(VisualizerPlugin):
    """
    A visualizer with a bug, which fails on every graph.
    """

    def name(self) -> str:
        return "Broken visualizer"

    def identifier(self) -> str:
        return "broken"

    def visualize(self, graph, **kwargs) -> str:
        raise RuntimeError("no <ink> left")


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

    def pick(self, identifier: str) -> str:
        """
        Picks a visualizer for the Main View and returns the page that follows.
        """
        response = self.client.post(reverse("visualizer"), {"visualizer": identifier},
                                    follow=True)
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def drawing(self, page: str) -> str:
        """
        What the visualizer drew, out of the canvas of the Main View.
        """
        drawings = re.findall(r'<g id="drawing">(.*?)</g></g>\s*</svg>', page, re.S)
        self.assertEqual(len(drawings), 1)
        return drawings[0]

    @staticmethod
    def errors(page: str) -> List[str]:
        """
        The errors the page shows. The one about a missing D3 is not among them: it is on
        every page with a graph, hidden, for `main_view.js` to show.
        """
        return re.findall(r'<p class="error" role="alert">(.*?)</p>', page, re.S)

    @staticmethod
    def installed(*visualizers):
        """
        Makes the given visualizers the only installed ones, for as long as the returned
        context lasts.
        """
        return mock.patch.dict(explorer().plugins.plugins, {VISUALIZER_GROUP: list(visualizers)})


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

    def test_the_visualizers_found_at_start_are_listed(self):
        page = self.page()

        self.assertIn(SIMPLE, [plugin.identifier() for plugin in explorer().visualizers])
        for plugin in explorer().visualizers:
            self.assertIn(f'<option value="{plugin.identifier()}"', page)
            self.assertIn(plugin.name(), page)

    def test_the_absence_of_a_visualizer_is_said(self):
        with self.installed():
            page = self.page()

        self.assertIn("No visualizer plugin is installed yet.", page)
        self.assertNotIn('name="visualizer"', page)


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


class TestViews(PageTest):
    """
    What the page gives `main_view.js` and `bird_view.js` to work with. What the scripts do
    with it needs a browser, and is not tested here.
    """

    @staticmethod
    def canvases(page: str) -> List[str]:
        return sorted(re.findall(r'<svg id="([^"]+)"', page))

    def test_the_graph_is_drawn_by_the_visualizer(self):
        self.load(CYCLIC)

        drawing = self.drawing(self.page())
        self.assertEqual(drawing, explorer().render(SIMPLE))
        self.assertEqual(drawing.count('<g class="node"'), 306)
        self.assertEqual(drawing.count('<path class="link"'), 1021)

    def test_every_visualizer_tells_the_same_about_the_graph(self):
        # They differ in how a node looks. What it is called, and what is shown on mouseover,
        # is not up to the style the user picked.
        self.load(CYCLIC)

        told = {}
        for plugin in explorer().visualizers:
            drawing = self.drawing(self.pick(plugin.identifier()))
            told[plugin.identifier()] = re.findall(r'data-(id|label|source|target|directed|details)'
                                                   r'="([^"]*)"', drawing)

        self.assertLessEqual({SIMPLE, BLOCK}, set(told))
        self.assertEqual(len(told[SIMPLE]), 306 * 3 + 1021 * 4)
        for identifier, words in told.items():
            with self.subTest(visualizer=identifier):
                self.assertEqual(words, told[SIMPLE])

    def test_the_stylesheet_writes_a_block_in_the_sizes_the_plugin_counts_with(self):
        # The plugin makes the block as large as its text without seeing it, so a size that is
        # changed on one side only would cut the text off.
        with open(finders.find("style.css"), encoding="utf-8") as stylesheet:
            css = stylesheet.read()

        def rule(selector: str) -> str:
            return css.split(f"\n{selector} {{")[1].split("}")[0]

        self.assertIn(f"font: {block.ATTRIBUTE_SIZE}px/{block.LINE_HEIGHT}px ui-monospace,",
                      rule(".node-content"))
        self.assertIn(f"padding: 0 {block.PADDING}px;", rule(".node-content > div"))
        title = rule(".node-title")
        self.assertIn(f"font-size: {block.TITLE_SIZE}px;", title)
        self.assertRegex(title, rf"\bheight: {block.TITLE_HEIGHT}px;")

    def test_an_edge_that_is_directed_gets_an_arrowhead_of_the_platform(self):
        # The visualizer says which edges are directed, and nothing about arrowheads. The rules
        # that hand them out are in the stylesheet, and what they name is on the page, once.
        self.load(CYCLIC)

        page = self.page()
        with open(finders.find("style.css"), encoding="utf-8") as stylesheet:
            rules = re.findall(r"([^{}/]+) \{\s*marker-end: url\(#([^)]+)\);\s*\}", stylesheet.read())
        self.assertEqual([(selector.strip(), marker) for selector, marker in rules], [
            ('.link[data-directed="true"]', "arrowhead"),
            ('.link[data-directed="true"].hovered', "arrowhead-hovered")])
        self.assertEqual(re.findall(r'<marker id="([^"]+)"', page), ["arrowhead", "arrowhead-hovered"])
        self.assertNotIn("marker", self.drawing(page))

    def test_the_text_of_the_nodes_is_left_out_where_it_would_be_too_small(self):
        # The Bird View never shows it. The Main View does not while the script marks it, by the
        # name the stylesheet has a rule for. No class of a visualizer is named in either.
        with open(finders.find("style.css"), encoding="utf-8") as stylesheet:
            css = stylesheet.read()
        with open(finders.find("main_view.js"), encoding="utf-8") as script:
            marks = re.findall(r'viewport\.node\(\)\.classList\.toggle\("([^"]+)"', script.read())

        self.assertEqual(re.findall(r"\n([^{}/]+) \{[^{}]*--node-text: hidden;", css),
                         [f".{mark}" for mark in marks] + [".bird-frame use"])
        self.assertEqual(re.findall(r"\n([^{}/]+) \{[^{}]*var\(--node-text,", css),
                         [".node > :not(.node-shape)"])
        self.assertEqual(len(marks), 1)

    def test_what_is_left_after_a_query_is_what_is_drawn(self):
        self.load(CYCLIC)
        explorer().apply(Filter.parse("type == City"))

        page = self.page()
        self.assertIn("10 nodes, 0 edges", page)
        self.assertEqual(self.drawing(page).count('<g class="node"'), 10)

    def test_the_bird_view_shows_that_drawing_again_and_does_not_repeat_it(self):
        self.load(CYCLIC)

        page = self.page()
        self.assertEqual(self.canvases(page), ["bird-view", "main-view"])
        self.assertEqual(re.findall(r'<use href="([^"]+)"', page), ["#drawing"])
        self.assertEqual(page.count('id="drawing"'), 1)
        self.assertEqual(page.count('<g class="node"'), 306)

    def test_all_three_views_are_on_the_page_at_once(self):
        self.load(CYCLIC)

        views = self.page().split('<div class="views">')[1]
        self.assertEqual(re.findall(r"<h2>(.*?)</h2>", views),
                         ["Graph as text", "Bird View", "Main View"])

    def test_there_is_no_canvas_when_there_is_nothing_to_draw(self):
        self.assertEqual(self.canvases(self.page()), [])

        self.load(self.write("[]"))

        page = self.page()
        self.assertEqual(self.canvases(page), [])
        self.assertIn("The graph has no nodes to draw.", page)

    def test_without_a_visualizer_the_graph_is_still_there_as_text(self):
        self.load(ACYCLIC)

        with self.installed():
            page = self.page()

        self.assertEqual(self.canvases(page), [])
        self.assertIn("306 nodes, 305 edges", page)
        self.assertIn("people -&gt; person_0:", page)

    def test_a_visualizer_that_fails_costs_only_its_drawing(self):
        self.load(ACYCLIC)

        with self.installed(BrokenVisualizer(), SquareVisualizer()):
            page = self.page()
            self.assertEqual(self.errors(page), ["Broken visualizer could not draw the graph. "
                                                 "RuntimeError: no &lt;ink&gt; left"])
            self.assertEqual(self.canvases(page), [])
            self.assertIn("306 nodes, 305 edges", page)
            self.assertIn("people -&gt; person_0:", page)

            self.assertEqual(self.drawing(self.pick("square")).count("<rect"), 306)

    def test_a_failed_load_and_a_failed_drawing_are_both_told(self):
        self.load(ACYCLIC)

        with self.installed(BrokenVisualizer()):
            page = self.load(os.path.join(self.directory, "nowhere.json")).content.decode()

        load_error, drawing_error = self.errors(page)
        self.assertIn("FileNotFoundError", load_error)
        self.assertIn("Broken visualizer could not draw the graph.", drawing_error)

    def test_a_value_of_the_document_is_text_and_not_markup(self):
        self.load(self.write('{"name": "</svg><script>alert(1)</script>", "note": "a & b"}'))

        page = self.page()
        self.assertNotIn("<script>alert", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", self.drawing(page))
        # Escaped by the plugin, and not once more by the page.
        self.assertNotIn("&amp;lt;", page)
        self.assertIn("note: a &amp; b", self.drawing(page))

    def test_the_scripts_are_the_local_ones_and_run_after_the_page(self):
        scripts = re.findall(r"<script\b[^>]*>", self.page())

        self.assertEqual(scripts, ['<script src="/static/d3.v7.min.js" defer>',
                                   '<script src="/static/main_view.js" defer>',
                                   '<script src="/static/bird_view.js" defer>',
                                   '<script src="/static/layout_controls.js" defer>'])
        for script in ("main_view.js", "bird_view.js", "layout_controls.js"):
            self.assertIsNotNone(finders.find(script), script)


class TestVisualizerChoice(PageTest):

    def setUp(self):
        super().setUp()
        simple = explorer().plugins.get_visualizer(SIMPLE)
        installed = self.installed(simple, SquareVisualizer())
        installed.start()
        self.addCleanup(installed.stop)

    def assert_drawn_by(self, page: str, identifier: str):
        """
        The picker shows the given visualizer, and the graph on the page is its drawing.
        """
        picker = page.split('id="visualizer-form"')[1].split("</form>")[0]
        selected = re.findall(r'<option value="([^"]+)"\s+selected>', picker)
        self.assertEqual(selected, [identifier])
        drawing = self.drawing(page)
        self.assertEqual("<rect" in drawing, identifier == "square")
        self.assertEqual("<circle" in drawing, identifier == SIMPLE)

    def test_the_simple_one_draws_until_another_is_picked(self):
        self.load(ACYCLIC)
        simple = explorer().plugins.get_visualizer(SIMPLE)

        # In whatever order the file system lists what is installed.
        for order in ((simple, SquareVisualizer()), (SquareVisualizer(), simple)):
            with self.installed(*order):
                self.assert_drawn_by(self.page(), SIMPLE)

    def test_without_the_simple_one_another_draws(self):
        self.load(ACYCLIC)

        with self.installed(SquareVisualizer()):
            self.assert_drawn_by(self.page(), "square")

    def test_picking_another_redraws_the_same_graph(self):
        self.load(CYCLIC)
        nodes = re.compile(r'<g class="node" data-id="([^"]+)"')
        before = nodes.findall(self.page())

        page = self.pick("square")

        self.assert_drawn_by(page, "square")
        self.assertEqual(len(before), 306)
        self.assertEqual(nodes.findall(page), before)

    def test_the_choice_outlives_the_graph(self):
        self.load(ACYCLIC)
        self.pick("square")

        self.client.post(reverse("clear"))
        self.load(CYCLIC)

        self.assert_drawn_by(self.page(), "square")

    def test_the_choice_belongs_to_the_one_who_made_it(self):
        self.load(ACYCLIC)
        self.pick("square")

        page = Client().get(reverse("index")).content.decode()
        self.assert_drawn_by(page, SIMPLE)

    def test_a_visualizer_that_is_not_installed_is_reported(self):
        self.load(ACYCLIC)
        self.pick("square")

        page = self.pick("nothing_like_it")

        self.assertEqual(len(self.errors(page)), 1)
        self.assertIn("nothing_like_it", self.errors(page)[0])
        self.assert_drawn_by(page, "square")
        self.assertEqual(self.errors(self.page()), [])

    def test_one_that_was_uninstalled_since_falls_back_to_one_that_is(self):
        self.load(ACYCLIC)
        self.pick("square")

        with self.installed(explorer().plugins.get_visualizer(SIMPLE)):
            page = self.page()

        self.assert_drawn_by(page, SIMPLE)
        self.assertEqual(self.errors(page), [])

    def test_a_get_picks_nothing(self):
        self.load(ACYCLIC)

        response = self.client.get(reverse("visualizer"), {"visualizer": "square"})

        self.assertRedirects(response, reverse("index"))
        self.assert_drawn_by(self.page(), SIMPLE)


class TestLayout(PageTest):
    """
    The controls under the Main View (spec 2.4): what is kept of a change, and that the pages
    after it are laid out by it. The layout itself is computed in the browser.
    """

    def setUp(self):
        super().setUp()
        self.load(ACYCLIC)

    def change(self, **fields):
        return self.client.post(reverse("layout"), fields)

    def assert_laid_out_by(self, page: str, **expected):
        """
        The canvas carries the given values, and the sliders stand at them.
        """
        canvas = re.search(r'<svg id="main-view"([^>]*)>', page).group(1)
        self.assertEqual(dict(re.findall(r'data-(\w+)="(\d+)"', canvas)),
                         {name: str(value) for name, value in expected.items()})

        controls = page.split('id="layout-controls"')[1].split("</form>")[0]
        self.assertEqual(re.findall(r'name="(\w+)" value="(\d+)"', controls),
                         [(name, str(value)) for name, value in expected.items()])
        self.assertEqual(re.findall(r"<output>(\d+)</output>", controls),
                         [str(value) for value in expected.values()])

    def test_the_defaults_are_in_force_at_first(self):
        self.assert_laid_out_by(self.page(), distance=90, repulsion=260, padding=6)

    def test_a_slider_has_the_range_and_the_default_of_its_setting(self):
        self.change(distance="200")

        sliders = re.findall(r'<input type="range" name="(\w+)" value="\d+"\s+min="(\d+)" max="(\d+)"'
                             r'\s+step="(\d+)" data-default="(\d+)"/>', self.page())
        self.assertEqual(sliders, [
            (setting.name, str(setting.minimum), str(setting.maximum), str(setting.step),
             str(setting.default)) for setting in LayoutSettings.SETTINGS])

    def test_the_script_reads_the_settings_by_the_names_the_page_writes(self):
        # A name changed on one side only would lay every graph out by nothing.
        with open(finders.find("main_view.js"), encoding="utf-8") as script:
            read = re.findall(r"const \{ ([\w, ]+) \} = canvas\.dataset;", script.read())

        self.assertEqual(read, [", ".join(setting.name for setting in LayoutSettings.SETTINGS)])

    def test_a_change_is_kept_and_answered_without_a_page(self):
        response = self.change(distance="200")

        self.assertEqual((response.status_code, response.content), (204, b""))
        self.assertEqual(self.client.session["layout"], {"distance": 200})

    def test_the_next_page_is_laid_out_by_every_change_so_far(self):
        self.change(distance="200")
        self.change(padding="20")

        self.assert_laid_out_by(self.page(), distance=200, repulsion=260, padding=20)

    def test_a_change_stays_after_a_query_and_for_the_next_graph(self):
        self.change(distance="200")

        explorer().apply(Filter.parse("type == City"))
        self.assert_laid_out_by(self.page(), distance=200, repulsion=260, padding=6)

        self.client.post(reverse("clear"))
        self.load(CYCLIC)
        self.assert_laid_out_by(self.page(), distance=200, repulsion=260, padding=6)

    def test_a_change_is_for_every_visualizer(self):
        self.change(repulsion="1000")

        for identifier in (BLOCK, SIMPLE):
            with self.subTest(visualizer=identifier):
                self.assert_laid_out_by(self.pick(identifier), distance=90, repulsion=1000, padding=6)

    def test_a_change_is_for_every_workspace(self):
        self.change(distance="200")
        opened = explorer().workspaces.create()
        try:
            self.load(CYCLIC)
            self.assert_laid_out_by(self.page(), distance=200, repulsion=260, padding=6)
        finally:
            # Before `tearDown`, which empties the active one.
            explorer().workspaces.close(opened.id)

    def test_a_change_belongs_to_the_one_who_made_it(self):
        self.change(distance="200")

        self.assert_laid_out_by(Client().get(reverse("index")).content.decode(),
                                distance=90, repulsion=260, padding=6)

    def test_a_bad_value_is_refused_with_the_reason_and_changes_nothing(self):
        self.change(distance="200")

        for fields, reason in (({"distance": "far"}, "whole number"),
                               ({"padding": "-1"}, "between 0 and 60"),
                               ({"repulsion": "1000", "padding": "999"}, "between 0 and 60"),
                               ({}, "nothing to change")):
            with self.subTest(fields=fields):
                response = self.change(**fields)
                self.assertEqual(response.status_code, 400)
                self.assertIn(reason, response.content.decode())
                self.assertEqual(self.client.session["layout"], {"distance": 200})

    def test_the_reason_is_text_and_not_markup(self):
        response = self.change(distance="<script>alert(1)</script>")

        self.assertIn("<script>", response.content.decode())
        self.assertEqual(response["Content-Type"], "text/plain; charset=utf-8")

    def test_the_defaults_come_back_and_nothing_is_kept(self):
        self.change(distance="200")

        self.assertEqual(self.change(reset="1").status_code, 204)

        self.assertNotIn("layout", self.client.session)
        self.assert_laid_out_by(self.page(), distance=90, repulsion=260, padding=6)
        self.assertEqual(self.change(reset="1").status_code, 204)

    def test_a_get_changes_nothing(self):
        response = self.client.get(reverse("layout"), {"distance": "200"})

        self.assertRedirects(response, reverse("index"))
        self.assertNotIn("layout", self.client.session)

    def test_there_are_no_controls_without_a_drawing(self):
        self.client.post(reverse("clear"))

        self.assertNotIn('id="layout-controls"', self.page())


class TestErrors(PageTest):
    """
    Whatever the user types wrong is told on the page, never as a server error, and leaves
    the graph that was there.
    """

    def assert_reported(self, response, *fragments):
        self.assertEqual(response.status_code, 200)
        page = response.content.decode()
        errors = self.errors(page)
        self.assertEqual(len(errors), 1)
        for fragment in fragments:
            self.assertIn(fragment, errors[0])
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

        self.assertEqual(self.errors(self.page()), [])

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
        for action, fields in ((reverse("visualizer"), {"visualizer": SIMPLE}),
                               (reverse("layout"), {"distance": "200"}),
                               (reverse("clear"), {})):
            with self.subTest(action=action):
                self.assertEqual(client.post(action, fields).status_code, 403)
                form = page.split(f'action="{action}"')[1].split("</form>")[0]
                token = self.TOKEN.search(form).group(1)
                accepted = client.post(action, {**fields, "csrfmiddlewaretoken": token})
                if action == reverse("layout"):
                    self.assertEqual(accepted.status_code, 204)
                else:
                    self.assertRedirects(accepted, reverse("index"))
        self.assertEqual(client.session["visualizer"], SIMPLE)
        self.assertEqual(client.session["layout"], {"distance": 200})
        self.assertIsNone(explorer().active.graph)
