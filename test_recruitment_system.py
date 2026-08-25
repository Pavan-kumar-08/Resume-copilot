import unittest
from bson import ObjectId
from database.mongo_config import get_db_connection
from app import ai_parse_resume

class TestRecruitmentPipeline(unittest.TestCase):

    def setUp(self):
        self.db = get_db_connection()
        self.candidates_col = self.db["candidates"]
        self.jobs_col = self.db["jobs"]

    def test_database_connection(self):
        """Test independent database cluster connectivity."""
        self.assertIsNotNone(self.db.name)

    def test_ai_resume_parser(self):
        """Test AI resume extraction and scoring logic."""
        sample_resume = "Pavan Kumar. Email: pavan@example.com. Skills: Python, Flask, MongoDB, Machine Learning. 2 years experience."
        parsed = ai_parse_resume(sample_resume)
        self.assertIn("name", parsed)
        self.assertIn("skills", parsed)
        self.assertGreaterEqual(parsed["ats_score"], 0)

    def test_end_to_end_candidate_lifecycle(self):
        """Test end-to-end workflow: Insertion -> Query -> Status Update -> Cleanup."""
        test_doc = {
            "name": "Integration Test Candidate",
            "email": "test.candidate@test.com",
            "skills": ["python", "docker"],
            "ats_score": 85,
            "status": "Applied"
        }
        res = self.candidates_col.insert_one(test_doc)
        inserted_id = res.inserted_id
        self.assertIsNotNone(inserted_id)

        # Update candidate status stage
        self.candidates_col.update_one({"_id": inserted_id}, {"$set": {"status": "Interview"}})
        updated = self.candidates_col.find_one({"_id": inserted_id})
        self.assertEqual(updated["status"], "Interview")

        # Cleanup
        self.candidates_col.delete_one({"_id": inserted_id})

if __name__ == "__main__":
    unittest.main()