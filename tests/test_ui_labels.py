import unittest

from app.state import Workspace
from app.ui_helpers import assessment_label, question_label, vendor_label


class HumanReadableLabelTests(unittest.TestCase):
    def setUp(self):
        self.workspace = Workspace.load()

    def test_prominent_labels_hide_machine_identifiers(self):
        vendor = self.workspace.rows("vendor")[0]
        assessment = self.workspace.rows("assessment")[0]
        question = self.workspace.rows("question")[0]
        self.assertEqual(vendor_label(self.workspace, vendor["vendor_id"]), vendor["vendor_name"])
        self.assertNotIn(vendor["vendor_id"], vendor_label(self.workspace, vendor["vendor_id"]))
        self.assertEqual(assessment_label(assessment), "Initial assessment · Submitted")
        self.assertNotIn(assessment["assessment_id"], assessment_label(assessment))
        self.assertEqual(question_label(question), question["question_text"])
        self.assertNotIn(question["question_id"], question_label(question))


if __name__ == "__main__":
    unittest.main()
