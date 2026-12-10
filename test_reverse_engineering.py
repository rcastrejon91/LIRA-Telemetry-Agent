import unittest
from reverse_engineering import analyze_artifact, dispatch_tool

class StaticInspectionTests(unittest.TestCase):
    def test_python_structure(self):
        report = analyze_artifact("python", "import math\nclass Robot:\n    def status(self):\n        return 1\n", True)
        self.assertEqual([d["name"] for d in report["analysis"]["definitions"]], ["Robot", "status"])
        self.assertEqual(report["analysis"]["imports"][0]["module"], "math")

    def test_never_executes(self):
        report = analyze_artifact("python", "raise RuntimeError('must not execute')", True)
        self.assertEqual(report["analysis"]["top_level_statements"], 1)

    def test_json_values_not_returned(self):
        report = analyze_artifact("json", '{"secret": "do-not-echo", "items": [1,true,null]}', True)
        self.assertNotIn("do-not-echo", str(report))
        self.assertNotIn("secret", str(report))
        self.assertEqual(report["analysis"]["value_types"]["number"], 1)

    def test_limits_and_authorization(self):
        for args in [("python", "pass", False), ("python", "x"*12001, True), ("python", "def :", True), ("binary", "x", True)]:
            with self.assertRaises(ValueError):
                analyze_artifact(*args)

    def test_tool_dispatch_is_allowlisted(self):
        with self.assertRaises(ValueError):
            dispatch_tool("run_shell", {"command": "pwd"})
        self.assertEqual(dispatch_tool("analyze_artifact", {"kind":"json","source":"{}","authorized":True})["kind"], "json")

    def test_source_literals_not_returned(self):
        report = analyze_artifact("python", 'value = "do-not-echo"', True)
        self.assertNotIn("do-not-echo", str(report))

if __name__ == "__main__":
    unittest.main()
