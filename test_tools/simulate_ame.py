import sys
import os
import time
import shutil
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

class AMESimulator(FileSystemEventHandler):
    def __init__(self, output_dir):
        self.output_dir = output_dir

    def on_created(self, event):
        if event.is_directory: return
        
        filename = os.path.basename(event.src_path)
        if not filename.lower().endswith(('.mp4', '.mov', '.mxf', '.avi')): return
        if filename.startswith('.'): return # Skip temp files
        
        print(f"\n[AME Sim] Detected: {filename}")
        print("  -> Rendering... (Simulating 3s delay)")
        time.sleep(3)
        
        # Simulate AME Output: changing suffix or adding _1
        # Logic: If '422hq' in name, maybe remove it? Or just add _1.
        # User's case: Input '..._422hq.mov' -> AME Output '..._422hq_1.mov' (Standard AME)
        
        name, ext = os.path.splitext(filename)
        new_name = f"{name}_1{ext}"
        dest_path = os.path.join(self.output_dir, new_name)
        
        # Copy file (Simulate Render)
        try:
            shutil.copy2(event.src_path, dest_path)
            print(f"  -> [Finished] Saved to Output: {new_name}")
        except Exception as e:
            print(f"  -> [Error] {e}")

if __name__ == "__main__":
    watch_dir = r"d:\1_coding\Test_Env\Watch"
    output_dir = r"d:\1_coding\Test_Env\Output"
    
    if not os.path.exists(watch_dir) or not os.path.exists(output_dir):
        print("[Error] Test Environment not found. Run 'setup_test_env.py' first.")
        sys.exit(1)
        
    print(f"=== AME Simulator Running ===")
    print(f"Monitoring: {watch_dir}")
    print(f"Output to:  {output_dir}")
    print("Press Ctrl+C to stop.")
    
    observer = Observer()
    observer.schedule(AMESimulator(output_dir), watch_dir, recursive=False)
    observer.start()
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()
