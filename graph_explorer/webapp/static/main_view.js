/*
 * Main View (spec 2.1.1): makes the drawing of a visualizer plugin interactive, with pan, zoom,
 * drag and drop, and the details of a node or an edge on mouseover.
 *
 * In the force layout of the exercises (10-d3, primerProdavnicaForceLayout) the script holds the
 * data and creates the elements. Here the plugin has already written the elements, and the script
 * only reads the graph back out of them, so it works the same for every visualizer. What it reads
 * is the markup contract from the README:
 *
 *   .node   data-id, data-details, and data-width and data-height, the box others stay out of
 *   .link   data-source, data-target, data-directed, data-details
 *
 * and the element of class `node-shape` in every node, whose border an arrowhead ends at.
 *
 * The plugin writes no coordinates. Where a node stands and how an edge runs is decided here: an
 * edge is a line, or a curve where the line would lie on top of another edge or have no length.
 *
 * The rest of the page follows the Main View through events on `document`, and never through
 * this file:
 *
 *   main-view:layout   the nodes have their places: at the start, after a drag has settled, and
 *                      after the graph was laid out by other settings
 *   main-view:zoom     another part of the graph is shown: the view moved, by { x, y, k }, or the
 *                      canvas, of { width, height }, was resized
 *   main-view:ready    everything above is done, and every handler below is in place
 *   graph:select       the node { id } was clicked
 *
 * It listens to two itself, and does not ask where they came from:
 *
 *   main-view:show     bring the point { x, y } of the graph to the middle of the canvas
 *   layout:change      lay the graph out again, by other values of { distance, repulsion, padding },
 *                      or of some of them
 *
 * Every behaviour is a handler with a name: `.zoom` and `.tooltip` on the canvas, `.drag` and
 * `click.select` on each node. After `main-view:ready`, a script can take one off, or put its own
 * in that place, and the others keep working.
 */
"use strict";

// Deferred scripts have all run by this event, so whoever listens for what is announced below is
// already listening, in whatever order the scripts are on the page.
document.addEventListener("DOMContentLoaded", () => {
    // How far the layout wakes up while a node is dragged, where 1 is laying it out anew. This is
    // enough for the neighbours to follow. With much more, the edges pull the whole graph together
    // for as long as the drag lasts.
    const DRAG_ALPHA = 0.05;

    const MIN_SCALE = 0.05;
    const MAX_SCALE = 8;
    // Fitted to the canvas, the graph takes this share of it, and a graph of a few nodes is not
    // blown up beyond this scale.
    const FIT_SHARE = 0.9;
    const FIT_MAX_SCALE = 1.5;
    const FIT_DURATION = 350;
    // Below this scale the nodes are drawn without their text. It is 9 to 10 units high, which is
    // then less than 6 pixels, and nobody can read that.
    const TEXT_MIN_SCALE = 0.6;

    // The line of a directed edge stops this far from its target. The tip of the arrowhead reaches
    // that much further than the line (index.html).
    const ARROW_TIP = 1.6;
    // A curve is done with bending this far from its target, so that the whole arrowhead is seen.
    const ARROW_ROOM = 12;
    // On a graph drawn small an arrowhead cannot be seen. The one of the edge that is pointed at is
    // at least this many pixels long.
    const HOVERED_ARROW = 11;

    // Edges between the same two nodes bow away from the straight line between them, by this share
    // of its length, and every further one in the same direction by as much again. Half of that is
    // how far the curve really gets. A share and not a number of units, so that two edges meet
    // their node at the same angle however long they are.
    const BEND = 0.2;
    // How far above its node a self-loop reaches. Every further one reaches that much more.
    const LOOP_REACH = 16;
    // On a large node the loop goes around the corner and not around the whole node: it starts and
    // ends at most this far from the corner.
    const LOOP_INSET = 14;
    // What an edge is drawn with, by how many points come after its start: a line, a quadratic or a
    // cubic curve.
    const COMMANDS = { 1: "L", 2: "Q", 3: "C" };

    // A press that moves less than this many pixels is a click and not a drag.
    const CLICK_DISTANCE = 4;
    // How far from an edge the pointer still counts as being on it.
    const LINK_REACH = 4;
    // So many that the longest curves of a large graph are not off by more than that.
    const CURVE_PIECES = 32;
    const TOOLTIP_OFFSET = 14;

    const canvas = document.querySelector("#main-view");
    if (!canvas) {
        return;
    }
    if (typeof d3 === "undefined") {
        document.querySelector("#d3-missing").hidden = false;
        return;
    }

    const svg = d3.select(canvas);
    const viewport = svg.select(".viewport");

    // --- the graph, read out of the markup ----------------------------------

    const nodeElements = viewport.selectAll(".node");
    const nodes = nodeElements.nodes().map(element => ({
        id: element.dataset.id,
        width: Number(element.dataset.width) || 0,
        height: Number(element.dataset.height) || 0,
    }));
    const nodesById = new Map(nodes.map(node => [node.id, node]));

    const edges = viewport.selectAll(".link").nodes()
        .map(element => ({
            element,
            source: nodesById.get(element.dataset.source),
            target: nodesById.get(element.dataset.target),
            directed: element.dataset.directed === "true",
        }))
        // An edge without one of its ends has no place to be drawn at, and would stop the layout.
        .filter(({ source, target }) => source && target);

    // Edges between the same two nodes, whichever way they run, would lie on top of each other, so
    // they are looked at together.
    const pairs = d3.group(edges,
        ({ source, target }) => JSON.stringify([source.id, target.id].sort()));
    const links = Array.from(pairs.values())
        .flatMap(pair => pair[0].directed ? apart(pair) : merged(pair));
    const linkElements = d3.selectAll(links.map(link => link.element));

    // Each edge gets a lane, counted from 1 in its own direction, or 0 for the straight line of an
    // edge that is alone. Opposite edges can be in the same lane: they bow to opposite sides.
    function apart(pair) {
        const taken = new Map();
        for (const link of pair) {
            const lane = (taken.get(link.source) ?? 0) + 1;
            taken.set(link.source, lane);
            link.lane = pair.length > 1 ? lane : 0;
        }
        return pair;
    }

    // In an undirected graph A--B and B--A are the same edge (spec 2.1.1), so there is one line for
    // both, and it tells the details of both.
    function merged([line, ...others]) {
        const details = [line, ...others].map(({ element }) => element.dataset.details);
        line.element.dataset.details = [...new Set(details)].join("\n\n");
        others.forEach(({ element }) => element.remove());
        return [{ ...line, lane: 0 }];
    }

    // From here on every element carries its node or edge, and D3 hands it to the functions below.
    nodeElements.data(nodes);
    linkElements.data(links);

    // The border of each node, measured on what the visualizer drew: a rectangle around the origin
    // with rounded corners. A circle is one too, with nothing but corners.
    nodeElements.each(function (node) {
        const shape = this.querySelector(".node-shape");
        const { width, height } = shape.getBBox();
        const rounding = shape.r || shape.rx;
        const corner = rounding ? Math.min(rounding.baseVal.value, width / 2, height / 2) : 0;
        // The line around a shape is half outside of it.
        const outline = parseFloat(getComputedStyle(shape).strokeWidth) / 2;
        node.border = {
            x: width / 2 + outline,
            y: height / 2 + outline,
            corner: corner && corner + outline,
        };
    });

    // --- layout -------------------------------------------------------------

    // Three numbers decide how crowded the graph is (spec 2.4): how long an edge would like to be,
    // how strongly two nodes push each other away, and how much space stays free around the box of a
    // node. The platform has the defaults, and the user can change them under the canvas. The page
    // writes the values in force onto the canvas, and this is the only place they are read from.

    const simulation = d3.forceSimulation(nodes)
        .force("link", d3.forceLink(links))
        .force("charge", d3.forceManyBody())
        // Each node is drawn to the middle by itself. `forceCenter` only moves the graph as a
        // whole, so the parts of a disconnected one, which is what a filter often leaves, would
        // push each other further and further away.
        .force("x", d3.forceX())
        .force("y", d3.forceY())
        // Two passes on every tick: after one, a few of the larger nodes still overlap.
        .force("collide", d3.forceCollide().iterations(2))
        .on("tick", place)
        .on("end", () => announce("main-view:layout"));
    const ticks = Math.ceil(
        Math.log(simulation.alphaMin()) / Math.log(1 - simulation.alphaDecay()));

    layOut();

    document.addEventListener("layout:change", ({ detail }) => {
        Object.assign(canvas.dataset, detail);
        layOut();
        announce("main-view:layout");
        fit(svg);
    });

    // The layout settles in one go, before anything is drawn. Watching a few hundred nodes find
    // their places takes seconds, and the graph cannot be read until they do.
    //
    // It always starts from the beginning, and not from where the nodes are. The same values then
    // give the same layout, however the user came to them: a reload does not rearrange the graph,
    // and the defaults bring back the one the page was opened with.
    function layOut() {
        const { distance, repulsion, padding } = canvas.dataset;
        // D3 works these out for every node and edge when it is given them, and not on each tick.
        simulation.force("link").distance(Number(distance));
        simulation.force("charge").strength(-repulsion);
        simulation.force("collide").radius(
            node => Math.hypot(node.width, node.height) / 2 + Number(padding));

        // D3 gives a node without a place the one it would have on a new page.
        nodes.forEach(node => Object.assign(node, { x: NaN, y: NaN, vx: NaN, vy: NaN }));
        // Two nodes on the same spot are pushed apart by random numbers. These are the ones D3 uses
        // anyway, from the first one again.
        simulation.stop().randomSource(d3.randomLcg(1)).nodes(nodes).alpha(1).tick(ticks);
        place();
    }

    function place() {
        linkElements.attr("d", link => {
            link.route = routeOf(link);
            const [start, ...others] = link.route;
            return `M${start}${COMMANDS[others.length]}${others.join(" ")}`;
        });
        nodeElements.attr("transform", node => `translate(${node.x},${node.y})`);
    }

    // --- how an edge runs ---------------------------------------------------
    // An edge runs between the middles of its nodes, and the nodes are painted over it. A directed
    // one stops before its target, or the arrowhead would be under it.

    // The points an edge is drawn by: where it starts, what it bends towards, and where it ends.
    // Without a point to bend towards it is a line, with one a quadratic curve, with two a cubic.
    function routeOf(link) {
        const { source, target, lane } = link;
        if (source === target) {
            return loopOf(link);
        }
        const start = [source.x, source.y];
        if (!lane) {
            return [start, endOf(link, start)];
        }
        // Off the middle of the line, to the right of the way the edge runs. For B->A, which runs
        // the other way, that is the other side.
        const bend = outside(target, ARROW_ROOM, [
            (source.x + target.x) / 2 - BEND * lane * (target.y - source.y),
            (source.y + target.y) / 2 + BEND * lane * (target.x - source.x),
        ]);
        return [start, bend, endOf(link, bend)];
    }

    // A self-loop goes around the upper right corner of its node, up out of it and back in from the
    // right. The label of a node, if it has one outside, is usually under it.
    function loopOf({ source: { x, y, border }, directed, lane }) {
        // In the rounded part of a corner the side would not be where the loop expects it. A circle
        // is rounded all the way, so its loop starts in the middle.
        const inset = Math.max(border.corner, Math.min(border.x, border.y, LOOP_INSET));
        const startX = x + border.x - inset;
        const startY = y - border.y + inset;
        // Of the two points a cubic curve bends towards, it gets 4/9 of the way to each. A loop
        // that is alone on its node reaches as far as the first of several.
        const out = (inset + LOOP_REACH * Math.max(1, lane)) * 9 / 4;
        return [
            [startX, startY],
            [startX, startY - out],
            [startX + out, startY],
            [directed ? x + border.x + ARROW_TIP : startX, startY],
        ];
    }

    // Where an edge that comes to its target from the given point ends.
    function endOf({ target, directed }, from) {
        if (!directed) {
            return [target.x, target.y];
        }
        const end = onTheWay(target, ARROW_TIP, from);
        // Where the nodes overlap there is no room for the arrowhead. The edge then stays at that
        // point, and does not turn around.
        return isFarther(target, end, from) ? from : end;
    }

    // The point itself, or, if it is under the node or closer to it than that, the first one on
    // the same side that is not. The middle between a small block and a large one next to it is
    // under the large one.
    function outside(node, distance, point) {
        const closest = onTheWay(node, distance, point);
        return isFarther(node, closest, point) ? closest : point;
    }

    // The point at the given distance from the border of a node, on the line from its middle
    // through the given point.
    function onTheWay({ x, y, border }, distance, [fromX, fromY]) {
        const dx = fromX - x;
        const dy = fromY - y;
        const length = Math.hypot(dx, dy);
        if (!length) {
            return [x, y];
        }
        const out = distance
            + distanceToBorder(border, Math.abs(dx) / length, Math.abs(dy) / length);
        return [x + out * dx / length, y + out * dy / length];
    }

    function isFarther({ x, y }, [ax, ay], [bx, by]) {
        return Math.hypot(ax - x, ay - y) > Math.hypot(bx - x, by - y);
    }

    // How far the border is from the middle in the direction (dx, dy) of length 1. All four quarters
    // of the shape are the same, so the direction is the one in the first of them.
    function distanceToBorder({ x, y, corner }, dx, dy) {
        const toSide = Math.min(x / dx, y / dy);
        // The corner is a part of the circle around this point.
        const cornerX = x - corner;
        const cornerY = y - corner;
        if (toSide * dx <= cornerX || toSide * dy <= cornerY) {
            return toSide;
        }
        const along = dx * cornerX + dy * cornerY;
        return along + Math.sqrt(along ** 2 - cornerX ** 2 - cornerY ** 2 + corner ** 2);
    }

    // --- pan and zoom -------------------------------------------------------

    const zoom = d3.zoom()
        .extent(() => [[0, 0], [canvas.clientWidth, canvas.clientHeight]])
        .on("zoom", ({ transform }) => {
            viewport.attr("transform", transform);
            announceView();
        });

    svg.call(zoom)
        // At the end of the zoom range D3 lets the wheel through, and the page would scroll away.
        .on("wheel", event => event.preventDefault(), { passive: false });

    d3.select("#fit").on("click", () => fit(svg.transition().duration(FIT_DURATION)));

    document.addEventListener("main-view:show",
        ({ detail }) => zoom.translateTo(svg, detail.x, detail.y));

    // A large graph is seen whole only from far away, where the text of its nodes is a grey blur over
    // the structure one is looking for (spec 2.4). So it is left out there, as in the browsers of
    // graph databases, and comes back when one zooms in. style.css does the rest. This follows the
    // event and not the zoom above, so it also works for a script that puts its own in that place.
    document.addEventListener("main-view:zoom", ({ detail: { k } }) =>
        viewport.node().classList.toggle("zoomed-out", k < TEXT_MIN_SCALE));

    // The canvas follows the size of the window. What was in its middle stays there, and more or
    // less of the graph is seen around it.
    let size = null;
    new ResizeObserver(() => {
        const { x, y, k } = d3.zoomTransform(canvas);
        zoom.translateTo(svg, (size.width / 2 - x) / k, (size.height / 2 - y) / k);
    }).observe(canvas);

    function announceView() {
        const { x, y, k } = d3.zoomTransform(canvas);
        size = { width: canvas.clientWidth, height: canvas.clientHeight };
        announce("main-view:zoom", { x, y, k, ...size });
    }

    // Shows the whole graph, in the middle of the canvas.
    function fit(target) {
        const box = viewport.node().getBBox();
        const width = canvas.clientWidth;
        const height = canvas.clientHeight;
        const scale = Math.min(FIT_MAX_SCALE,
            FIT_SHARE * Math.min(width / box.width, height / box.height));

        // However large the graph is, one can zoom out until it is seen whole.
        zoom.scaleExtent([Math.min(MIN_SCALE, scale), MAX_SCALE]);
        target.call(zoom.transform, d3.zoomIdentity
            .translate(width / 2, height / 2)
            .scale(scale)
            .translate(-(box.x + box.width / 2), -(box.y + box.height / 2)));
    }

    // --- drag and drop ------------------------------------------------------
    // The layout wakes up when the node moves and not when it is pressed, so a click stirs
    // nothing. A released node is not pinned where it was dropped: it goes back into the layout.

    let pressedAt = null;

    nodeElements.call(d3.drag()
        .clickDistance(CLICK_DISTANCE)
        .on("start", event => {
            pressedAt = [event.x, event.y];
        })
        .on("drag", (event, node) => {
            if (pressedAt) {
                const moved = Math.hypot(event.x - pressedAt[0], event.y - pressedAt[1]);
                if (moved * d3.zoomTransform(canvas).k <= CLICK_DISTANCE) {
                    return;
                }
                pressedAt = null;
                simulation.alphaTarget(DRAG_ALPHA).restart();
            }
            node.fx = event.x;
            node.fy = event.y;
        })
        .on("end", (event, node) => {
            simulation.alphaTarget(0);
            node.fx = null;
            node.fy = null;
        }));

    // --- click --------------------------------------------------------------
    // Only says which node was clicked. What a selection does is up to whoever listens.

    nodeElements.on("click.select", (event, node) => announce("graph:select", { id: node.id }));

    // --- details on mouseover -----------------------------------------------

    const tooltip = d3.select("#tooltip");
    const hoveredArrow = svg.select("#arrowhead-hovered");
    const arrowSize = Number(hoveredArrow.attr("markerWidth"));

    svg.on("mousemove.tooltip", event => {
        const node = event.target.closest(".node");
        const link = node ? null : linkNear(event);
        showDetails(event, node || link);
        highlight(link);
    });
    svg.on("mouseleave.tooltip pointerdown.tooltip wheel.tooltip", () => {
        showDetails(null, null);
        highlight(null);
    });

    // An edge is a thin line, and on a graph drawn small thinner than a pixel. Nobody can point at
    // that, so the closest edge within reach counts as the one under the pointer. The reach is
    // measured on the graph while it is drawn small, or every point would be next to some edge.
    function linkNear(event) {
        const [x, y] = d3.pointer(event, viewport.node());
        let reach = LINK_REACH / Math.max(1, d3.zoomTransform(canvas).k);
        let nearest = null;
        for (const { element, route } of links) {
            // An edge never leaves the box around its points, and most boxes are nowhere near.
            const away = [x, y].some((at, axis) => route.every(point => point[axis] > at + reach)
                || route.every(point => point[axis] < at - reach));
            if (away) {
                continue;
            }
            const distance = distanceToRoute(x, y, route);
            if (distance < reach) {
                reach = distance;
                nearest = element;
            }
        }
        return nearest;
    }

    // A curve is measured as a chain of short segments, and a line is one already.
    function distanceToRoute(x, y, route) {
        const pieces = route.length > 2 ? CURVE_PIECES : 1;
        let distance = Infinity;
        let from = route[0];
        for (let piece = 1; piece <= pieces; piece++) {
            const to = pointAlong(route, piece / pieces);
            distance = Math.min(distance, distanceToSegment(x, y, from, to));
            from = to;
        }
        return distance;
    }

    // The point at the given share of a curve, from 0 at its start to 1 at its end: between every
    // two neighbouring points the one at that share, and so on until one is left (de Casteljau).
    function pointAlong(points, share) {
        while (points.length > 1) {
            points = d3.pairs(points, ([ax, ay], [bx, by]) =>
                [ax + share * (bx - ax), ay + share * (by - ay)]);
        }
        return points[0];
    }

    function distanceToSegment(x, y, [fromX, fromY], [toX, toY]) {
        const dx = toX - fromX;
        const dy = toY - fromY;
        // Where along the segment the closest point is, from 0 at its start to 1 at its end.
        const along = ((x - fromX) * dx + (y - fromY) * dy) / (dx * dx + dy * dy || 1);
        const clamped = Math.max(0, Math.min(1, along));
        return Math.hypot(x - fromX - clamped * dx, y - fromY - clamped * dy);
    }

    function highlight(link) {
        viewport.select(".link.hovered").classed("hovered", false);
        if (link) {
            link.classList.add("hovered");
            const size = Math.max(arrowSize, HOVERED_ARROW / d3.zoomTransform(canvas).k);
            hoveredArrow.attr("markerWidth", size).attr("markerHeight", size);
        }
    }

    function showDetails(event, element) {
        const details = element && element.dataset.details;
        tooltip.property("hidden", !details);
        if (!details) {
            return;
        }
        // As text and not as HTML, because the values come from the user's document.
        tooltip.text(details);

        // Right of the pointer and under it, or on the other side where that would leave the
        // window.
        const { width, height } = tooltip.node().getBoundingClientRect();
        const page = document.documentElement;
        const beside = (at, size, limit) => at + TOOLTIP_OFFSET + size <= limit
            ? at + TOOLTIP_OFFSET
            : Math.max(0, at - TOOLTIP_OFFSET - size);
        tooltip
            .style("left", `${beside(event.clientX, width, page.clientWidth)}px`)
            .style("top", `${beside(event.clientY, height, page.clientHeight)}px`);
    }

    // --- the first draw -----------------------------------------------------

    function announce(name, detail) {
        document.dispatchEvent(new CustomEvent(name, { detail }));
    }

    announce("main-view:layout");
    fit(svg);
    viewport.attr("visibility", null);
    announce("main-view:ready");
});
