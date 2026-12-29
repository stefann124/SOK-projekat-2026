/*
 * The controls under the Main View (spec 2.4): how long an edge would like to be, how strongly the
 * nodes push each other away, and how much space stays free around a node.
 *
 * Nothing is laid out here. This script says what the user changed, and the Main View does the rest:
 *
 *   layout:change   the settings that changed, by name, e.g. { distance: 200 }
 *
 * A change is announced when the slider is released and not while it moves. Laying out a thousand
 * edges takes most of a second, so a layout for every step on the way would hold the slider back.
 * Until then only the number next to it follows.
 *
 * The platform is told as well, and keeps the change for this session. Every other action brings a
 * new page, which is then laid out by the kept values and not by the defaults.
 */
"use strict";

(() => {
    const form = document.querySelector("#layout-controls");
    if (!form) {
        return;
    }
    const sliders = form.querySelectorAll("input[type=range]");

    sliders.forEach(slider => {
        slider.addEventListener("input", () => show(slider));
        slider.addEventListener("change", () => {
            announce({ [slider.name]: Number(slider.value) });
            keep(slider.name, slider.value);
        });
    });

    // The platform forgets the choice, and does not keep the defaults as a new one. So a setting
    // follows its default from here on, even if the default changes.
    form.querySelector("button").addEventListener("click", () => {
        sliders.forEach(slider => {
            slider.value = slider.dataset.default;
            show(slider);
        });
        announce(Object.fromEntries(
            Array.from(sliders, ({ name, value }) => [name, Number(value)])));
        keep("reset", "1");
    });

    function show(slider) {
        slider.parentElement.querySelector("output").textContent = slider.value;
    }

    // The page stands still while the graph is laid out, so it first has to say that it is working.
    // What is asked for in a frame callback runs before the browser paints, and a timeout set there
    // after it. The changes that come until then are laid out together.
    let waiting = null;

    function announce(changes) {
        if (waiting) {
            Object.assign(waiting, changes);
            return;
        }
        waiting = changes;
        form.classList.add("busy");
        requestAnimationFrame(() => setTimeout(() => {
            const detail = waiting;
            waiting = null;
            document.dispatchEvent(new CustomEvent("layout:change", { detail }));
            form.classList.remove("busy");
        }));
    }

    // One at a time and in order. The platform reads the session, changes it and writes it back, so
    // of two changes sent together the one written first would be lost.
    let sent = Promise.resolve();

    function keep(name, value) {
        sent = sent.then(() => send(name, value)).catch(({ message }) =>
            console.warn(`The change of the layout is not kept for the next page. ${message}`));
    }

    async function send(name, value) {
        const token = form.elements.csrfmiddlewaretoken.value;
        const response = await fetch(form.action, {
            method: "POST",
            body: new URLSearchParams({ csrfmiddlewaretoken: token, [name]: value }),
            // The request outlives the page, for the user who moves a slider and then loads another
            // graph straight away.
            keepalive: true,
        });
        if (!response.ok) {
            throw new Error(await response.text());
        }
    }
})();
