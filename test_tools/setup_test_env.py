import os
import time

def create_dummy_file(path):
    with open(path, "w") as f:
        f.write("dummy video content")

def setup():
    base = r"d:\1_coding\Test_Env"
    
    dirs = {
        "Library": ["Scene01", "Scene02/Car", "Scene02/Bike"],
        "Watch": [],
        "Output": [],
        "Director": []
    }
    
    print(f"Setting up Test Environment at: {base}")
    
    if os.path.exists(base):
        print(f"[Warning] {base} already exists.")
    
    for main_dir, sub_dirs in dirs.items():
        root = os.path.join(base, main_dir)
        os.makedirs(root, exist_ok=True)
        print(f"Created: {root}")
        
        if main_dir == "Library":
            # Create dummy source files
            for sub in sub_dirs:
                sub_path = os.path.join(root, sub)
                os.makedirs(sub_path, exist_ok=True)
                
                # File 1: 422hq
                fname = f"Test_{sub.replace('/', '_')}_422hq.mp4"
                create_dummy_file(os.path.join(sub_path, fname))
                print(f"  + Generated: {sub}/{fname}")
                
                # File 2: Clean
                fname2 = f"Test_{sub.replace('/', '_')}_clean.mov"
                create_dummy_file(os.path.join(sub_path, fname2))
                print(f"  + Generated: {sub}/{fname2}")

    print("\n[Done] Test Environment Ready.")
    print(f"Library Root: {os.path.join(base, 'Library')}")
    print(f"Watch Folder: {os.path.join(base, 'Watch')}")
    print(f"Output Folder: {os.path.join(base, 'Output')}")
    print(f"Director Root: {os.path.join(base, 'Director')}")

if __name__ == "__main__":
    setup()
