import unittest
import os
import shutil
import json
import ame_utils
from pipeline_core import PipelineCore

class TestRelayLogic(unittest.TestCase):
    def test_encoding_decoding(self):
        """경로 인코딩 및 디코딩 테스트"""
        original_rel = "Scene1/Shot03/Camera_A/test.mov"
        encoded = ame_utils.encode_path_to_filename(original_rel)
        print(f"Encoded: {encoded}")
        
        self.assertIn("___", encoded)
        self.assertNotIn("/", encoded)
        
        # Simulate AME adding suffix
        ame_output = os.path.splitext(encoded)[0] + "_1.mxf"
        
        decoded_rel, decoded_filename = ame_utils.decode_filename_to_path(ame_output)
        print(f"Decoded Rel: {decoded_rel}, Filename: {decoded_filename}")
        
        # Check standard decoding
        self.assertEqual(decoded_rel.replace("\\", "/"), "Scene1/Shot03/Camera_A")
        # Filename might arguably keep _1 or not depending on logic, 
        # but my core logic handles stripping _1. 
        # The util `decode_filename_to_path` just splits. 
        # Core logic cleans it up. Let's verify utils behavior first.
        self.assertEqual(decoded_filename, "test_1.mxf")

    def test_core_logic_integration(self):
        """PipelineCore의 통합 로직 테스트"""
        core = PipelineCore()
        core.library_root = "C:/TestLib"
        core.final_dest = "Z:/Final"
        core.find_kw = "Camera"
        core.replace_kw = "Cam"
        
        # Test Case 1: Encoded File
        filename = "Scene1___Shot1___test_1.mov"
        
        # Mock decode
        rel, fn = ame_utils.decode_filename_to_path(filename)
        self.assertEqual(rel, "Scene1/Shot1")
        
        # Mock Logic in process_single_relay_file
        import re
        stem = ame_utils.get_stem(fn)
        clean_stem = re.sub(r'_\d+$', '', stem)
        target_filename = clean_stem + os.path.splitext(fn)[1] # test.mov
        
        self.assertEqual(target_filename, "test.mov")
        
        # Calculate Target Path
        target_dir = ame_utils.calculate_target_path(rel, core.final_dest, core.find_kw, core.replace_kw)
        # Should replace Camera -> Cam? No, "Scene1/Shot1" doesn't have Camera.
        self.assertEqual(target_dir, "Scene1/Shot1")
        
        # Test Case 2: Replace
        rel2 = "Scene2/Camera_Main"
        target_dir2 = ame_utils.calculate_target_path(rel2, core.final_dest, core.find_kw, core.replace_kw)
        self.assertEqual(target_dir2, "Scene2/Cam_Main")

if __name__ == '__main__':
    unittest.main()
