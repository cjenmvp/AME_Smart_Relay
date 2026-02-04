import unittest
import os
import json
import tempfile
import shutil

class TestTagLogic(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.json_path = os.path.join(self.test_dir, "metadata.json")
        self.tag_db = {}
        
    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_save_load_tags(self):
        # 1. Save Tags
        self.tag_db["C:/Test/File.mov"] = ["night", "car"]
        self.tag_db["C:/Test/Scene1"] = ["exterior"]
        
        with open(self.json_path, 'w', encoding='utf-8') as f:
            json.dump(self.tag_db, f, indent=4)
            
        # 2. Load Tags
        loaded_db = {}
        with open(self.json_path, 'r', encoding='utf-8') as f:
            loaded_db = json.load(f)
            
        self.assertEqual(loaded_db["C:/Test/File.mov"], ["night", "car"])
        self.assertEqual(loaded_db["C:/Test/Scene1"], ["exterior"])

    def test_filter_logic(self):
        # Mock Logic for Filter
        self.tag_db = {
            "root/file1": ["tag1", "tag2"],
            "root/file2": ["tag3"]
        }
        
        search_key = "tag1"
        
        # Test file1
        tags1 = self.tag_db.get("root/file1", [])
        match1 = any(search_key in t for t in tags1)
        self.assertTrue(match1)
        
        # Test file2
        tags2 = self.tag_db.get("root/file2", [])
        match2 = any(search_key in t for t in tags2)
        self.assertFalse(match2)

if __name__ == '__main__':
    unittest.main()
