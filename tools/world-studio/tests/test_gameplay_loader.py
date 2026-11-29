import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
CLI = ROOT / "build/native" / ("woc_cli.exe" if os.name == "nt" else "woc_cli")
SOURCE = ROOT / "content/public/worlds/breakwater"


class GameplayLoaderTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.world = Path(self.temp.name) / "world"
        shutil.copytree(SOURCE, self.world)

    def read(self, path):
        return json.loads((self.world / path).read_text(encoding="utf-8"))

    def write(self, path, value):
        (self.world / path).write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    def edit_module(self, role, mutate):
        path = f"gameplay/{role}.json"
        data = self.read(path)
        mutate(data)
        self.write(path, data)
        blob = (self.world / path).read_bytes()
        manifest = self.read("manifest.json")
        descriptor = next(item for item in manifest["modules"] if item["role"] == role)
        descriptor["sha256"] = hashlib.sha256(blob).hexdigest()
        descriptor["bytes"] = len(blob)
        self.write("manifest.json", manifest)

    def run_host(self):
        return subprocess.run([str(CLI), "--world", str(self.world)], input=b"", capture_output=True, timeout=30)

    def test_valid_and_legacy(self):
        self.assertEqual(self.run_host().returncode, 0)
        manifest = self.read("manifest.json")
        del manifest["modules"]
        self.write("manifest.json", manifest)
        self.assertEqual(self.run_host().returncode, 0)

    def test_runtime_uses_module_values(self):
        self.edit_module("characters", lambda d: d["characters"][0].update(name="Geändert"))
        self.edit_module("initial-state", lambda d: d["characters"][0].update(cash=321, position={"node": "access-cafe"}))
        frames = [
            {"op": "open", "connection": 1},
            {"op": "send", "connection": 1, "message": {"protocolVersion": 4, "type": "Hello", "requestId": "hello", "payload": {}}},
            {"op": "send", "connection": 1, "message": {"protocolVersion": 4, "type": "Command", "requestId": "acquire", "payload": {"action": "AcquireCharacter", "characterId": "resident-ada"}}},
            {"op": "send", "connection": 1, "message": {"protocolVersion": 4, "type": "SnapshotRequest", "requestId": "snapshot", "payload": {}}},
        ]
        result = subprocess.run([str(CLI), "--world", str(self.world)], input="".join(json.dumps(frame) + "\n" for frame in frames).encode(), capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        snapshot = json.loads(result.stdout.splitlines()[-1])[0]["message"]["payload"]
        self.assertEqual(len(snapshot["characters"]), 6)
        self.assertEqual(snapshot["characters"][0]["name"], "Geändert")
        self.assertEqual(snapshot["controlled"]["cash"], 321)
        self.assertEqual(snapshot["controlled"]["locationId"], "cafe")

    def test_population_limit(self):
        def add_definitions(document, count):
            for i in range(count):
                entry = dict(document["characters"][0])
                entry["id"] = f"resident-extra-{i}"
                document["characters"].append(entry)

        def add_states(document):
            for i in range(58):
                document["characters"].append({"characterId": f"resident-extra-{i}", "position": {"node": "spawn"}, "cash": 0, "bankBalance": 0})

        self.edit_module("characters", lambda document: add_definitions(document, 58))
        self.edit_module("initial-state", add_states)
        self.assertEqual(self.run_host().returncode, 0)
        self.edit_module("characters", lambda document: add_definitions(document, 1))
        self.assertNotEqual(self.run_host().returncode, 0)

    def test_semantic_rejections(self):
        cases = [
            ("characters", lambda d: d["characters"].append(d["characters"][0]), "id"),
            ("characters", lambda d: d["characters"][0].update(homeLocationId="missing"), "homeLocationId"),
            ("characters", lambda d: d["characters"][0]["job"].update(workLocationId="spawn"), "workLocationId"),
            ("characters", lambda d: d["characters"][0]["job"].update(startMinute=1000), "job"),
            ("characters", lambda d: d["characters"][0]["sleep"].update(startMinute=480, endMinute=600), "job/sleep"),
            ("characters", lambda d: d["characters"][0]["sleep"].update(startMinute=500, endMinute=500), "sleep"),
            ("characters", lambda d: d["characters"][0]["attributes"].update(focus=101), "focus"),
            ("characters", lambda d: d["characters"][0].update(relationshipIds=["missing"]), "relationshipIds"),
            ("characters", lambda d: d["characters"][0].update(relationshipIds=["resident-ada"]), "relationshipIds"),
            ("characters", lambda d: d["characters"][0].update(relationshipIds=["resident-ben", "resident-ben"]), "relationshipIds"),
            ("characters", lambda d: d["characters"][2].update(patrolNodeIds=["spawn", "missing"]), "patrolNodeIds"),
            ("characters", lambda d: d.update(characters=[d["characters"][2]]), "tier"),
            ("initial-state", lambda d: d["characters"][0].update(position={"node": "civic-avenue-06"}), "position.node"),
            ("initial-state", lambda d: d["characters"][0].update(position={"edge": "civic-avenue-06", "offsetMm": 1000000}), "position"),
            ("initial-state", lambda d: d["characters"][0].update(cash=-1), "cash"),
            ("initial-state", lambda d: d["characters"][0].update(bankBalance=9007199254740992), "bankBalance"),
            ("initial-state", lambda d: d["characters"][-1].update(cash=0, bankBalance=0), "cash/bankBalance"),
            ("initial-state", lambda d: d["characters"].pop(), "characterId"),
        ]
        for role, mutate, field in cases:
            with self.subTest(field=field):
                shutil.rmtree(self.world)
                shutil.copytree(SOURCE, self.world)
                self.edit_module(role, mutate)
                result = self.run_host()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(field, result.stderr.decode(errors="replace"))

    def test_module_descriptor_and_bytes_rejections(self):
        for mutation in ("missing", "capability", "duplicate", "path", "hash", "size"):
            with self.subTest(mutation=mutation):
                shutil.rmtree(self.world)
                shutil.copytree(SOURCE, self.world)
                manifest = self.read("manifest.json")
                modules = manifest["modules"]
                if mutation == "missing": modules.pop()
                if mutation == "capability": modules[0]["capability"] = "unknown"
                if mutation == "duplicate": modules.append(modules[0])
                if mutation == "path": modules[0]["path"] = "gameplay/wrong.json"
                if mutation == "hash": modules[0]["sha256"] = "0" * 64
                if mutation == "size": modules[0]["bytes"] += 1
                self.write("manifest.json", manifest)
                self.assertNotEqual(self.run_host().returncode, 0)


if __name__ == "__main__":
    unittest.main()
