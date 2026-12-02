/**
 * SchemCraft Studio Main Application Controller
 */
(() => {
  const PRESETS = {
    circuit: [
      { title: "Buck Converter (24V → 5V)", sub: "MOSFET, inductor, Schottky/sync, PWM driver", prompt: "Design a synchronous buck converter 24V to 5V 3A with PWM gate driver" },
      { title: "Boost Converter (12V → 24V)", sub: "Step-up DC-DC converter power stage", prompt: "Design a 12V to 24V boost converter with MOSFET and Schottky diode" },
      { title: "Op-Amp Amplifier", sub: "Non-inverting / inverting LM358 stage", prompt: "Non-inverting op-amp amplifier with gain 11 and load resistor" },
      { title: "ESP32 MOSFET Relay Driver", sub: "GPIO gate resistor, pull-down, flyback diode", prompt: "ESP32 low-side MOSFET relay driver with flyback diode and decoupling" },
      { title: "RC Low-Pass Filter (1 kHz)", sub: "Passive first-order RC filter", prompt: "First-order RC low-pass filter at 1 kHz" },
    ],
    block: [
      { title: "BESS Grid Frequency Control", sub: "14-Bus 220kV droop + virtual inertia + PMU", prompt: "Block diagram of BESS frequency regulation for 14-bus power grid with droop and PMU feedback" },
      { title: "PMSM FOC Motor Control", sub: "Clarke/Park + PI + SVPWM closed-loop", prompt: "Field-oriented control FOC block diagram with Clarke Park and SVPWM" },
      { title: "Closed-Loop PID System", sub: "Summing junction, C(s), Plant G(s), H(s)", prompt: "Closed-loop PID control system block diagram with sensor feedback" },
      { title: "Edge AI / IoT Digital Twin", sub: "Sensors, signal conditioning, MCU, ML inference", prompt: "Edge AI IoT sensor to MCU and digital twin pipeline block diagram" },
    ],
    image: [
      { title: "Smart PCB Hardware Concept", sub: "Technical hardware studio illustration", prompt: "Isometric technical illustration of an ESP32 power monitoring PCB with Hall sensors and OLED display" },
      { title: "Lab Testbench Setup", sub: "Power supply, oscilloscope, converter prototype", prompt: "Clean engineering diagram of a DC-DC buck converter bench test setup with oscilloscope and electronic load" },
    ],
  };

  let currentMode = "circuit";
  let currentImageUrl = null;
  let history = [];
  let pendingClarify = null;
  let currentProjectId = `proj_${Date.now()}`;

  const docState = {
    mode: "circuit",
    title: "Synchronous Buck Converter (24V → 5V)",
    subtitle: "IEEE Standard • Click Generate or pick a preset",
    standard: "IEEE",
    width: 1200,
    height: 760,
    nodes: [],
    wires: [],
  };

  const canvasCtrl = SchemCanvas.createController({
    onSelectNode: renderNodeInspector,
    onDocChanged: () => {
      refreshAnalysis();
    },
    onStatsUpdate: (doc) => {
      document.getElementById("hud-title").textContent = doc.title || "Untitled";
      document.getElementById("hud-stats").textContent = `${doc.nodes.length} nodes • ${doc.wires.length} wires`;
    },
    onMarkersChanged: updateMarkerUi,
  });

  function addChat(role, html) {
    const feed = document.getElementById("chat-feed");
    const div = document.createElement("div");
    div.className = `msg ${role}`;
    div.innerHTML = html;
    feed.appendChild(div);
    feed.scrollTop = feed.scrollHeight;
    return div;
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function pushHistory(label) {
    const snap = {
      label,
      time: new Date().toLocaleTimeString(),
      mode: currentMode,
      diagram: currentMode === "image" ? null : JSON.parse(JSON.stringify(canvasCtrl.getDocument())),
      image_data_url: currentMode === "image" ? currentImageUrl : null,
    };
    history.unshift(snap);
    if (history.length > 25) history.pop();
    renderHistory();
  }

  function renderHistory() {
    const el = document.getElementById("history-list");
    if (!history.length) {
      el.innerHTML = `<div style="color:var(--text-muted)">No revisions yet.</div>`;
      return;
    }
    el.innerHTML = history
      .map(
        (h, i) => `
        <div class="history-item" data-idx="${i}">
          <div>
            <strong>${escapeHtml(h.label)}</strong><br/>
            <small style="color:var(--text-muted)">${h.mode} • ${h.time}</small>
          </div>
          <span style="color:var(--accent)">Restore</span>
        </div>`
      )
      .join("");
    el.querySelectorAll(".history-item").forEach((item) => {
      item.addEventListener("click", () => {
        const snap = history[Number(item.dataset.idx)];
        setMode(snap.mode, true);
        if (snap.diagram) {
          canvasCtrl.setDocument(JSON.parse(JSON.stringify(snap.diagram)));
          refreshAnalysis();
        } else if (snap.image_data_url) {
          setRasterImage(snap.image_data_url);
        }
      });
    });
  }

  function updateMarkerUi(mks) {
    const has = mks && mks.length > 0;
    const bar = document.getElementById("marker-context-bar");
    const hud = document.getElementById("marker-hud-pill");
    const btnEdit = document.getElementById("btn-edit-marked");

    bar.classList.toggle("visible", has);
    hud.style.display = has ? "inline-flex" : "none";
    btnEdit.style.display = has ? "inline-flex" : "none";

    if (has) {
      const m = mks[0];
      const targets = (m.target_node_ids || []).join(", ");
      const desc = m.kind === "point"
        ? `Marked Point (${Math.round(m.x)}, ${Math.round(m.y)})`
        : `Marked ${m.kind.toUpperCase()} (${Math.round(m.width)}×${Math.round(m.height)})`;
      const full = targets ? `${desc} • Captures: ${targets}` : desc;
      document.getElementById("marker-context-label").textContent = `🎯 ${full}`;
      document.getElementById("marker-hud-text").textContent = `🎯 ${full}`;
      hud.classList.add("marker-active");
    }
  }

  function renderPalette() {
    const grid = document.getElementById("stencil-palette");
    const heading = document.getElementById("palette-heading");
    const presets = document.getElementById("preset-list");

    const items = currentMode === "circuit"
      ? SchemSymbols.CIRCUIT_STENCILS
      : currentMode === "block"
      ? SchemSymbols.BLOCK_STENCILS
      : [];

    heading.textContent =
      currentMode === "circuit"
        ? "Circuit Symbols"
        : currentMode === "block"
        ? "Block Stencils"
        : "Image Tools";

    if (currentMode === "image") {
      grid.innerHTML = `<div style="grid-column:1/-1; color:var(--text-muted); font-size:12px;">
        Generate an image from prompt or upload a photo/diagram, then use <b>Mark Point</b>, <b>Mark Area</b>, or <b>Lasso Mask</b> to edit any spot.
      </div>`;
    } else {
      grid.innerHTML = items
        .map((it) => `<button class="stencil-btn" data-kind="${it.kind}">+ ${it.name}</button>`)
        .join("");
      grid.querySelectorAll(".stencil-btn").forEach((b) => {
        b.addEventListener("click", () => {
          const st = items.find((x) => x.kind === b.dataset.kind);
          if (st) canvasCtrl.addNode(st);
        });
      });
    }

    const pList = PRESETS[currentMode] || [];
    presets.innerHTML = pList
      .map(
        (p, idx) => `
        <button class="preset-btn" data-pidx="${idx}">
          <strong>${escapeHtml(p.title)}</strong>
          <small>${escapeHtml(p.sub)}</small>
        </button>`
      )
      .join("");
    presets.querySelectorAll(".preset-btn").forEach((b) => {
      b.addEventListener("click", () => {
        const p = pList[Number(b.dataset.pidx)];
        document.getElementById("prompt-input").value = p.prompt;
        runGenerate(p.prompt, {});
      });
    });
  }

  function setMode(mode, skipReset = false) {
    currentMode = mode;
    document.querySelectorAll("#mode-switch button").forEach((b) => {
      b.classList.toggle("active", b.dataset.mode === mode);
    });
    const isImg = mode === "image";
    document.getElementById("vector-canvas").style.display = isImg ? "none" : "block";
    document.getElementById("raster-stage").classList.toggle("active", isImg);
    document.getElementById("mode-hint").textContent =
      mode === "circuit" ? "Mode: Circuit Schematic" : mode === "block" ? "Mode: Block Diagram" : "Mode: Image Studio";

    canvasCtrl.clearMarkers();
    renderPalette();

    if (!skipReset && !isImg) {
      const d = canvasCtrl.getDocument();
      if (!d || d.mode !== mode) {
        runGenerate(PRESETS[mode][0].prompt, {}, true);
      }
    }
  }

  function setRasterImage(dataUrl) {
    currentImageUrl = dataUrl;
    const img = document.getElementById("raster-img");
    img.src = dataUrl;
    document.getElementById("hud-title").textContent = "Image Studio Canvas";
    document.getElementById("hud-stats").textContent = "Mark point or area to edit";
  }

  function renderNodeInspector(node) {
    const box = document.getElementById("node-inspector");
    if (!node) {
      box.innerHTML = `<div style="color:var(--text-muted); font-size:12px;">Click any node on the canvas to edit label, value, rotation, or position.</div>`;
      return;
    }
    box.innerHTML = `
      <div class="field-row"><label>ID (${escapeHtml(node.kind)})</label><input value="${escapeHtml(node.id)}" disabled /></div>
      <div class="field-row"><label>Label / Designator</label><input id="insp-label" value="${escapeHtml(node.label || "")}" /></div>
      <div class="field-row"><label>Value / Spec</label><input id="insp-value" value="${escapeHtml(node.value || "")}" /></div>
      <div class="field-row">
        <label>Rotation</label>
        <select id="insp-rot">
          ${[0, 90, 180, 270].map((r) => `<option value="${r}" ${node.rotation === r ? "selected" : ""}>${r}°</option>`).join("")}
        </select>
      </div>
      <div style="display:flex; gap:6px; margin-top:4px;">
        <button class="action-btn" id="insp-dup">Duplicate</button>
        <button class="action-btn" id="insp-del" style="border-color:var(--red); color:#fca5a5;">Delete</button>
      </div>
    `;
    document.getElementById("insp-label").addEventListener("input", (e) => {
      node.label = e.target.value;
      canvasCtrl.render();
      refreshAnalysis();
    });
    document.getElementById("insp-value").addEventListener("input", (e) => {
      node.value = e.target.value;
      canvasCtrl.render();
      refreshAnalysis();
    });
    document.getElementById("insp-rot").addEventListener("change", (e) => {
      node.rotation = Number(e.target.value);
      canvasCtrl.render();
    });
    document.getElementById("insp-dup").addEventListener("click", () => {
      const doc = canvasCtrl.getDocument();
      const copy = JSON.parse(JSON.stringify(node));
      copy.id = `${node.id}_c`;
      copy.x += 40;
      copy.y += 40;
      doc.nodes.push(copy);
      canvasCtrl.render();
      refreshAnalysis();
    });
    document.getElementById("insp-del").addEventListener("click", () => {
      const doc = canvasCtrl.getDocument();
      doc.nodes = doc.nodes.filter((x) => x.id !== node.id);
      doc.wires = doc.wires.filter((w) => w.from_node !== node.id && w.to_node !== node.id);
      renderNodeInspector(null);
      canvasCtrl.render();
      refreshAnalysis();
    });
  }

  async function refreshAnalysis() {
    const doc = canvasCtrl.getDocument();
    if (!doc || currentMode === "image") return;
    const res = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(doc),
    });
    if (!res.ok) return;
    const data = await res.json();

    // Render BOM
    const bomEl = document.getElementById("bom-container");
    if (!data.bom.length) {
      bomEl.innerHTML = `<div style="color:var(--text-muted)">No components.</div>`;
    } else {
      bomEl.innerHTML = `
        <table class="bom-table">
          <thead><tr><th>Ref</th><th>Type</th><th>Value</th></tr></thead>
          <tbody>
            ${data.bom.map((r) => `<tr><td><strong>${escapeHtml(r.designator)}</strong></td><td>${escapeHtml(r.kind)}</td><td>${escapeHtml(r.value)}</td></tr>`).join("")}
          </tbody>
        </table>`;
    }

    // Render Nets
    const netEl = document.getElementById("nets-container");
    netEl.innerHTML = data.nets.length
      ? data.nets
          .map(
            (n) => `<div style="margin-bottom:5px; font-size:11.5px;"><strong>${escapeHtml(n.net)}</strong>: <span style="color:var(--text-muted)">${escapeHtml(n.connections.join(" ↔ "))}</span></div>`
          )
          .join("")
      : `<div style="color:var(--text-muted)">No wired nets yet.</div>`;

    // Render ERC
    const ercEl = document.getElementById("erc-results");
    if (!data.erc.length) {
      ercEl.innerHTML = `<div class="erc-item info">✅ All connectivity & rule checks passed!</div>`;
    } else {
      ercEl.innerHTML = data.erc
        .map(
          (i) => `<div class="erc-item ${i.severity}" data-nodes="${escapeHtml((i.node_ids || []).join(","))}">
            <strong>[${i.severity.toUpperCase()}] ${escapeHtml(i.code)}</strong><br/>
            <span>${escapeHtml(i.message)}</span>
          </div>`
        )
        .join("");
      ercEl.querySelectorAll(".erc-item").forEach((row) => {
        row.addEventListener("click", () => {
          const ids = row.dataset.nodes ? row.dataset.nodes.split(",").filter(Boolean) : [];
          canvasCtrl.highlightNodes(ids);
        });
      });
    }
  }

  function renderClarifyCard(promptText, resp) {
    const answers = {};
    resp.questions.forEach((q) => {
      answers[q.id] = q.default || (q.options[0] || "");
    });

    const card = addChat(
      "assistant",
      `<div class="clarify-card">
        <div><strong>Quick Engineering Clarifications</strong> <small style="color:var(--text-muted)">(${escapeHtml(resp.provider_used)})</small></div>
        <div class="clarify-qs"></div>
        <div style="display:flex; gap:6px; justify-content:flex-end;">
          <button class="action-btn btn-skip">Skip Defaults</button>
          <button class="action-btn primary btn-go">Generate Diagram →</button>
        </div>
      </div>`
    );

    const qsWrap = card.querySelector(".clarify-qs");
    resp.questions.forEach((q) => {
      const qDiv = document.createElement("div");
      qDiv.className = "clarify-q";
      qDiv.innerHTML = `<label>${escapeHtml(q.question)}</label><div class="chip-row"></div><input type="text" class="custom-ans" placeholder="Or type custom..." style="width:100%; background:var(--bg-panel); color:var(--text); border:1px solid var(--border); border-radius:6px; padding:4px 7px; font-size:11.5px;" />`;
      const row = qDiv.querySelector(".chip-row");
      const customInp = qDiv.querySelector(".custom-ans");
      customInp.value = answers[q.id] || "";

      q.options.forEach((opt) => {
        const c = document.createElement("button");
        c.className = `chip ${answers[q.id] === opt ? "selected" : ""}`;
        c.textContent = opt;
        c.addEventListener("click", () => {
          answers[q.id] = opt;
          customInp.value = opt;
          row.querySelectorAll(".chip").forEach((x) => x.classList.remove("selected"));
          c.classList.add("selected");
        });
        row.appendChild(c);
      });
      customInp.addEventListener("input", () => {
        answers[q.id] = customInp.value;
      });
      qsWrap.appendChild(qDiv);
    });

    card.querySelector(".btn-skip").addEventListener("click", () => {
      runGenerate(promptText, answers);
    });
    card.querySelector(".btn-go").addEventListener("click", () => {
      runGenerate(promptText, answers);
    });
  }

  async function runGenerate(promptText, answers, silent = false) {
    if (!silent) addChat("assistant", `⏳ Generating <b>${currentMode}</b> for <i>${escapeHtml(promptText)}</i>...`);
    const provider = document.getElementById("provider-select").value;
    const theme = document.getElementById("theme-select").value;
    const res = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        prompt: promptText,
        mode: currentMode,
        provider,
        answers: answers || {},
        theme,
        aspect_ratio: (answers && answers.aspect_ratio) || "16:9",
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      addChat("warn", `Error: ${escapeHtml(data.detail || "Generation failed")}`);
      return;
    }
    if (data.diagram) {
      canvasCtrl.setDocument(data.diagram);
      refreshAnalysis();
    }
    if (data.image_data_url) {
      setRasterImage(data.image_data_url);
    }
    pushHistory(promptText.slice(0, 34));
    if (!silent) {
      addChat("assistant", `✅ ${escapeHtml(data.message)} <small style="color:var(--text-muted)">[${data.provider_used}]</small>`);
      (data.warnings || []).forEach((w) => addChat("warn", `⚠️ ${escapeHtml(w)}`));
    }
  }

  async function runMarkedEdit(instruction) {
    const markers = canvasCtrl.getActiveMarkers(currentMode);
    if (!markers.length) {
      addChat("warn", "Please mark a point or area on the canvas first (use 📍 Mark Point, ⬚ Mark Area, or ✏️ Lasso Mask).");
      return;
    }
    addChat("user", `🎯 <b>[Marked Region]</b> ${escapeHtml(instruction)}`);
    const provider = document.getElementById("provider-select").value;
    const payload = {
      instruction,
      mode: currentMode,
      provider,
      diagram: currentMode === "image" ? null : canvasCtrl.getDocument(),
      markers,
      image_data_url: currentMode === "image" ? currentImageUrl : null,
      mask_data_url: currentMode === "image" ? canvasCtrl.buildRasterMaskDataUrl() : null,
      snapshot_data_url: currentMode === "image" ? null : await canvasCtrl.snapshotPngDataUrl(),
    };
    const res = await fetch("/api/edit-region", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      addChat("warn", `Edit failed: ${escapeHtml(data.detail || "Unknown error")}`);
      return;
    }
    if (data.diagram) {
      canvasCtrl.setDocument(data.diagram);
      refreshAnalysis();
    }
    if (data.image_data_url) {
      setRasterImage(data.image_data_url);
    }
    canvasCtrl.clearMarkers();
    pushHistory(`Edit: ${instruction.slice(0, 28)}`);
    addChat("assistant", `🎯 ${escapeHtml(data.message)} <small style="color:var(--text-muted)">[${data.provider_used}]</small>`);
    (data.warnings || []).forEach((w) => addChat("warn", `⚠️ ${escapeHtml(w)}`));
  }

  async function handleSendPrompt(forceEdit = false) {
    const inp = document.getElementById("prompt-input");
    const text = inp.value.trim();
    if (!text) return;
    inp.value = "";

    const activeMarkers = canvasCtrl.getActiveMarkers(currentMode);
    if (forceEdit || activeMarkers.length > 0) {
      await runMarkedEdit(text);
      return;
    }

    addChat("user", escapeHtml(text));
    const askFirst = document.getElementById("chk-clarify").checked;
    if (askFirst) {
      const provider = document.getElementById("provider-select").value;
      const res = await fetch("/api/clarify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: text, mode: currentMode, provider }),
      });
      const data = await res.json();
      if (data.needs_clarification && data.questions && data.questions.length) {
        renderClarifyCard(text, data);
        return;
      }
    }
    await runGenerate(text, {});
  }

  // Wire UI Events
  document.querySelectorAll("#mode-switch button").forEach((b) => {
    b.addEventListener("click", () => setMode(b.dataset.mode));
  });

  document.querySelectorAll("#canvas-tools .tool-btn[data-tool]").forEach((b) => {
    b.addEventListener("click", () => {
      document.querySelectorAll("#canvas-tools .tool-btn[data-tool]").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      canvasCtrl.setTool(b.dataset.tool);
    });
  });

  // Left sidebar collapse toggle
  document.getElementById("btn-toggle-palette").addEventListener("click", () => {
    document.getElementById("workspace").classList.toggle("palette-collapsed");
  });

  // File menu dropdown & upload trigger
  const fileMenu = document.getElementById("file-menu");
  document.getElementById("btn-file-menu").addEventListener("click", (e) => {
    e.stopPropagation();
    fileMenu.classList.toggle("open");
    expMenu.classList.remove("open");
  });
  document.getElementById("menu-upload-trigger").addEventListener("click", () => {
    fileMenu.classList.remove("open");
    document.getElementById("file-upload").click();
  });

  async function rotateActiveSelection() {
    if (currentMode === "image") {
      if (!currentImageUrl) return;
      const img = new Image();
      img.onload = () => {
        const c = document.createElement("canvas");
        c.width = img.naturalHeight;
        c.height = img.naturalWidth;
        const ctx = c.getContext("2d");
        ctx.translate(c.width / 2, c.height / 2);
        ctx.rotate(Math.PI / 2);
        ctx.drawImage(img, -img.naturalWidth / 2, -img.naturalHeight / 2);
        setRasterImage(c.toDataURL("image/png"));
        pushHistory("Rotate Image 90°");
      };
      img.src = currentImageUrl;
      return;
    }
    const rotated = canvasCtrl.rotateSelected(90);
    if (rotated) {
      pushHistory(`Rotate ${rotated.label || rotated.id} (${rotated.rotation}°)`);
    } else {
      addChat("assistant", "💡 Click any component/block first, then click <b>⟳ Rotate</b> or press <b>R</b> to rotate 90°.");
    }
  }

  document.getElementById("btn-rotate").addEventListener("click", rotateActiveSelection);

  // Keyboard shortcuts for fast workflow
  window.addEventListener("keydown", (e) => {
    const tag = (e.target && e.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    const k = e.key.toLowerCase();
    if (k === "r") {
      e.preventDefault();
      rotateActiveSelection();
      return;
    }
    if (e.key === "Delete" || e.key === "Backspace") {
      if (canvasCtrl.deleteSelected()) {
        e.preventDefault();
        pushHistory("Delete node");
      }
      return;
    }
    const keyMap = { v: "select", w: "wire", m: "mark_point", b: "mark_box", l: "mark_lasso", h: "pan" };
    const t = keyMap[k];
    if (t) {
      const btn = document.querySelector(`#canvas-tools .tool-btn[data-tool="${t}"]`);
      if (btn) btn.click();
    }
  });

  document.querySelectorAll(".tabs button").forEach((b) => {
    b.addEventListener("click", () => {
      document.querySelectorAll(".tabs button").forEach((x) => x.classList.remove("active"));
      document.querySelectorAll(".tab-pane").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      document.getElementById(`tab-${b.dataset.tab}`).classList.add("active");
    });
  });

  document.getElementById("theme-select").addEventListener("change", (e) => {
    document.body.className = `theme-${e.target.value}`;
  });

  document.getElementById("btn-send-prompt").addEventListener("click", () => handleSendPrompt(false));
  document.getElementById("btn-edit-marked").addEventListener("click", () => handleSendPrompt(true));
  document.getElementById("prompt-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSendPrompt(false);
    }
  });

  document.getElementById("btn-clear-markers").addEventListener("click", () => canvasCtrl.clearMarkers());
  document.getElementById("btn-clear-markers-2").addEventListener("click", () => canvasCtrl.clearMarkers());
  document.getElementById("btn-fit").addEventListener("click", () => canvasCtrl.fitView());
  document.getElementById("btn-run-erc").addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    refreshAnalysis();
  });

  document.getElementById("btn-undo").addEventListener("click", () => {
    if (history.length > 1) {
      history.shift();
      const prev = history[0];
      if (prev.diagram) {
        canvasCtrl.setDocument(JSON.parse(JSON.stringify(prev.diagram)));
        refreshAnalysis();
      } else if (prev.image_data_url) {
        setRasterImage(prev.image_data_url);
      }
      renderHistory();
    }
  });

  // Upload image or JSON project
  document.getElementById("file-upload").addEventListener("change", (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    if (file.name.endsWith(".json")) {
      reader.onload = () => {
        const parsed = JSON.parse(reader.result);
        setMode(parsed.mode || "circuit", true);
        canvasCtrl.setDocument(parsed);
        refreshAnalysis();
        pushHistory(`Loaded ${file.name}`);
      };
      reader.readAsText(file);
    } else {
      reader.onload = () => {
        setMode("image", true);
        setRasterImage(reader.result);
        pushHistory(`Uploaded ${file.name}`);
      };
      reader.readAsDataURL(file);
    }
    e.target.value = "";
  });

  // Export dropdown
  const expMenu = document.getElementById("export-menu");
  document.getElementById("btn-export-menu").addEventListener("click", (e) => {
    e.stopPropagation();
    expMenu.classList.toggle("open");
    fileMenu.classList.remove("open");
  });
  window.addEventListener("click", () => {
    expMenu.classList.remove("open");
    fileMenu.classList.remove("open");
  });
  expMenu.querySelectorAll("button").forEach((b) => {
    b.addEventListener("click", async () => {
      const fmt = b.dataset.export;
      const theme = document.getElementById("theme-select").value;
      const res = await fetch("/api/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          format: fmt,
          diagram: currentMode === "image" ? null : canvasCtrl.getDocument(),
          svg_markup: fmt === "svg" ? canvasCtrl.exportSvgMarkup() : null,
          image_data_url: currentMode === "image" ? currentImageUrl : null,
          dpi: 300,
          theme,
        }),
      });
      if (!res.ok) {
        const err = await res.json();
        alert(err.detail || "Export failed");
        return;
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      const extMap = { svg: "svg", png: "png", pdf: "pdf", kicad_sch: "kicad_sch", mermaid: "mmd", bom_csv: "csv", json: "schemcraft.json" };
      a.download = `schemcraft-export.${extMap[fmt] || fmt}`;
      a.click();
      URL.revokeObjectURL(url);
    });
  });

  // Save & Projects
  document.getElementById("btn-save-project").addEventListener("click", async () => {
    fileMenu.classList.remove("open");
    const doc = canvasCtrl.getDocument();
    const name = prompt("Project name:", (doc && doc.title) || "My Diagram");
    if (!name) return;
    await fetch("/api/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        id: currentProjectId,
        name,
        mode: currentMode,
        updated_at: "",
        diagram: currentMode === "image" ? null : doc,
        image_data_url: currentMode === "image" ? currentImageUrl : null,
        history: history.slice(0, 8),
      }),
    });
    addChat("assistant", `💾 Saved project <b>${escapeHtml(name)}</b> to local workspace.`);
  });

  const projModal = document.getElementById("projects-modal");
  document.getElementById("btn-projects").addEventListener("click", async () => {
    fileMenu.classList.remove("open");
    const res = await fetch("/api/projects");
    const list = await res.json();
    const wrap = document.getElementById("projects-list");
    wrap.innerHTML = list.length
      ? list
          .map(
            (p) => `<div class="history-item" data-pid="${escapeHtml(p.id)}">
              <div><strong>${escapeHtml(p.name)}</strong><br/><small style="color:var(--text-muted)">${p.mode} • ${p.updated_at.slice(0, 19)}</small></div>
              <span style="color:var(--accent)">Open</span>
            </div>`
          )
          .join("")
      : `<div style="color:var(--text-muted)">No saved projects yet.</div>`;
    wrap.querySelectorAll(".history-item").forEach((el) => {
      el.addEventListener("click", async () => {
        const r = await fetch(`/api/projects/${el.dataset.pid}`);
        const proj = await r.json();
        currentProjectId = proj.id;
        setMode(proj.mode, true);
        if (proj.diagram) {
          canvasCtrl.setDocument(proj.diagram);
          refreshAnalysis();
        } else if (proj.image_data_url) {
          setRasterImage(proj.image_data_url);
        }
        projModal.classList.remove("open");
      });
    });
    projModal.classList.add("open");
  });
  document.getElementById("btn-close-projects").addEventListener("click", () => projModal.classList.remove("open"));

  // Settings Modal
  const setModal = document.getElementById("settings-modal");
  document.getElementById("btn-settings").addEventListener("click", async () => {
    const [sRes, hRes] = await Promise.all([fetch("/api/settings"), fetch("/api/health")]);
    const s = await sRes.json();
    const h = await hRes.json();
    document.getElementById("set-default-provider").value = s.default_provider || "auto";
    document.getElementById("set-gemini-text").value = s.gemini_text_model || "gemini-2.5-flash";
    document.getElementById("set-gemini-image").value = s.gemini_image_model || "gemini-2.5-flash-image";
    document.getElementById("set-openai-base").value = s.openai_base_url || "https://api.openai.com/v1";
    document.getElementById("set-openai-text").value = s.openai_text_model || "gpt-4o-mini";
    document.getElementById("set-openai-image").value = s.openai_image_model || "gpt-image-1";
    document.getElementById("set-ollama-url").value = s.ollama_base_url || "http://localhost:11434";
    document.getElementById("set-ollama-model").value = s.ollama_model || "qwen2.5:7b";
    document.getElementById("gemini-key-status").textContent = s.gemini_api_key_set ? "(configured)" : "";
    document.getElementById("openai-key-status").textContent = s.openai_api_key_set ? "(configured)" : "";
    document.getElementById("ollama-status").textContent = h.ollama_models?.length
      ? `(${h.ollama_models.length} local models: ${h.ollama_models.slice(0, 3).join(", ")})`
      : "(not running or no models pulled)";
    setModal.classList.add("open");
  });
  document.getElementById("btn-close-settings").addEventListener("click", () => setModal.classList.remove("open"));
  document.getElementById("btn-cancel-settings").addEventListener("click", () => setModal.classList.remove("open"));
  document.getElementById("btn-save-settings").addEventListener("click", async () => {
    await fetch("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        default_provider: document.getElementById("set-default-provider").value,
        gemini_api_key: document.getElementById("set-gemini-key").value,
        gemini_text_model: document.getElementById("set-gemini-text").value,
        gemini_image_model: document.getElementById("set-gemini-image").value,
        openai_api_key: document.getElementById("set-openai-key").value,
        openai_base_url: document.getElementById("set-openai-base").value,
        openai_text_model: document.getElementById("set-openai-text").value,
        openai_image_model: document.getElementById("set-openai-image").value,
        ollama_base_url: document.getElementById("set-ollama-url").value,
        ollama_model: document.getElementById("set-ollama-model").value,
      }),
    });
    setModal.classList.remove("open");
    addChat("assistant", "⚙️ AI provider settings saved locally.");
  });

  // Initialize studio with Buck Converter starter schematic
  canvasCtrl.setDocument(docState);
  renderPalette();
  runGenerate(PRESETS.circuit[0].prompt, { voltage_rails: "24V -> 5V (3A)", rectification: "Synchronous (Dual MOSFET)" }, true);
})();
