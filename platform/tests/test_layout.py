import unittest

from graph_explorer.platform.use_cases import LayoutSettings


def in_force(settings: LayoutSettings) -> dict:
    """
    :return: The value a graph is laid out by, for every setting by its name.
    """
    return {setting.name: value for setting, value in settings.controls}


DEFAULTS = {"distance": 90, "repulsion": 260, "padding": 6}


class TestSettings(unittest.TestCase):

    def test_the_defaults_are_in_force_until_something_is_chosen(self):
        settings = LayoutSettings()

        self.assertEqual(in_force(settings), DEFAULTS)
        self.assertEqual(settings.chosen, {})

    def test_every_default_is_a_position_of_its_slider(self):
        # A slider only stops at minimum + n * step. A default between two stops would be
        # moved as soon as the page shows it, and could not be brought back.
        for setting in LayoutSettings.SETTINGS:
            with self.subTest(setting=setting.name):
                stops = range(setting.minimum, setting.maximum + 1, setting.step)
                self.assertIn(setting.default, stops)
                self.assertIn(setting.maximum, stops)

    def test_the_controls_are_in_order_and_carry_the_value_in_force(self):
        controls = LayoutSettings({"padding": 20}).controls

        self.assertEqual([setting for setting, _ in controls], list(LayoutSettings.SETTINGS))
        self.assertEqual([value for _, value in controls], [90, 260, 20])


class TestChoose(unittest.TestCase):

    def setUp(self):
        self.settings = LayoutSettings()

    def test_a_choice_replaces_only_its_own_default(self):
        self.settings.choose({"distance": "200"})

        self.assertEqual(in_force(self.settings), {**DEFAULTS, "distance": 200})
        self.assertEqual(self.settings.chosen, {"distance": 200})

    def test_choices_add_up_and_the_last_one_counts(self):
        self.settings.choose({"distance": "200", "padding": "10"})
        self.settings.choose({"repulsion": "1000"})
        self.settings.choose({"distance": "300"})

        self.assertEqual(self.settings.chosen, {"distance": 300, "repulsion": 1000, "padding": 10})

    def test_the_value_of_a_default_can_be_chosen_as_well(self):
        # The user who picked it does not want it to change with the default.
        self.settings.choose({"distance": "90"})

        self.assertEqual(self.settings.chosen, {"distance": 90})

    def test_both_ends_of_a_range_are_allowed(self):
        for setting in LayoutSettings.SETTINGS:
            for value in (setting.minimum, setting.maximum):
                with self.subTest(setting=setting.name, value=value):
                    self.settings.choose({setting.name: str(value)})
                    self.assertEqual(self.settings.chosen[setting.name], value)

    def test_a_value_outside_of_the_range_is_refused(self):
        for setting in LayoutSettings.SETTINGS:
            for value in (setting.minimum - 1, setting.maximum + 1):
                with self.subTest(setting=setting.name, value=value):
                    with self.assertRaisesRegex(
                            ValueError, f"The {setting.label} has to be between "
                                        f"{setting.minimum} and {setting.maximum}, and {value} "):
                        self.settings.choose({setting.name: str(value)})
        self.assertEqual(self.settings.chosen, {})

    def test_what_is_not_a_whole_number_is_refused(self):
        for value in ("far", "", "50.5", 50.5, "nan", None, True, ["50"]):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "The edge length has to be a whole number"):
                    self.settings.choose({"distance": value})
        self.assertEqual(self.settings.chosen, {})

    def test_one_bad_value_and_none_is_taken(self):
        with self.assertRaises(ValueError):
            self.settings.choose({"distance": "200", "padding": "-1"})

        self.assertEqual(self.settings.chosen, {})

    def test_other_fields_of_a_request_are_ignored(self):
        self.settings.choose({"csrfmiddlewaretoken": "x", "padding": "10"})

        self.assertEqual(self.settings.chosen, {"padding": 10})

    def test_a_request_without_any_setting_is_refused(self):
        for fields in ({}, {"csrfmiddlewaretoken": "x"}):
            with self.subTest(fields=fields):
                with self.assertRaisesRegex(ValueError, "distance, repulsion, padding"):
                    self.settings.choose(fields)


class TestKeptChoice(unittest.TestCase):
    """
    What the session kept comes back through the constructor, on every page.
    """

    def test_it_is_in_force_again(self):
        settings = LayoutSettings(LayoutSettings({"distance": 300}).chosen)

        self.assertEqual(in_force(settings), {**DEFAULTS, "distance": 300})
        self.assertEqual(settings.chosen, {"distance": 300})

    def test_what_is_no_longer_allowed_is_dropped(self):
        settings = LayoutSettings({"distance": 99999, "repulsion": "much", "padding": 10, "gone": 1})

        self.assertEqual(settings.chosen, {"padding": 10})
        self.assertEqual(in_force(settings), {**DEFAULTS, "padding": 10})

    def test_changing_what_was_handed_out_changes_nothing(self):
        kept = {"distance": 300}
        settings = LayoutSettings(kept)
        settings.chosen["padding"] = 40
        settings.choose({"distance": "400"})

        self.assertEqual(settings.chosen, {"distance": 400})
        self.assertEqual(kept, {"distance": 300})


if __name__ == "__main__":
    unittest.main()
