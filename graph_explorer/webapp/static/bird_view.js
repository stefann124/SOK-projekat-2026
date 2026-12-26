/*
 * Bird View (spec 2.1.1): the whole graph, however closely the Main View looks at it, and a
 * rectangle around the part the Main View shows.
 *
 * The graph is neither drawn nor laid out a second time. The page shows the drawing of the Main
 * View again through <use>, so it looks the way the visualizer made it, and a node that is dragged
 * there moves here as well. What is left to this script is the scale at which everything fits, and
 * the rectangle.
 *
 * It knows the Main View only by its events (see main_view.js), so it does not matter who moves
 * the view or the nodes.
 */
"use strict";

(() => {
    // The graph and the rectangle together take this share of the canvas.
    const FRAME_SHARE = 0.92;

    const canvas = document.querySelector("#bird-view");
    if (!canvas || typeof d3 === "undefined") {
        return;
    }

    const drawing = document.querySelector("#drawing");
    const frame = d3.select(canvas).select(".bird-frame");

    // The box of the graph and the part of it the Main View shows, both in the units of the graph.
    let graph = null;
    let shown = null;
    // While the rectangle is dragged the scale stays as it is. Otherwise the graph would slip away
    // under the pointer as soon as the rectangle leaves it.
    let dragged = false;

    document.addEventListener("main-view:layout", () => {
        graph = drawing.getBBox();
        draw();
    });

    // The Main View puts the point p of the graph at k * p + (x, y) on its canvas. Read backwards,
    // the corner (0, 0) of that canvas is the point (-x / k, -y / k), and the canvas covers
    // width / k by height / k of the graph. So zooming out, which makes k smaller, makes the
    // rectangle larger: more of the graph is seen.
    document.addEventListener("main-view:zoom", ({ detail: { x, y, k, width, height } }) => {
        shown = { x: -x / k, y: -y / k, width: width / k, height: height / k };
        draw();
    });

    function draw() {
        if (!graph || !shown) {
            return;
        }
        // In the units of the graph as well, because the group it is in is what gets scaled.
        frame.select(".bird-window")
            .attr("x", shown.x)
            .attr("y", shown.y)
            .attr("width", shown.width)
            .attr("height", shown.height);
        if (!dragged) {
            fit();
        }
        frame.attr("visibility", null);
    }

    // Scales the group so that both the graph and the rectangle are seen whole. The rectangle is
    // mostly inside the graph and changes nothing. It matters when the Main View is zoomed far out
    // or has been moved off the graph, which is when one needs the way back.
    function fit() {
        const left = Math.min(graph.x, shown.x);
        const top = Math.min(graph.y, shown.y);
        const right = Math.max(graph.x + graph.width, shown.x + shown.width);
        const bottom = Math.max(graph.y + graph.height, shown.y + shown.height);
        const width = canvas.clientWidth;
        const height = canvas.clientHeight;

        frame.attr("transform", d3.zoomIdentity
            .translate(width / 2, height / 2)
            .scale(FRAME_SHARE * Math.min(width / (right - left), height / (bottom - top)))
            .translate(-(left + right) / 2, -(top + bottom) / 2));
    }

    // --- looking at another part --------------------------------------------
    // What is dragged is the middle of the rectangle. Pressed beside it, the middle comes to the
    // pointer. The rectangle is not moved here: the Main View is asked to show that place, and
    // says so when it does.

    d3.select(canvas).call(d3.drag()
        // The pointer is read in the units of the graph.
        .container(frame.node())
        .subject(({ x, y }) => isShown(x, y)
            ? { x: shown.x + shown.width / 2, y: shown.y + shown.height / 2 }
            : { x, y })
        .on("start drag", ({ x, y }) => {
            dragged = true;
            document.dispatchEvent(new CustomEvent("main-view:show", { detail: { x, y } }));
        })
        .on("end", () => {
            dragged = false;
            draw();
        }));

    function isShown(x, y) {
        return x >= shown.x && x <= shown.x + shown.width
            && y >= shown.y && y <= shown.y + shown.height;
    }
})();
