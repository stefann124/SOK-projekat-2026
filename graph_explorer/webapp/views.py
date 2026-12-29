from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode

from django.apps import apps
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from graph_explorer.api.services import DataSourcePlugin, VisualizerPlugin
from graph_explorer.platform.composition import GraphExplorer
from graph_explorer.platform.use_cases import GraphTextView, LayoutSettings, Workspace

# What draws the graph until the user picks something else. The installed plugins come in the
# order the file system lists them in, so the first one is not the same on every computer.
DEFAULT_VISUALIZER = "simple_visualizer"


def explorer() -> GraphExplorer:
    """
    Retrieves the assembled platform.

    This is the only place in the application that goes looking for a dependency instead
    of being handed one, and it is here because Django constructs the views itself: a
    function view has no constructor to inject into, so it has to ask. What it asks is the
    composition root, `WebAppConfig`, which built the platform once at start.

    :return: The platform the whole application works through.
    :rtype: GraphExplorer
    """
    return apps.get_app_config("webapp").explorer


def index(request):
    """
    Offers the parameters the selected data source declares, and shows the graph of the
    active workspace twice: drawn by the selected visualizer on the Main View, and as
    indented text.
    """
    graph_explorer = explorer()
    workspace = graph_explorer.active
    selected = selected_data_source(request, graph_explorer)
    visualizer = selected_visualizer(request, graph_explorer)
    # Both are read once: a message is shown on the page that follows the action, and
    # on no page after it.
    error = request.session.pop("error", None)
    attempt = request.session.pop("attempt", None)

    graph = workspace.graph
    drawing, drawing_error = draw(graph_explorer, visualizer)
    return render(request, "index.html", {
        "title": "Graph Explorer",
        "data_sources": graph_explorer.data_sources,
        "visualizers": graph_explorer.visualizers,
        "selected": selected,
        "visualizer": visualizer,
        "drawing": drawing,
        "drawing_error": drawing_error,
        "layout": LayoutSettings(request.session.get("layout")),
        "parameters": parameter_fields(selected, workspace, attempt),
        "graph": graph,
        "source": workspace.source,
        "loaded_with": workspace.parameters,
        "text_view": GraphTextView().render(graph) if graph is not None else None,
        "error": error,
    })


def selected_data_source(request, graph_explorer: GraphExplorer) -> Optional[DataSourcePlugin]:
    """
    Resolves which data source the form is for: the one just picked from the list, else
    the one the graph on the page was loaded with, else the first one installed.

    The choice travels in the address, not in the session. Picking a data source is only
    looking at its form, and changes nothing until the form is sent.

    :param request: The current request.
    :type request: HttpRequest
    :param graph_explorer: The platform the plugin is looked up in.
    :type graph_explorer: GraphExplorer
    :return: The selected data source, or None if none is installed.
    :rtype: Optional[DataSourcePlugin]
    """
    identifier = request.GET.get("datasource")
    if identifier:
        try:
            return graph_explorer.plugins.get_data_source(identifier)
        except KeyError:
            # An old link to a plugin that is no longer installed. The page still has
            # something to offer, so it offers that instead of failing.
            pass

    if graph_explorer.active.source is not None:
        return graph_explorer.active.source
    data_sources = graph_explorer.data_sources
    return data_sources[0] if data_sources else None


def parameter_fields(plugin: Optional[DataSourcePlugin], workspace: Workspace,
                     attempt: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Pairs every parameter the selected plugin declares with the value its field starts
    from.

    After a load that failed, that is what the user typed, so that a wrong path can be
    corrected instead of typed again. Otherwise it is what the graph on the page was
    loaded with, if it was loaded with this plugin, so that the form says where the graph
    came from. A plugin that has not been used yet starts from empty fields.

    :param plugin: The selected data source, or None if none is installed.
    :type plugin: Optional[DataSourcePlugin]
    :param workspace: The workspace whose graph is on the page.
    :type workspace: Workspace
    :param attempt: What the last, failed load was sent with, or None.
    :type attempt: Optional[Dict[str, Any]]
    :return: The fields of the form, each a name and a value.
    :rtype: List[Dict[str, Any]]
    """
    if plugin is None:
        return []

    if attempt and attempt.get("datasource") == plugin.identifier():
        values = attempt.get("parameters", {})
    elif workspace.source is plugin:
        values = workspace.parameters
    else:
        values = {}
    return [{"name": name, "value": values.get(name, "")} for name in plugin.get_parameters()]


def selected_visualizer(request, graph_explorer: GraphExplorer) -> Optional[VisualizerPlugin]:
    """
    Resolves which visualizer draws the Main View: the one this user picked, else the default
    one, else any that is installed.

    Unlike the data source, the choice is kept in the session. It is how the viewer likes to
    see a graph and not a property of the graph, so it stays when another one is loaded.

    :param request: The current request.
    :type request: HttpRequest
    :param graph_explorer: The platform the plugin is looked up in.
    :type graph_explorer: GraphExplorer
    :return: The selected visualizer, or None if none is installed.
    :rtype: Optional[VisualizerPlugin]
    """
    visualizers = {plugin.identifier(): plugin for plugin in graph_explorer.visualizers}
    # The picked one can be uninstalled since. The graph is still there to be drawn, so another
    # one draws it.
    for identifier in (request.session.get("visualizer"), DEFAULT_VISUALIZER, *visualizers):
        if identifier in visualizers:
            return visualizers[identifier]
    return None


def draw(graph_explorer: GraphExplorer,
         visualizer: Optional[VisualizerPlugin]) -> Tuple[Optional[str], Optional[str]]:
    """
    Has the selected visualizer draw the graph of the active workspace.

    A plugin is code the application knows nothing about, so whatever it raises costs its
    drawing and not the page. The user can then still pick another visualizer.

    :param graph_explorer: The platform the graph is drawn through.
    :type graph_explorer: GraphExplorer
    :param visualizer: The selected visualizer, or None if none is installed.
    :type visualizer: Optional[VisualizerPlugin]
    :return: The markup the plugin returned and the error it raised. Both are None when
        there is nothing to draw: no visualizer, no graph, or a graph without nodes.
    :rtype: Tuple[Optional[str], Optional[str]]
    """
    graph = graph_explorer.active.graph
    if visualizer is None or graph is None or not graph.nodes:
        return None, None
    try:
        return graph_explorer.render(visualizer.identifier()), None
    except Exception as error:
        return None, describe(error)


def load(request):
    """
    Loads a graph into the active workspace through the selected data source plugin, with
    the values the user entered for the parameters it declares.
    """
    if request.method != "POST":
        return redirect("index")

    graph_explorer = explorer()
    identifier = request.POST.get("datasource", "")
    parameters: Dict[str, str] = {}
    try:
        parameters = {name: request.POST.get(name, "")
                      for name in graph_explorer.parameters_of(identifier)}
        graph_explorer.load(identifier, parameters)
    except Exception as error:
        # A data source fails on what the user typed: a wrong path, a malformed document.
        # That is expected input, not a server error, so it is shown on the page instead
        # of as a 500. The workspace is left as it was, with the graph it had.
        request.session["error"] = describe(error)
        request.session["attempt"] = {"datasource": identifier, "parameters": parameters}
        return redirect(f"{reverse('index')}?{urlencode({'datasource': identifier})}")

    return redirect("index")


def clear(request):
    """
    Drops the graph of the active workspace, leaving the workspace itself open.
    """
    if request.method == "POST":
        explorer().active.clear()
    return redirect("index")


def choose_visualizer(request):
    """
    Keeps the visualizer the user picked, which draws the Main View from then on.
    """
    if request.method == "POST":
        identifier = request.POST.get("visualizer", "")
        try:
            explorer().plugins.get_visualizer(identifier)
        except KeyError as error:
            request.session["error"] = describe(error)
        else:
            request.session["visualizer"] = identifier
    return redirect("index")


def layout(request):
    """
    Keeps how the user wants the Main View to lay a graph out (spec 2.4), or, on `reset`,
    forgets it, and the defaults are back in force.

    This is the one action that is not answered with a page. The browser has already laid
    the graph out by the new values, and another page would only take away what the user is
    looking at. What is kept here is for the pages after it, since every other action
    brings a new one.

    Like the visualizer, it is kept in the session: it is how the viewer likes to see a
    graph, and it stays for the next graph, for every workspace and for both visualizers.
    """
    if request.method != "POST":
        return redirect("index")

    if "reset" in request.POST:
        request.session.pop("layout", None)
        return HttpResponse(status=204)

    settings = LayoutSettings(request.session.get("layout"))
    try:
        settings.choose(request.POST)
    except ValueError as error:
        # The message repeats what was sent, so it may not be read as HTML.
        return HttpResponse(str(error), status=400, content_type="text/plain; charset=utf-8")
    request.session["layout"] = settings.chosen
    return HttpResponse(status=204)


def describe(error: Exception) -> str:
    """
    Words an error for the page: its kind, which says what went wrong (`FileNotFoundError`,
    `ValueError`), and its message, which says where.

    :param error: The error a plugin or the platform raised.
    :type error: Exception
    :return: The text to show.
    :rtype: str
    """
    # A KeyError's text is the repr of its key, the message in quotes.
    message = error.args[0] if isinstance(error, KeyError) and error.args else error
    return f"{type(error).__name__}: {message}"
