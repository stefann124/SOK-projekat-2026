from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Tuple


@dataclass(frozen=True)
class LayoutSetting(object):
    """
    One number the Main View lays a graph out by, and the range a user may move it in.

    The range belongs to the setting and not to the page, because it is what the platform
    agrees to keep: a value outside of it is refused, wherever it came from.

    :param name: What the setting is called on the page and in a request.
    :type name: str
    :param label: What the user sees.
    :type label: str
    :param default: The value a graph is laid out with until the user picks another.
    :type default: int
    :param minimum: The smallest value allowed.
    :type minimum: int
    :param maximum: The largest value allowed.
    :type maximum: int
    :param step: How far one notch of the slider moves the value.
    :type step: int
    """

    name: str
    label: str
    default: int
    minimum: int
    maximum: int
    step: int

    def parse(self, value: Any) -> int:
        """
        Reads a value of this setting, as it comes from a request or from a kept choice.

        :param value: The value, as text or as a number.
        :type value: Any
        :return: The value.
        :rtype: int
        :raises ValueError: If it is not a whole number, or is outside of the range.
        """
        try:
            # Through the text, because `int(1.5)` is 1 and not an error.
            number = int(str(value))
        except ValueError:
            raise ValueError(f"The {self.label} has to be a whole number, "
                             f"and '{value}' is not.") from None
        if not self.minimum <= number <= self.maximum:
            raise ValueError(f"The {self.label} has to be between {self.minimum} and "
                             f"{self.maximum}, and {number} is not.")
        return number


class LayoutSettings(object):
    """
    How the Main View lays out a graph (spec 2.4): the defaults of the platform, and over
    them what the user chose.

    The specification wants a graph to stay readable whatever its size. Three numbers
    decide how crowded a force layout is: how long an edge would like to be, how strongly
    the nodes push each other away, and how much space stays free around a node. Values
    that suit a few hundred circles leave a thousand blocks on top of each other, so they
    are the user's to change.

    The layout itself is computed in the browser, where the graph is drawn. What is here
    does not depend on a web framework: the defaults, the ranges and the check of a value,
    so that the page under any framework offers the same controls and refuses the same
    values.

    Only what the user changed is kept as a choice. A setting that was never touched
    follows its default, so the default can change later without an old copy of itself in
    the way.

    :param chosen: What the user chose earlier, as the property `chosen` returned it. A
        value that is no longer allowed, because the range has changed since, is dropped
        and not refused: a page may not fail over an old preference.
    :type chosen: Optional[Mapping[str, Any]]
    """

    #: Every setting, in the order the controls are in.
    SETTINGS: Tuple[LayoutSetting, ...] = (
        LayoutSetting("distance", "edge length", 90, 10, 600, 10),
        # For D3 this is a charge, negative when the nodes push each other away
        # (`.charge(-100)` in the force layout of the exercises). The user is shown how
        # strongly they do, and `main_view.js` puts the minus in front of it.
        LayoutSetting("repulsion", "repulsion", 260, 20, 3000, 20),
        LayoutSetting("padding", "padding", 6, 0, 60, 2),
    )

    def __init__(self, chosen: Optional[Mapping[str, Any]] = None):
        self.__chosen: Dict[str, int] = {}
        for setting in self.SETTINGS:
            if chosen and setting.name in chosen:
                try:
                    self.__chosen[setting.name] = setting.parse(chosen[setting.name])
                except ValueError:
                    pass

    @property
    def chosen(self) -> Dict[str, int]:
        """
        Retrieves what the user chose, and nothing else: this is what is worth keeping.

        :return: The chosen values, by the name of their setting.
        :rtype: Dict[str, int]
        """
        return dict(self.__chosen)

    @property
    def controls(self) -> List[Tuple[LayoutSetting, int]]:
        """
        Retrieves what a page needs to offer the settings and to lay a graph out by them.

        :return: Every setting with the value in force, which is the one the user chose or
            the default.
        :rtype: List[Tuple[LayoutSetting, int]]
        """
        return [(setting, self.__chosen.get(setting.name, setting.default))
                for setting in self.SETTINGS]

    def choose(self, values: Mapping[str, Any]):
        """
        Takes the values the user chose for one or more settings.

        A name that is not one of a setting is ignored, so the fields of a request can be
        passed on as they came. Either every value is taken or none is.

        :param values: The values, by the name of their setting.
        :type values: Mapping[str, Any]
        :raises ValueError: If there is no value for any setting, or one is not allowed.
        """
        accepted = {setting.name: setting.parse(values[setting.name])
                    for setting in self.SETTINGS if setting.name in values}
        if not accepted:
            raise ValueError("There is nothing to change. The settings are "
                             f"{', '.join(setting.name for setting in self.SETTINGS)}.")
        self.__chosen.update(accepted)
