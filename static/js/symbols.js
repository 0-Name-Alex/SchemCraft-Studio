/**
 * IEEE/IEC Circuit & Block Diagram SVG Symbol Renderer + Pin Geometry
 */
window.SchemSymbols = (() => {
  const CIRCUIT_STENCILS = [
    { kind: "resistor", name: "Resistor", prefix: "R", value: "10kΩ" },
    { kind: "capacitor", name: "Capacitor", prefix: "C", value: "100nF" },
    { kind: "capacitor_pol", name: "Pol. Cap", prefix: "C", value: "47uF" },
    { kind: "inductor", name: "Inductor", prefix: "L", value: "33uH" },
    { kind: "diode", name: "Diode", prefix: "D", value: "1N4148" },
    { kind: "zener", name: "Zener", prefix: "DZ", value: "15V" },
    { kind: "led", name: "LED", prefix: "LED", value: "Green" },
    { kind: "mosfet_n", name: "N-MOSFET", prefix: "Q", value: "IRFZ44N" },
    { kind: "bjt_npn", name: "NPN BJT", prefix: "Q", value: "2N2222" },
    { kind: "opamp", name: "Op-Amp", prefix: "U", value: "LM358" },
    { kind: "vsource_dc", name: "DC Source", prefix: "V", value: "12V" },
    { kind: "vsource_ac", name: "AC Source", prefix: "V", value: "230V" },
    { kind: "gnd", name: "GND", prefix: "GND", value: "" },
    { kind: "vcc", name: "VCC Rail", prefix: "VCC", value: "+5V" },
    { kind: "switch", name: "Switch", prefix: "SW", value: "SPST" },
    { kind: "transformer", name: "Transformer", prefix: "T", value: "1:1" },
    { kind: "ic_mcu", name: "MCU / IC", prefix: "U", value: "ESP32" },
    { kind: "gate_driver", name: "Gate Driver", prefix: "U", value: "IR2110" },
  ];

  const BLOCK_STENCILS = [
    { kind: "block_process", name: "Process Block", prefix: "Block", value: "Transfer G(s)" },
    { kind: "block_io", name: "Input / Output", prefix: "IO", value: "Signal" },
    { kind: "summing", name: "Summing Σ", prefix: "Σ", value: "+ / -" },
    { kind: "gain", name: "Gain K", prefix: "K", value: "Kp" },
    { kind: "sensor", name: "Sensor / FB", prefix: "H(s)", value: "Feedback" },
    { kind: "plant", name: "Plant / Grid", prefix: "Plant", value: "System" },
    { kind: "block_decision", name: "Decision", prefix: "Cond", value: "Check?" },
    { kind: "mux", name: "Mux / Bus", prefix: "MUX", value: "Bus" },
  ];

  function defaultPins(kind, width = 120, height = 64) {
    if (["resistor", "capacitor", "capacitor_pol", "inductor", "diode", "zener", "led", "switch"].includes(kind)) {
      return [
        { id: "1", name: "1", dx: -40, dy: 0 },
        { id: "2", name: "2", dx: 40, dy: 0 },
      ];
    }
    if (kind === "vsource_dc" || kind === "vsource_ac") {
      return [
        { id: "pos", name: "+", dx: 0, dy: -40 },
        { id: "neg", name: "-", dx: 0, dy: 40 },
      ];
    }
    if (kind === "gnd") return [{ id: "1", name: "GND", dx: 0, dy: -20 }];
    if (kind === "vcc") return [{ id: "1", name: "VCC", dx: 0, dy: 20 }];
    if (kind === "mosfet_n") {
      return [
        { id: "G", name: "G", dx: -40, dy: 0 },
        { id: "D", name: "D", dx: 20, dy: -40 },
        { id: "S", name: "S", dx: 20, dy: 40 },
      ];
    }
    if (kind === "bjt_npn") {
      return [
        { id: "B", name: "B", dx: -40, dy: 0 },
        { id: "C", name: "C", dx: 20, dy: -40 },
        { id: "E", name: "E", dx: 20, dy: 40 },
      ];
    }
    if (kind === "opamp") {
      return [
        { id: "IN+", name: "+", dx: -50, dy: -16 },
        { id: "IN-", name: "-", dx: -50, dy: 16 },
        { id: "OUT", name: "OUT", dx: 50, dy: 0 },
      ];
    }
    if (kind === "transformer") {
      return [
        { id: "P1", name: "P1", dx: -40, dy: -20 },
        { id: "P2", name: "P2", dx: -40, dy: 20 },
        { id: "S1", name: "S1", dx: 40, dy: -20 },
        { id: "S2", name: "S2", dx: 40, dy: 20 },
      ];
    }
    if (kind === "ic_mcu" || kind === "gate_driver") {
      const hw = Math.max(width, 130) / 2;
      const hh = Math.max(height, 96) / 2;
      return [
        { id: "L1", name: "IN1", dx: -hw, dy: -20 },
        { id: "L2", name: "IN2", dx: -hw, dy: 20 },
        { id: "R1", name: "OUT1", dx: hw, dy: -20 },
        { id: "R2", name: "OUT2", dx: hw, dy: 20 },
        { id: "VCC", name: "VCC", dx: 0, dy: -hh },
        { id: "GND", name: "GND", dx: 0, dy: hh },
      ];
    }
    if (kind === "summing") {
      return [
        { id: "in", name: "+", dx: -28, dy: 0 },
        { id: "fb", name: "-", dx: 0, dy: 28 },
        { id: "out", name: "OUT", dx: 28, dy: 0 },
      ];
    }
    const hw = width / 2;
    const hh = height / 2;
    return [
      { id: "in", name: "IN", dx: -hw, dy: 0 },
      { id: "out", name: "OUT", dx: hw, dy: 0 },
      { id: "top", name: "TOP", dx: 0, dy: -hh },
      { id: "bot", name: "BOT", dx: 0, dy: hh },
    ];
  }

  function pinAbsPos(node, pinId) {
    const pins = node.pins && node.pins.length ? node.pins : defaultPins(node.kind, node.width, node.height);
    const pin = pins.find((p) => p.id === pinId) || pins[0] || { dx: 0, dy: 0 };
    const rad = ((node.rotation || 0) * Math.PI) / 180;
    const rx = pin.dx * Math.cos(rad) - pin.dy * Math.sin(rad);
    const ry = pin.dx * Math.sin(rad) + pin.dy * Math.cos(rad);
    return { x: node.x + rx, y: node.y + ry };
  }

  function renderSymbolBody(node, standard = "IEEE") {
    const k = node.kind;
    const w = node.width || 120;
    const h = node.height || 64;

    switch (k) {
      case "resistor":
        if (standard === "IEC") {
          return `
            <line class="sym-stroke" x1="-40" y1="0" x2="-22" y2="0"/>
            <rect class="sym-fill" x="-22" y="-9" width="44" height="18"/>
            <line class="sym-stroke" x1="22" y1="0" x2="40" y2="0"/>`;
        }
        return `
          <polyline class="sym-stroke" points="-40,0 -24,0 -19,-9 -11,9 -3,-9 5,9 13,-9 20,9 24,0 40,0"/>`;
      case "capacitor":
        return `
          <line class="sym-stroke" x1="-40" y1="0" x2="-6" y2="0"/>
          <line class="sym-stroke" x1="-6" y1="-16" x2="-6" y2="16"/>
          <line class="sym-stroke" x1="6" y1="-16" x2="6" y2="16"/>
          <line class="sym-stroke" x1="6" y1="0" x2="40" y2="0"/>`;
      case "capacitor_pol":
        return `
          <line class="sym-stroke" x1="-40" y1="0" x2="-6" y2="0"/>
          <line class="sym-stroke" x1="-6" y1="-16" x2="-6" y2="16"/>
          <path class="sym-stroke" d="M 8,-16 Q 2,0 8,16"/>
          <line class="sym-stroke" x1="6" y1="0" x2="40" y2="0"/>
          <text class="sym-text-value" x="-18" y="-12">+</text>`;
      case "inductor":
        return `
          <line class="sym-stroke" x1="-40" y1="0" x2="-24" y2="0"/>
          <path class="sym-stroke" d="M -24,0 A 6,6 0 0 1 -12,0 A 6,6 0 0 1 0,0 A 6,6 0 0 1 12,0 A 6,6 0 0 1 24,0"/>
          <line class="sym-stroke" x1="24" y1="0" x2="40" y2="0"/>`;
      case "diode":
        return `
          <line class="sym-stroke" x1="-40" y1="0" x2="-12" y2="0"/>
          <polygon class="sym-fill" points="-12,-13 12,0 -12,13"/>
          <line class="sym-stroke" x1="12" y1="-13" x2="12" y2="13"/>
          <line class="sym-stroke" x1="12" y1="0" x2="40" y2="0"/>`;
      case "zener":
        return `
          <line class="sym-stroke" x1="-40" y1="0" x2="-12" y2="0"/>
          <polygon class="sym-fill" points="-12,-13 12,0 -12,13"/>
          <polyline class="sym-stroke" points="6,-15 12,-13 12,13 18,15"/>
          <line class="sym-stroke" x1="12" y1="0" x2="40" y2="0"/>`;
      case "led":
        return `
          <line class="sym-stroke" x1="-40" y1="0" x2="-12" y2="0"/>
          <polygon class="sym-fill" points="-12,-13 12,0 -12,13"/>
          <line class="sym-stroke" x1="12" y1="-13" x2="12" y2="13"/>
          <line class="sym-stroke" x1="12" y1="0" x2="40" y2="0"/>
          <polyline class="sym-stroke" points="0,-18 10,-28 6,-28 10,-28 10,-24"/>
          <polyline class="sym-stroke" points="10,-15 20,-25 16,-25 20,-25 20,-21"/>`;
      case "switch":
        return `
          <line class="sym-stroke" x1="-40" y1="0" x2="-16" y2="0"/>
          <circle class="sym-fill" cx="-16" cy="0" r="3.5"/>
          <line class="sym-stroke" x1="-13" y1="-2" x2="14" y2="-16"/>
          <circle class="sym-fill" cx="16" cy="0" r="3.5"/>
          <line class="sym-stroke" x1="16" y1="0" x2="40" y2="0"/>`;
      case "vsource_dc":
        return `
          <line class="sym-stroke" x1="0" y1="-40" x2="0" y2="-22"/>
          <circle class="sym-fill" cx="0" cy="0" r="22"/>
          <text class="sym-text-label" x="-4" y="-6">+</text>
          <text class="sym-text-label" x="-3" y="14">−</text>
          <line class="sym-stroke" x1="0" y1="22" x2="0" y2="40"/>`;
      case "vsource_ac":
        return `
          <line class="sym-stroke" x1="0" y1="-40" x2="0" y2="-22"/>
          <circle class="sym-fill" cx="0" cy="0" r="22"/>
          <path class="sym-stroke" d="M -12,0 Q -6,-10 0,0 T 12,0"/>
          <line class="sym-stroke" x1="0" y1="22" x2="0" y2="40"/>`;
      case "gnd":
        return `
          <line class="sym-stroke" x1="0" y1="-20" x2="0" y2="0"/>
          <line class="sym-stroke" x1="-16" y1="0" x2="16" y2="0"/>
          <line class="sym-stroke" x1="-10" y1="6" x2="10" y2="6"/>
          <line class="sym-stroke" x1="-4" y1="12" x2="4" y2="12"/>`;
      case "vcc":
        return `
          <line class="sym-stroke" x1="0" y1="20" x2="0" y2="-2"/>
          <polyline class="sym-stroke" points="-12,4 0,-10 12,4"/>`;
      case "mosfet_n":
        return `
          <circle class="sym-fill" cx="4" cy="0" r="26" opacity="0.35"/>
          <line class="sym-stroke" x1="-40" y1="0" x2="-12" y2="0"/>
          <line class="sym-stroke" x1="-12" y1="-18" x2="-12" y2="18"/>
          <line class="sym-stroke" x1="-4" y1="-18" x2="-4" y2="-8"/>
          <line class="sym-stroke" x1="-4" y1="-5" x2="-4" y2="5"/>
          <line class="sym-stroke" x1="-4" y1="8" x2="-4" y2="18"/>
          <polyline class="sym-stroke" points="-4,-13 20,-13 20,-40"/>
          <polyline class="sym-stroke" points="-4,13 20,13 20,40"/>
          <line class="sym-stroke" x1="-4" y1="0" x2="20" y2="0"/>
          <line class="sym-stroke" x1="20" y1="0" x2="20" y2="13"/>`;
      case "bjt_npn":
        return `
          <circle class="sym-fill" cx="4" cy="0" r="25" opacity="0.35"/>
          <line class="sym-stroke" x1="-40" y1="0" x2="-8" y2="0"/>
          <line class="sym-stroke" x1="-8" y1="-18" x2="-8" y2="18"/>
          <polyline class="sym-stroke" points="-8,-8 20,-24 20,-40"/>
          <polyline class="sym-stroke" points="-8,8 20,24 20,40"/>`;
      case "opamp":
        return `
          <polygon class="sym-fill" points="-30,-32 34,0 -30,32"/>
          <line class="sym-stroke" x1="-50" y1="-16" x2="-30" y2="-16"/>
          <line class="sym-stroke" x1="-50" y1="16" x2="-30" y2="16"/>
          <line class="sym-stroke" x1="34" y1="0" x2="50" y2="0"/>
          <text class="sym-text-label" x="-24" y="-12">+</text>
          <text class="sym-text-label" x="-24" y="20">−</text>`;
      case "transformer":
        return `
          <line class="sym-stroke" x1="-40" y1="-20" x2="-14" y2="-20"/>
          <line class="sym-stroke" x1="-40" y1="20" x2="-14" y2="20"/>
          <path class="sym-stroke" d="M -14,-20 A 6,6 0 0 1 -14,-8 A 6,6 0 0 1 -14,4 A 6,6 0 0 1 -14,16"/>
          <line class="sym-stroke" x1="-3" y1="-24" x2="-3" y2="24"/>
          <line class="sym-stroke" x1="3" y1="-24" x2="3" y2="24"/>
          <path class="sym-stroke" d="M 14,-20 A 6,6 0 0 0 14,-8 A 6,6 0 0 0 14,4 A 6,6 0 0 0 14,16"/>
          <line class="sym-stroke" x1="14" y1="-20" x2="40" y2="-20"/>
          <line class="sym-stroke" x1="14" y1="20" x2="40" y2="20"/>`;
      case "ic_mcu":
      case "gate_driver": {
        const bw = Math.max(w, 130);
        const bh = Math.max(h, 96);
        return `<rect class="sym-accent" x="${-bw / 2}" y="${-bh / 2}" width="${bw}" height="${bh}" rx="6"/>`;
      }
      case "summing":
        return `
          <circle class="sym-accent" cx="0" cy="0" r="27"/>
          <text class="sym-text-label" x="0" y="5" text-anchor="middle" style="font-size:16px">Σ</text>`;
      case "block_decision":
        return `<polygon class="sym-accent" points="0,${-h / 2} ${w / 2},0 0,${h / 2} ${-w / 2},0"/>`;
      case "block_io":
        return `<rect class="sym-accent" x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" rx="20"/>`;
      default:
        return `<rect class="sym-accent" x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" rx="8"/>`;
    }
  }

  return {
    CIRCUIT_STENCILS,
    BLOCK_STENCILS,
    defaultPins,
    pinAbsPos,
    renderSymbolBody,
  };
})();
