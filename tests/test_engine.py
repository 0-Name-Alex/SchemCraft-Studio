"""Unit and FastAPI integration tests for SchemCraft Studio."""

from __future__ import annotations

import unittest
from fastapi.testclient import TestClient

from schemcraft.engineering import export_kicad_sch, export_mermaid, extract_bom, extract_netlist, run_erc_checks
from schemcraft.export_service import render_diagram_matplotlib
from schemcraft.models import SpatialMarker
from schemcraft.offline_engine import clarify_offline, edit_region_offline, generate_offline
from schemcraft.server import create_app


class TestSchemCraft(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(create_app())

    def test_clarify_circuit_and_block(self) -> None:
        c_resp = clarify_offline("Build a buck converter", "circuit")
        self.assertTrue(c_resp.needs_clarification)
        self.assertGreaterEqual(len(c_resp.questions), 2)

        b_resp = clarify_offline("PID control loop for motor", "block")
        self.assertTrue(b_resp.needs_clarification)

    def test_generate_offline_topologies(self) -> None:
        buck = generate_offline(
            "Synchronous buck converter",
            "circuit",
            {"voltage_rails": "48V -> 12V", "rectification": "Synchronous (Dual MOSFET)"},
        )
        self.assertEqual(buck.mode, "circuit")
        self.assertIn("48V", buck.title)
        self.assertTrue(any(n.kind == "mosfet_n" for n in buck.nodes))

        bess = generate_offline("BESS frequency regulation 14-bus grid", "block", {})
        self.assertEqual(bess.mode, "block")
        self.assertTrue(any(n.kind == "summing" for n in bess.nodes))

    def test_spatial_region_edit_offline(self) -> None:
        doc = generate_offline("Buck converter", "circuit", {})
        target = next(n for n in doc.nodes if n.kind == "inductor")
        marker = SpatialMarker(kind="point", id="M1", x=target.x, y=target.y, target_node_ids=[target.id])
        edited, msg = edit_region_offline(doc, "Change value to 47uH", [marker])
        updated = next(n for n in edited.nodes if n.id == target.id)
        self.assertEqual(updated.value, "47uH")
        self.assertIn("47uH", msg)

        # Split block test
        bdoc = generate_offline("PID controller for plant", "block", {})
        b_target = next(n for n in bdoc.nodes if n.kind == "block_process")
        b_marker = SpatialMarker(kind="box", id="M2", x=b_target.x - 20, y=b_target.y - 20, width=40, height=40)
        split_doc, _ = edit_region_offline(bdoc, "Split into Pre-Filter and PID Core", [b_marker])
        self.assertEqual(len(split_doc.nodes), len(bdoc.nodes) + 1)

    def test_engineering_exports_and_erc(self) -> None:
        doc = generate_offline("ESP32 MOSFET relay driver", "circuit", {})
        bom = extract_bom(doc)
        nets = extract_netlist(doc)
        erc = run_erc_checks(doc)
        self.assertGreater(len(bom), 3)
        self.assertGreater(len(nets), 1)
        self.assertIsInstance(erc, list)

        kicad = export_kicad_sch(doc)
        self.assertIn("(kicad_sch", kicad)
        self.assertIn("ESP32", kicad)

        mmd = export_mermaid(generate_offline("FOC motor control", "block", {}))
        self.assertIn("flowchart LR", mmd)

        png_bytes = render_diagram_matplotlib(doc, "png", dpi=120, theme="ieee")
        self.assertTrue(png_bytes.startswith(b"\x89PNG"))
        pdf_bytes = render_diagram_matplotlib(doc, "pdf", dpi=120, theme="ieee")
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))

    def test_api_endpoints(self) -> None:
        r_health = self.client.get("/api/health")
        self.assertEqual(r_health.status_code, 200)
        self.assertEqual(r_health.json()["status"], "ok")

        r_gen = self.client.post(
            "/api/generate",
            json={"prompt": "Non-inverting op-amp amplifier", "mode": "circuit", "provider": "offline"},
        )
        self.assertEqual(r_gen.status_code, 200)
        diagram = r_gen.json()["diagram"]

        r_edit = self.client.post(
            "/api/edit-region",
            json={
                "instruction": "Add decoupling capacitor 100nF",
                "mode": "circuit",
                "provider": "offline",
                "diagram": diagram,
                "markers": [{"kind": "point", "id": "M1", "x": 520, "y": 300}],
            },
        )
        self.assertEqual(r_edit.status_code, 200)
        self.assertGreater(len(r_edit.json()["diagram"]["nodes"]), len(diagram["nodes"]))


if __name__ == "__main__":
    unittest.main()
