import copy
import json
from pathlib import Path
import unittest

from woc_osm.package import gameplay_hash

from jsonschema import Draft7Validator


CONTENT = Path(__file__).resolve().parents[3] / "content"


class CharacterSchemasTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.validators = {}
        for name in ("characters", "initial-state"):
            schema = json.loads((CONTENT / f"{name}-v1.schema.json").read_text(encoding="utf-8"))
            Draft7Validator.check_schema(schema)
            cls.validators[name] = Draft7Validator(schema)

    def test_definition_shapes_and_bounds(self):
        resident = {"id": "resident-ada", "name": "Ada", "tier": "Resident", "homeLocationId": "home",
                    "job": {"workLocationId": "work", "startMinute": 480, "endMinute": 960},
                    "sleep": {"startMinute": 1320, "endMinute": 360},
                    "attributes": {"strength": 0, "endurance": 100, "focus": 50, "intelligence": 50},
                    "relationshipIds": ["ambient-01"]}
        ambient = {"id": "ambient-01", "name": "Passant", "tier": "Ambient", "patrolNodeIds": ["a", "b"]}
        validate = self.validators["characters"].is_valid
        self.assertTrue(validate({"version": 1, "characters": [resident, ambient]}))
        invalid = copy.deepcopy(resident)
        invalid["attributes"]["focus"] = 101
        self.assertFalse(validate({"version": 1, "characters": [invalid]}))

        invalid = copy.deepcopy(ambient)
        invalid["patrolNodeIds"] = ["a", "a"]
        self.assertFalse(validate({"version": 1, "characters": [invalid]}))
        invalid = copy.deepcopy(ambient)
        invalid["homeLocationId"] = "home"
        self.assertFalse(validate({"version": 1, "characters": [invalid]}))

    def test_gameplay_hash_vectors(self):
        vectors = json.loads((CONTENT / "gameplay-hash-vectors.json").read_text(encoding="utf-8"))
        for vector in vectors:
            self.assertEqual(gameplay_hash(vector["modules"]), vector["hash"])

    def test_initial_state_shapes_and_bounds(self):
        validate = self.validators["initial-state"].is_valid
        resident = {"characterId": "ada", "position": {"node": "a"}, "cash": 0, "bankBalance": 9007199254740991}
        ambient = {"characterId": "ambient-01", "position": {"edge": "ab", "offsetMm": 1}}
        self.assertTrue(validate({"version": 1, "characters": [resident, ambient]}))
        invalid = copy.deepcopy(resident)
        invalid["bankBalance"] += 1
        self.assertFalse(validate({"version": 1, "characters": [invalid]}))
        del invalid["bankBalance"]
        self.assertFalse(validate({"version": 1, "characters": [invalid]}))
        invalid = copy.deepcopy(ambient)
        invalid["position"]["offsetMm"] = 0
        self.assertFalse(validate({"version": 1, "characters": [invalid]}))


if __name__ == "__main__":
    unittest.main()
