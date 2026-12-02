/**
 * Interactive SVG Vector Canvas + Raster Image Marker Canvas
 */
window.SchemCanvas = (() => {
  const SVG_NS = "http://www.w3.org/2000/svg";

  function createController(opts) {
    const svg = document.getElementById("vector-canvas");
    const viewportG = document.getElementById("viewport-group");
    const wiresLayer = document.getElementById("wires-layer");
    const nodesLayer = document.getElementById("nodes-layer");
    const markersLayer = document.getElementById("markers-layer");
    const tempLayer = document.getElementById("temp-layer");

    const rasterImg = document.getElementById("raster-img");
    const rasterOverlay = document.getElementById("raster-overlay");

    let doc = null;
    let markers = [];
    let tool = "select";
    let selectedNodeId = null;
    let highlightedNodeIds = new Set();
    let pan = { x: 0, y: 0, zoom: 1 };
    let dragState = null;
    let wireStart = null;

    function snap(val) {
      return Math.round(val / 20) * 20;
    }

    function clientToSvg(clientX, clientY) {
      const rect = svg.getBoundingClientRect();
      const vb = svg.viewBox.baseVal;
      const sx = ((clientX - rect.left) / rect.width) * vb.width;
      const sy = ((clientY - rect.top) / rect.height) * vb.height;
      return {
        x: (sx - pan.x) / pan.zoom,
        y: (sy - pan.y) / pan.zoom,
      };
    }

    function updateTransform() {
      viewportG.setAttribute("transform", `translate(${pan.x}, ${pan.y}) scale(${pan.zoom})`);
    }

    function computeTargetsForMarker(m) {
      if (!doc) return { nodeIds: [], wireIds: [] };
      const nodeIds = [];
      if (m.kind === "point") {
        let best = null;
        let bestDist = Infinity;
        for (const n of doc.nodes) {
          const d = Math.hypot(n.x - m.x, n.y - m.y);
          if (d < bestDist) {
            bestDist = d;
            best = n;
          }
        }
        if (best && bestDist <= 110) nodeIds.push(best.id);
      } else if (m.kind === "box") {
        const x1 = Math.min(m.x, m.x + m.width);
        const x2 = Math.max(m.x, m.x + m.width);
        const y1 = Math.min(m.y, m.y + m.height);
        const y2 = Math.max(m.y, m.y + m.height);
        for (const n of doc.nodes) {
          if (n.x >= x1 - 30 && n.x <= x2 + 30 && n.y >= y1 - 30 && n.y <= y2 + 30) {
            nodeIds.push(n.id);
          }
        }
      } else if (m.kind === "lasso" && m.points.length) {
        const xs = m.points.map((p) => p[0]);
        const ys = m.points.map((p) => p[1]);
        const x1 = Math.min(...xs), x2 = Math.max(...xs);
        const y1 = Math.min(...ys), y2 = Math.max(...ys);
        for (const n of doc.nodes) {
          if (n.x >= x1 - 30 && n.x <= x2 + 30 && n.y >= y1 - 30 && n.y <= y2 + 30) {
            nodeIds.push(n.id);
          }
        }
      }
      return { nodeIds, wireIds: [] };
    }

    function render() {
      if (!doc) return;
      wiresLayer.innerHTML = "";
      nodesLayer.innerHTML = "";
      markersLayer.innerHTML = "";
      tempLayer.innerHTML = "";

      const nodeMap = new Map(doc.nodes.map((n) => [n.id, n]));

      // Draw wires
      for (const w of doc.wires) {
        const fn = nodeMap.get(w.from_node);
        const tn = nodeMap.get(w.to_node);
        if (!fn || !tn) continue;
        const p1 = SchemSymbols.pinAbsPos(fn, w.from_pin);
        const p2 = SchemSymbols.pinAbsPos(tn, w.to_pin);
        const midX = (p1.x + p2.x) / 2;
        const d = `M ${p1.x} ${p1.y} L ${midX} ${p1.y} L ${midX} ${p2.y} L ${p2.x} ${p2.y}`;
        const path = document.createElementNS(SVG_NS, "path");
        path.setAttribute("d", d);
        path.setAttribute("class", `wire-path ${w.style || "solid"}`);
        if (doc.mode === "block") {
          path.setAttribute("marker-end", "url(#arrow-head)");
        }
        path.addEventListener("dblclick", (e) => {
          e.stopPropagation();
          if (confirm(`Delete wire ${w.id}?`)) {
            doc.wires = doc.wires.filter((x) => x.id !== w.id);
            render();
            opts.onDocChanged?.();
          }
        });
        wiresLayer.appendChild(path);

        if (w.label || w.net) {
          const txt = document.createElementNS(SVG_NS, "text");
          txt.setAttribute("x", midX);
          txt.setAttribute("y", (p1.y + p2.y) / 2 - 7);
          txt.setAttribute("text-anchor", "middle");
          txt.setAttribute("class", "sym-text-value");
          txt.textContent = w.label || w.net;
          wiresLayer.appendChild(txt);
        }
      }

      // Draw nodes
      for (const n of doc.nodes) {
        const g = document.createElementNS(SVG_NS, "g");
        const isSel = n.id === selectedNodeId || highlightedNodeIds.has(n.id);
        g.setAttribute("class", `node-group ${isSel ? "selected" : ""}`);
        g.setAttribute("transform", `translate(${n.x}, ${n.y})`);

        const bw = n.width || 110;
        const bh = n.height || 70;
        const ring = document.createElementNS(SVG_NS, "rect");
        ring.setAttribute("class", "selection-ring");
        ring.setAttribute("x", -bw / 2 - 8);
        ring.setAttribute("y", -bh / 2 - 8);
        ring.setAttribute("width", bw + 16);
        ring.setAttribute("height", bh + 16);
        ring.setAttribute("rx", 8);
        g.appendChild(ring);

        if (n.id === selectedNodeId) {
          const rh = document.createElementNS(SVG_NS, "g");
          rh.setAttribute("class", "rotate-handle");
          rh.setAttribute("transform", `translate(${bw / 2 + 8}, ${-bh / 2 - 8})`);
          rh.innerHTML = `<circle r="10"/><text x="0" y="4" text-anchor="middle">⟳</text><title>Rotate 90° (R)</title>`;
          rh.addEventListener("mousedown", (ev) => {
            ev.stopPropagation();
            n.rotation = ((n.rotation || 0) + 90) % 360;
            render();
            opts.onSelectNode?.(n);
            opts.onDocChanged?.();
          });
          g.appendChild(rh);
        }

        const bodyG = document.createElementNS(SVG_NS, "g");
        bodyG.setAttribute("transform", `rotate(${n.rotation || 0})`);
        bodyG.innerHTML = SchemSymbols.renderSymbolBody(n, doc.standard || "IEEE");
        g.appendChild(bodyG);

        // Labels (always upright)
        const isBoxLike =
          doc.mode === "block" || n.kind === "ic_mcu" || n.kind === "gate_driver";
        if (n.kind !== "summing") {
          const lbl = document.createElementNS(SVG_NS, "text");
          lbl.setAttribute("class", "sym-text-label");
          lbl.setAttribute("text-anchor", "middle");
          lbl.setAttribute("x", 0);
          lbl.setAttribute("y", isBoxLike ? (n.value ? -5 : 4) : -32);
          lbl.textContent = n.label || n.id;
          g.appendChild(lbl);

          if (n.value) {
            const val = document.createElementNS(SVG_NS, "text");
            val.setAttribute("class", "sym-text-value");
            val.setAttribute("text-anchor", "middle");
            val.setAttribute("x", 0);
            val.setAttribute("y", isBoxLike ? 13 : 36);
            val.textContent = n.value;
            g.appendChild(val);
          }
        }

        // Pins
        const pins = n.pins && n.pins.length ? n.pins : SchemSymbols.defaultPins(n.kind, n.width, n.height);
        n.pins = pins;
        for (const p of pins) {
          const rad = ((n.rotation || 0) * Math.PI) / 180;
          const px = p.dx * Math.cos(rad) - p.dy * Math.sin(rad);
          const py = p.dx * Math.sin(rad) + p.dy * Math.cos(rad);
          const dot = document.createElementNS(SVG_NS, "circle");
          dot.setAttribute("class", "pin-dot");
          dot.setAttribute("cx", px);
          dot.setAttribute("cy", py);
          dot.setAttribute("r", 4.5);
          dot.addEventListener("mousedown", (ev) => {
            if (tool !== "wire") return;
            ev.stopPropagation();
            if (!wireStart) {
              wireStart = { nodeId: n.id, pinId: p.id, x: n.x + px, y: n.y + py };
            } else {
              if (wireStart.nodeId !== n.id) {
                doc.wires.push({
                  id: `W${doc.wires.length + 1}_${Date.now() % 1000}`,
                  from_node: wireStart.nodeId,
                  from_pin: wireStart.pinId,
                  to_node: n.id,
                  to_pin: p.id,
                  label: "",
                  net: "",
                  style: "solid",
                });
                opts.onDocChanged?.();
              }
              wireStart = null;
              render();
            }
          });
          g.appendChild(dot);
        }

        g.addEventListener("mousedown", (ev) => {
          if (tool === "select") {
            ev.stopPropagation();
            selectedNodeId = n.id;
            const pt = clientToSvg(ev.clientX, ev.clientY);
            dragState = { type: "node", node: n, offX: pt.x - n.x, offY: pt.y - n.y };
            opts.onSelectNode?.(n);
            render();
          }
        });

        g.addEventListener("dblclick", (ev) => {
          ev.stopPropagation();
          const nextLbl = prompt("Label / Designator:", n.label);
          if (nextLbl !== null) {
            n.label = nextLbl;
            const nextVal = prompt("Value / Spec:", n.value || "");
            if (nextVal !== null) n.value = nextVal;
            render();
            opts.onSelectNode?.(n);
            opts.onDocChanged?.();
          }
        });

        nodesLayer.appendChild(g);
      }

      // Draw spatial markers
      markers.forEach((m, idx) => {
        if (m.kind === "point") {
          const c = document.createElementNS(SVG_NS, "circle");
          c.setAttribute("cx", m.x);
          c.setAttribute("cy", m.y);
          c.setAttribute("r", 14);
          c.setAttribute("class", "marker-pin-badge");
          markersLayer.appendChild(c);

          const t = document.createElementNS(SVG_NS, "text");
          t.setAttribute("x", m.x);
          t.setAttribute("y", m.y + 4);
          t.setAttribute("text-anchor", "middle");
          t.setAttribute("fill", "#090e1a");
          t.setAttribute("font-size", "11");
          t.setAttribute("font-weight", "bold");
          t.textContent = `P${idx + 1}`;
          markersLayer.appendChild(t);
        } else if (m.kind === "box") {
          const r = document.createElementNS(SVG_NS, "rect");
          r.setAttribute("x", Math.min(m.x, m.x + m.width));
          r.setAttribute("y", Math.min(m.y, m.y + m.height));
          r.setAttribute("width", Math.abs(m.width));
          r.setAttribute("height", Math.abs(m.height));
          r.setAttribute("rx", 6);
          r.setAttribute("class", "marker-shape");
          markersLayer.appendChild(r);
        } else if (m.kind === "lasso" && m.points.length > 1) {
          const poly = document.createElementNS(SVG_NS, "polygon");
          poly.setAttribute("points", m.points.map((p) => p.join(",")).join(" "));
          poly.setAttribute("class", "marker-shape");
          markersLayer.appendChild(poly);
        }
      });

      updateTransform();
      opts.onStatsUpdate?.(doc);
    }

    // Mouse handlers for SVG canvas
    svg.addEventListener("mousedown", (ev) => {
      const pt = clientToSvg(ev.clientX, ev.clientY);
      if (tool === "pan") {
        dragState = { type: "pan", startX: ev.clientX, startY: ev.clientY, origPanX: pan.x, origPanY: pan.y };
        return;
      }
      if (tool === "mark_point") {
        const m = { kind: "point", id: `M${markers.length + 1}`, x: pt.x, y: pt.y, width: 0, height: 0, points: [] };
        const res = computeTargetsForMarker(m);
        m.target_node_ids = res.nodeIds;
        markers.push(m);
        render();
        opts.onMarkersChanged?.(markers);
        return;
      }
      if (tool === "mark_box") {
        dragState = { type: "mark_box", x0: pt.x, y0: pt.y, x1: pt.x, y1: pt.y };
        return;
      }
      if (tool === "mark_lasso") {
        dragState = { type: "mark_lasso", points: [[pt.x, pt.y]] };
        return;
      }
      if (tool === "select") {
        selectedNodeId = null;
        highlightedNodeIds.clear();
        opts.onSelectNode?.(null);
        render();
      }
    });

    window.addEventListener("mousemove", (ev) => {
      if (!dragState) return;
      if (dragState.type === "node") {
        const pt = clientToSvg(ev.clientX, ev.clientY);
        dragState.node.x = snap(pt.x - dragState.offX);
        dragState.node.y = snap(pt.y - dragState.offY);
        render();
      } else if (dragState.type === "pan") {
        pan.x = dragState.origPanX + (ev.clientX - dragState.startX);
        pan.y = dragState.origPanY + (ev.clientY - dragState.startY);
        updateTransform();
      } else if (dragState.type === "mark_box") {
        const pt = clientToSvg(ev.clientX, ev.clientY);
        dragState.x1 = pt.x;
        dragState.y1 = pt.y;
        tempLayer.innerHTML = `<rect class="marker-shape" x="${Math.min(dragState.x0, pt.x)}" y="${Math.min(dragState.y0, pt.y)}" width="${Math.abs(pt.x - dragState.x0)}" height="${Math.abs(pt.y - dragState.y0)}" rx="6"/>`;
      } else if (dragState.type === "mark_lasso") {
        const pt = clientToSvg(ev.clientX, ev.clientY);
        dragState.points.push([pt.x, pt.y]);
        tempLayer.innerHTML = `<polyline class="marker-shape" points="${dragState.points.map((p) => p.join(",")).join(" ")}"/>`;
      }
    });

    window.addEventListener("mouseup", () => {
      if (!dragState) return;
      if (dragState.type === "node") {
        opts.onDocChanged?.();
      } else if (dragState.type === "mark_box") {
        const w = dragState.x1 - dragState.x0;
        const h = dragState.y1 - dragState.y0;
        if (Math.abs(w) > 10 && Math.abs(h) > 10) {
          const m = {
            kind: "box",
            id: `M${markers.length + 1}`,
            x: Math.min(dragState.x0, dragState.x1),
            y: Math.min(dragState.y0, dragState.y1),
            width: Math.abs(w),
            height: Math.abs(h),
            points: [],
          };
          m.target_node_ids = computeTargetsForMarker(m).nodeIds;
          markers = [m]; // Keep latest area box clean and focused
          opts.onMarkersChanged?.(markers);
        }
        render();
      } else if (dragState.type === "mark_lasso") {
        if (dragState.points.length > 3) {
          const m = {
            kind: "lasso",
            id: `M${markers.length + 1}`,
            x: dragState.points[0][0],
            y: dragState.points[0][1],
            width: 0,
            height: 0,
            points: dragState.points,
          };
          m.target_node_ids = computeTargetsForMarker(m).nodeIds;
          markers = [m];
          opts.onMarkersChanged?.(markers);
        }
        render();
      }
      dragState = null;
    });

    svg.addEventListener(
      "wheel",
      (ev) => {
        ev.preventDefault();
        const factor = ev.deltaY < 0 ? 1.1 : 0.9;
        pan.zoom = Math.max(0.35, Math.min(3.0, pan.zoom * factor));
        updateTransform();
      },
      { passive: false }
    );

    // Raster overlay marking (Point / Box / Brush)
    let rDrag = null;
    let rasterMarkers = [];

    function syncRasterOverlaySize() {
      if (!rasterImg.naturalWidth) return;
      rasterOverlay.width = rasterImg.clientWidth;
      rasterOverlay.height = rasterImg.clientHeight;
      drawRasterMarkers();
    }
    rasterImg.addEventListener("load", syncRasterOverlaySize);
    window.addEventListener("resize", syncRasterOverlaySize);

    function drawRasterMarkers() {
      const ctx = rasterOverlay.getContext("2d");
      ctx.clearRect(0, 0, rasterOverlay.width, rasterOverlay.height);
      rasterMarkers.forEach((m, i) => {
        ctx.strokeStyle = "#f59e0b";
        ctx.fillStyle = "rgba(245, 158, 11, 0.25)";
        ctx.lineWidth = 2.5;
        if (m.kind === "point") {
          ctx.beginPath();
          ctx.arc(m.x, m.y, 12, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
          ctx.fillStyle = "#fff";
          ctx.font = "bold 11px sans-serif";
          ctx.fillText(`P${i + 1}`, m.x - 7, m.y + 4);
        } else if (m.kind === "box") {
          ctx.setLineDash([6, 4]);
          ctx.fillRect(m.x, m.y, m.width, m.height);
          ctx.strokeRect(m.x, m.y, m.width, m.height);
          ctx.setLineDash([]);
        } else if (m.kind === "lasso" && m.points.length) {
          ctx.beginPath();
          m.points.forEach((p, idx) => (idx === 0 ? ctx.moveTo(p[0], p[1]) : ctx.lineTo(p[0], p[1])));
          ctx.closePath();
          ctx.fill();
          ctx.stroke();
        }
      });
    }

    rasterOverlay.addEventListener("mousedown", (ev) => {
      const rect = rasterOverlay.getBoundingClientRect();
      const x = ev.clientX - rect.left;
      const y = ev.clientY - rect.top;
      if (tool === "mark_point") {
        rasterMarkers.push({ kind: "point", id: `RM${rasterMarkers.length + 1}`, x, y, width: 0, height: 0, points: [] });
        drawRasterMarkers();
        opts.onMarkersChanged?.(rasterMarkers);
      } else if (tool === "mark_box") {
        rDrag = { kind: "box", x0: x, y0: y };
      } else if (tool === "mark_lasso") {
        rDrag = { kind: "lasso", points: [[x, y]] };
      }
    });

    rasterOverlay.addEventListener("mousemove", (ev) => {
      if (!rDrag) return;
      const rect = rasterOverlay.getBoundingClientRect();
      const x = ev.clientX - rect.left;
      const y = ev.clientY - rect.top;
      if (rDrag.kind === "box") {
        rasterMarkers = [{ kind: "box", id: "RM1", x: Math.min(rDrag.x0, x), y: Math.min(rDrag.y0, y), width: Math.abs(x - rDrag.x0), height: Math.abs(y - rDrag.y0), points: [] }];
      } else if (rDrag.kind === "lasso") {
        rDrag.points.push([x, y]);
        rasterMarkers = [{ kind: "lasso", id: "RM1", x: rDrag.points[0][0], y: rDrag.points[0][1], width: 0, height: 0, points: rDrag.points }];
      }
      drawRasterMarkers();
    });

    window.addEventListener("mouseup", () => {
      if (!rDrag) return;
      rDrag = null;
      opts.onMarkersChanged?.(rasterMarkers);
    });

    function buildRasterMaskDataUrl() {
      if (!rasterImg.naturalWidth || !rasterMarkers.length) return null;
      const c = document.createElement("canvas");
      c.width = rasterImg.naturalWidth;
      c.height = rasterImg.naturalHeight;
      const ctx = c.getContext("2d");
      const sx = c.width / (rasterOverlay.width || c.width);
      const sy = c.height / (rasterOverlay.height || c.height);
      ctx.fillStyle = "rgba(0,0,0,1)";
      ctx.fillRect(0, 0, c.width, c.height);
      // OpenAI/Gemini mask: transparent/white area = editable region
      ctx.globalCompositeOperation = "destination-out";
      ctx.fillStyle = "rgba(255,255,255,1)";
      for (const m of rasterMarkers) {
        if (m.kind === "point") {
          ctx.beginPath();
          ctx.arc(m.x * sx, m.y * sy, 36 * sx, 0, Math.PI * 2);
          ctx.fill();
        } else if (m.kind === "box") {
          ctx.fillRect(m.x * sx, m.y * sy, m.width * sx, m.height * sy);
        } else if (m.kind === "lasso" && m.points.length) {
          ctx.beginPath();
          m.points.forEach((p, idx) => (idx === 0 ? ctx.moveTo(p[0] * sx, p[1] * sy) : ctx.lineTo(p[0] * sx, p[1] * sy)));
          ctx.closePath();
          ctx.fill();
        }
      }
      return c.toDataURL("image/png");
    }

    function exportSvgMarkup() {
      const clone = svg.cloneNode(true);
      clone.querySelector("#markers-layer")?.replaceChildren();
      clone.querySelector("#temp-layer")?.replaceChildren();
      const styles = getComputedStyle(document.body);
      const styleTag = document.createElementNS(SVG_NS, "style");
      styleTag.textContent = `
        svg { background: ${styles.getPropertyValue("--canvas-bg")}; }
        .sym-stroke { stroke: ${styles.getPropertyValue("--stroke-fg")}; fill: none; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
        .sym-fill { fill: ${styles.getPropertyValue("--node-fill")}; stroke: ${styles.getPropertyValue("--stroke-fg")}; stroke-width: 2; }
        .sym-accent { fill: ${styles.getPropertyValue("--node-fill")}; stroke: ${styles.getPropertyValue("--stroke-accent")}; stroke-width: 2; }
        .sym-text-label { fill: ${styles.getPropertyValue("--label-color")}; font-family: sans-serif; font-size: 12px; font-weight: 700; }
        .sym-text-value { fill: ${styles.getPropertyValue("--value-color")}; font-family: sans-serif; font-size: 11px; }
        .wire-path { fill: none; stroke: ${styles.getPropertyValue("--wire-color")}; stroke-width: 2; }
        .wire-path.dashed { stroke-dasharray: 6 4; }
        .pin-dot, .selection-ring { display: none; }
      `;
      clone.prepend(styleTag);
      return new XMLSerializer().serializeToString(clone);
    }

    async function snapshotPngDataUrl() {
      const markup = exportSvgMarkup();
      const blob = new Blob([markup], { type: "image/svg+xml;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const img = new Image();
      return await new Promise((resolve) => {
        img.onload = () => {
          const c = document.createElement("canvas");
          c.width = 1200;
          c.height = 760;
          c.getContext("2d").drawImage(img, 0, 0);
          URL.revokeObjectURL(url);
          resolve(c.toDataURL("image/png"));
        };
        img.onerror = () => resolve(null);
        img.src = url;
      });
    }

    return {
      setDocument(newDoc) {
        doc = newDoc;
        selectedNodeId = null;
        highlightedNodeIds.clear();
        render();
      },
      getDocument: () => doc,
      setTool(t) {
        tool = t;
        wireStart = null;
        document.body.classList.toggle("wiring-mode", t === "wire");
      },
      getMarkers: () => (doc && doc.mode ? markers : rasterMarkers),
      getActiveMarkers: (mode) => (mode === "image" ? rasterMarkers : markers),
      clearMarkers() {
        markers = [];
        rasterMarkers = [];
        render();
        drawRasterMarkers();
        opts.onMarkersChanged?.([]);
      },
      highlightNodes(ids) {
        highlightedNodeIds = new Set(ids || []);
        render();
      },
      fitView() {
        pan = { x: 0, y: 0, zoom: 1 };
        updateTransform();
      },
      getSelectedNode() {
        if (!doc || !selectedNodeId) return null;
        return doc.nodes.find((n) => n.id === selectedNodeId) || null;
      },
      rotateSelected(deg = 90) {
        if (!doc || !selectedNodeId) return null;
        const node = doc.nodes.find((n) => n.id === selectedNodeId);
        if (!node) return null;
        node.rotation = ((node.rotation || 0) + deg + 360) % 360;
        render();
        opts.onSelectNode?.(node);
        opts.onDocChanged?.();
        return node;
      },
      deleteSelected() {
        if (!doc || !selectedNodeId) return false;
        const id = selectedNodeId;
        doc.nodes = doc.nodes.filter((x) => x.id !== id);
        doc.wires = doc.wires.filter((w) => w.from_node !== id && w.to_node !== id);
        selectedNodeId = null;
        render();
        opts.onSelectNode?.(null);
        opts.onDocChanged?.();
        return true;
      },
      addNode(stencil) {
        if (!doc) return;
        const nid = `N${doc.nodes.length + 1}`;
        const label = stencil.prefix === "GND" || stencil.prefix === "VCC"
          ? stencil.prefix
          : `${stencil.prefix}${doc.nodes.length + 1}`;
        const node = {
          id: nid,
          kind: stencil.kind,
          label,
          value: stencil.value,
          x: snap(360 + (doc.nodes.length % 5) * 80),
          y: snap(200 + (doc.nodes.length % 4) * 70),
          rotation: 0,
          width: stencil.kind === "summing" ? 56 : doc.mode === "block" ? 150 : 120,
          height: stencil.kind === "summing" ? 56 : doc.mode === "block" ? 68 : 64,
          pins: SchemSymbols.defaultPins(stencil.kind, doc.mode === "block" ? 150 : 120, doc.mode === "block" ? 68 : 64),
          meta: {},
        };
        doc.nodes.push(node);
        selectedNodeId = node.id;
        render();
        opts.onSelectNode?.(node);
        opts.onDocChanged?.();
      },
      render,
      exportSvgMarkup,
      snapshotPngDataUrl,
      buildRasterMaskDataUrl,
      syncRasterOverlaySize,
    };
  }

  return { createController };
})();
