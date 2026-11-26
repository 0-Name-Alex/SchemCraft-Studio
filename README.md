# ⚡ SchemCraft Studio

**AI-Interactive Circuit Schematic, Block Diagram & Raster Image Studio** with conversational clarification Q&A, spatial point/region marking for targeted edits, IEEE publication exports, and multi-backend AI support (`Offline EEE Engine`, `Google Gemini`, `OpenAI / Compatible`, and `Local Ollama`).

---

## ✨ Key Features

- **3 Creation Modes**:
  1. **Circuit Schematic Mode** — IEEE/IEC vector symbols (Resistors, Capacitors, Inductors, Diodes/Zener/LED, MOSFET/BJT, Op-Amp, Transformers, Sources, GND/VCC, MCU/Gate Drivers) with orthogonal Manhattan wire routing and snap-to-grid.
  2. **Block Diagram Mode** — Control loops, summing junctions ($\Sigma$), gain blocks, plant/grid stages, sensors, decision diamonds, and signal/bus arrows.
  3. **Image Studio Mode** — Generate technical images from prompts or upload any image/diagram and mark regions for masked AI editing.
- **Ask Clarifying Questions First**: Before generating, SchemCraft detects missing engineering specs (voltage rails, synchronous vs diode rectification, MCU target, IEEE vs IEC standard, closed-loop vs open-loop) and presents clickable quick-pick chips + custom inputs.
- **Spatial Point, Area Box & Lasso Marking**: Drop numbered pins (`📍 Mark Point`), drag a selection box (`⬚ Mark Area`), or draw a freehand mask (`✏️ Lasso Mask`) directly on the canvas—then tell the AI to change *only* that component or area (e.g., *"Change to SiC MOSFET"*, *"Add 100nF decoupling capacitor here"*, *"Split into Clarke + Park"*).
- **4 AI Backends**:
  - **Built-in Offline EEE Engine** (works immediately with zero API keys or internet)
  - **Google Gemini API** (structured diagrams + native image generation/editing)
  - **OpenAI / Compatible API** (`gpt-4o-mini` / `gpt-image-1` or custom base URL)
  - **Local Ollama** (auto-discovers installed local models via `http://localhost:11434`)
- **Engineering Extras**:
  - Live **Bill of Materials (BOM)** & **Netlist Inspector**
  - One-click **ERC / Connectivity Sanity Check** (highlights floating pins, missing GND, duplicate designators)
  - **IEEE Paper Monochrome**, **Blueprint Dark**, and **Light Studio** themes
  - **Version History Timeline** (undo & restore any revision snapshot)
  - **Multi-Format Export**: Vector `SVG`, `300-DPI PNG`, `Vector PDF`, `KiCad 10 (.kicad_sch)`, `Mermaid (.mmd)`, `BOM (.csv)`, and `.schemcraft.json`.

---

## 🚀 Quick Start

```powershell
# Install dependencies (Python 3.14)
py -3.14 -m pip install -r requirements.txt

# Launch SchemCraft Studio (opens http://127.0.0.1:8765 automatically)
py -3.14 app.py
# Or:
pwsh run.ps1
```

## 🧪 Run Tests

```powershell
py -3.14 -m unittest discover -s tests -v
```

---

## 👤 Author

Maintained by **Dhayananth J ([`@0-Name-Alex`](https://github.com/0-Name-Alex))** • [dhayananth.me](https://dhayananth.me)
