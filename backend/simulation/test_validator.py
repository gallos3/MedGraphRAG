import unittest
import os
import json
from graph_validator import validate_graph_file

class TestGraphValidator(unittest.TestCase):
    def setUp(self):
        self.sample_path = os.path.join(os.path.dirname(__file__), "scenarios", "approved", "sample_stemi.json")

    def test_valid_graph(self):
        result = validate_graph_file(self.sample_path)
        self.assertTrue(result["valid"], f"Graph should be valid, but got errors: {result.get('errors')}")

    def test_missing_required_key(self):
        with open(self.sample_path, 'r', encoding='utf-8') as f:
            graph = json.load(f)
        
        # Remove a required key
        del graph["governance"]
        
        # We test directly by writing a temporary bad file or just using the internal function
        from graph_validator import validate_scenario_graph
        result = validate_scenario_graph(graph)
        self.assertFalse(result["valid"])
        self.assertTrue(any("Missing required top-level key: governance" in err for err in result["errors"]))

    def test_invalid_validation_status(self):
        with open(self.sample_path, 'r', encoding='utf-8') as f:
            graph = json.load(f)
            
        graph["governance"]["validation_status"] = "super_draft"
        from graph_validator import validate_scenario_graph
        result = validate_scenario_graph(graph)
        self.assertFalse(result["valid"])
        self.assertTrue(any("Invalid validation_status" in err for err in result["errors"]))

if __name__ == '__main__':
    unittest.main()
