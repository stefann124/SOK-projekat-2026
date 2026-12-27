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
 * The plugin writes no coordinates. Where a node stands and how an edge runs is decided here.
 *
 * The rest of the page follows the Main View through events on `document`, and never through
 * this file:
 *
 *   main-view:layout   the nodes have their places: at the start, and after a drag has settled
 *   main-view:zoom     another part of the graph is shown: the view moved, by { x, y, k }, or the
 *                      canvas, of { width, height }, was resized
 *   main-view:ready    everything above is done, and every handler below is in place
 *   graph:select       the node { id } was clicked
 *
 * It listens to one itself, and does not ask where it came from:
 *
 *   main-view:show     bring the point { x, y } of the graph to the middle of the canvas
 *
 * Every behaviour is a handler with a name: `.zoom` and `.tooltip` on the canvas, `.drag` and
 * `click.select` on each node. After `main-view:ready`, a script can take one off, or put its own
 * in that place, and the others keep working.
 */
"use strict";

// Deferred scripts have all run by this event, so whoever listens for what is announced below is
// already listening, in whatever order the scripts are on the page.
document.addEventListener("DOMContentLoaded", () => {
    // Layout: how long an edge would like to be, how strongly two nodes push each other away, and
    // how much space stays free around the box of a node.
    const LINK_DISTANCE = 90;
    const REPULSION = 260;
    const NODE_PADDING = 6;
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

    // The line of a directed edge stops this far from its target. The tip of the arrowhead reaches
    // that much further than the line (index.html).
    const ARROW_TIP = 1.6;
    // On a graph drawn small an arrowhead cannot be seen. The one of the edge that is pointed at is
    // at least this many pixels long.
    const HOVERED_ARROW = 11;

    // A press that moves less than this many pixels is a click and not a drag.
    const CLICK_DISTANCE = 4;
    // How far from an edge the pointer still counts as being on it.
    const LINK_REACH = 4;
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

    // An edge without one of its ends has no place to be drawn at, and would stop the layout.
    const linkElements = viewport.selectAll(".link").filter(function () {
        return nodesById.has(this.dataset.source) && nodesById.has(this.dataset.target);
    });
    const links = linkElements.nodes().map(element => ({
        element,
        source: nodesById.get(element.dataset.source),
        target: nodesById.get(element.dataset.target),
        directed: element.dataset.directed === "true",
    }));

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

    const simulation = d3.forceSimulation(nodes)
        .force("link", d3.forceLink(links).distance(LINK_DISTANCE))
        .force("charge", d3.forceManyBody().strength(-REPULSION))
        // Each node is drawn to the middle by itself. `forceCenter` only moves the graph as a
        // whole, so the parts of a disconnected one, which is what a filter often leaves, would
        // push each other further and further away.
        .force("x", d3.forceX())
        .force("y", d3.forceY())
        // Two passes on every tick: after one, a few of the larger nodes still overlap.
        .force("collide", d3.forceCollide(
            node => Math.hypot(node.width, node.height) / 2 + NODE_PADDING).iterations(2))
        .on("tick", place)
        .on("end", () => announce("main-view:layout"))
        .stop();

    // The layout settles in one go, before anything is drawn. Watching a few hundred nodes find
    // their places takes seconds, and the graph cannot be read until they do.
    simulation.tick(Math.ceil(
        Math.log(simulation.alphaMin()) / Math.log(1 - simulation.alphaDecay())));
    place();

    function place() {
        linkElements.attr("d", link => {
            const [x, y] = endOf(link, link.source);
            return `M${link.source.x},${link.source.y}L${x},${y}`;
        });
        nodeElements.attr("transform", node => `translate(${node.x},${node.y})`);
    }

    // --- the ends of the edges ----------------------------------------------
    // An edge runs between the middles of its nodes, and the nodes are painted over it. A directed
    // one stops before its target, or the arrowhead would be under it.

    // Where an edge that comes to its target from the given point ends.
    function endOf({ target, directed }, from) {
        const dx = target.x - from.x;
        const dy = target.y - from.y;
        const length = Math.hypot(dx, dy);
        if (!directed || !length) {
            return [target.x, target.y];
        }
        // Where the nodes overlap there is no room for the arrowhead. The edge then stays where it
        // starts, and does not turn around.
        const left = Math.max(0, length - ARROW_TIP
            - distanceToBorder(target.border, Math.abs(dx) / length, Math.abs(dy) / length));
        return [from.x + left * dx / length, from.y + left * dy / length];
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
        for (const link of links) {
            const distance = distanceToSegment(x, y, link.source, link.target);
            if (distance < reach) {
                reach = distance;
                nearest = link.element;
            }
        }
        return nearest;
    }

    function distanceToSegment(x, y, from, to) {
        const dx = to.x - from.x;
        const dy = to.y - from.y;
        // Where along the segment the closest point is, from 0 at its start to 1 at its end.
        const along = ((x - from.x) * dx + (y - from.y) * dy) / (dx * dx + dy * dy || 1);
        const clamped = Math.max(0, Math.min(1, along));
        return Math.hypot(x - from.x - clamped * dx, y - from.y - clamped * dy);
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
