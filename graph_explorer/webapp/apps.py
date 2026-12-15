from django.apps import AppConfig
from injector import Injector

from graph_explorer.platform.composition import GraphExplorer, PlatformModule


class WebAppConfig(AppConfig):
    """
    The composition root of the application.

    This is where the platform is assembled and the only place that knows how: it builds
    the injector from `PlatformModule`, asks it for the one `GraphExplorer`, and starts it
    (exercises `06-dependency-injection`, and `11-app/django`, whose `ready()` loads the
    plugins).

    Django is what makes this the root. It constructs the views itself, so nothing can be
    injected into them, and they have to obtain the platform from somewhere: from here,
    through `explorer()` in `views.py`, and from nowhere else.

    Only the injector lives here, not the state. The graphs and the plugin registry are
    held by the platform services the injector keeps, so a Flask application would write
    another composition root against the same `PlatformModule` and change nothing in the
    platform.
    """

    default_auto_field = "django.db.models.BigAutoField"
    name = "webapp"

    #: The assembled platform.
    explorer: GraphExplorer = None

    def ready(self):
        self.injector = Injector([PlatformModule()])
        self.explorer = self.injector.get(GraphExplorer)
        # Plugins are discovered once, at start, and every request reads the registry
        # this fills.
        self.explorer.start()
