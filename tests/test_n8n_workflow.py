"""The n8n workflow file is importable as-is and wired the way the app expects.

Found in the final end-to-end check: the file had no webhookId on its webhook node,
so after a re-import n8n reported the workflow active but answered every call with
404 "webhook is not registered". These checks need no running n8n.
"""

import json
import unittest

from app.config import PROJECT_ROOT

WORKFLOW = PROJECT_ROOT / "n8n" / "product-design-visual-research.json"


# The Docker image leaves n8n/ out (.dockerignore), so these repository checks skip there.
@unittest.skipUnless(WORKFLOW.exists(), "n8n workflow file not present (e.g. inside the Docker image)")
class WorkflowFileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW.read_text(encoding="utf-8"))
        cls.nodes = {node["name"]: node for node in cls.workflow["nodes"]}

    def test_webhook_can_be_registered(self):
        hook = self.nodes["POST Webhook"]
        self.assertTrue(hook.get("webhookId"), "n8n cannot register a webhook without webhookId")
        self.assertEqual(hook["parameters"]["httpMethod"], "POST")
        self.assertEqual(hook["parameters"]["path"], "product-design-visual-research")

    def test_send_only_branch_skips_research(self):
        connections = self.workflow["connections"]
        supplied = connections["Examples Supplied?"]["main"]
        self.assertEqual([c["node"] for c in supplied[0]], ["Use Supplied Examples"])   # true
        self.assertEqual([c["node"] for c in supplied[1]], ["Prepare Sources"])         # false
        after = connections["Use Supplied Examples"]["main"][0]
        self.assertEqual([c["node"] for c in after], ["Prepare Email"])

    def test_no_credential_ids_are_committed(self):
        for node in self.workflow["nodes"]:
            for credential in (node.get("credentials") or {}).values():
                self.assertIsNone(credential.get("id"), node["name"])


if __name__ == "__main__":
    unittest.main()
