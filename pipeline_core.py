import os
import time
import threading
import shutil
import ame_utils

# Status Constants
STATUS_READY = "Ready"
STATUS_QUEUED = "Queued"
STATUS_PROCESSING = "Processing"
STATUS_COMPLETED = "Completed"
STATUS_FAILED = "Failed"

class Job:
    def __init__(self, source_path):
        self.id = str(abs(hash(source_path + str(time.time()))))
        self.source_path = source_path
        self.status = STATUS_READY
        self.progress = 0
        self.message = "Initialized"
        self.result_path = ""

class PipelineCore:
    def __init__(self):
        self.watch_folder = ""
        self.output_folder = ""
        self.final_dest = r"C:\DrivingPlates_Rendered"
        
        self.jobs = [] # List of Job objects
        self.is_running = False
        self.worker_thread = None
        
        # Callback: func(job_id, status, progress, message)
        self.on_job_update = None 

        # Configurable Replacement
        self.find_kw = "422"
        self.replace_kw = "nclc"

    def set_reference_root(self, root):
        self.library_root = root
        if os.path.exists(root):
             self.matcher = ame_utils.StructureMatcher(root) # Initialize Matcher

    def create_job(self, source_path):
        job = Job(source_path)
        job.status = STATUS_QUEUED
        self.jobs.append(job)
        return job

    def start_queue(self):
        if not self.is_running:
            self.is_running = True
            self.worker_thread = threading.Thread(target=self._process_queue)
            self.worker_thread.start()
        elif self.worker_thread and not self.worker_thread.is_alive():
             self.is_running = True
             self.worker_thread = threading.Thread(target=self._process_queue)
             self.worker_thread.start()

    def _update_job(self, job, status, progress, msg):
        job.status = status
        job.progress = progress
        job.message = msg
        if self.on_job_update:
            self.on_job_update(job.id, status, progress, msg)

    def _process_queue(self):
        while self.is_running:
            # Find next queued job
            pending = [j for j in self.jobs if j.status == STATUS_QUEUED]
            if not pending:
                self.is_running = False
                break
                
            job = pending[0]
            self._process_single_job(job)

    def _process_single_job(self, job):
        try:
            self._update_job(job, STATUS_PROCESSING, 0, "Starting...")
            
            # --- 1. Atomic Copy to Watch Folder ---
            if not self.watch_folder or not os.path.exists(self.watch_folder):
                raise Exception("Watch Folder not configured/found")
                
            fname = os.path.basename(job.source_path)
            # Use .tmp extension first
            dest_tmp = os.path.join(self.watch_folder, "_" + fname + ".tmp")
            dest_final = os.path.join(self.watch_folder, fname)
            
            self._update_job(job, STATUS_PROCESSING, 10, "Copying to Watch Folder...")
            
            # Safe Copy with Retries
            if self._safe_copy(job.source_path, dest_tmp):
                 # Rename to trigger AME
                time.sleep(0.5)
                try:
                    if os.path.exists(dest_final):
                        try: os.remove(dest_final)
                        except OSError: pass
                        
                    os.rename(dest_tmp, dest_final)
                    self._update_job(job, STATUS_COMPLETED, 100, "Sent to AME") # [Modified] Stop here
                except Exception as e:
                    raise Exception(f"Rename Failed: {e}")
            else:
                raise Exception("Copy Failed (File in Use?)")

        except Exception as e:
            print(f"[Core] Job Failed: {e}")
            self._update_job(job, STATUS_FAILED, 0, str(e))

    # [Added] Step 2: Separate Reorganization Logic
    def reorganize_output_files(self, callback_log=None):
        if not self.output_folder or not os.path.exists(self.output_folder):
            if callback_log: callback_log("[Error] Output folder not found.")
            return

        if not hasattr(self, 'matcher') or not self.matcher:
            if callback_log: callback_log("[Error] Library Matcher not initialized.")
            return

        if callback_log: callback_log(f"[Reorg] Scanning {self.output_folder}...")
        
        moved_count = 0
        for fname in os.listdir(self.output_folder):
            if not fname.lower().endswith(('.mov', '.mp4', '.mxf')):
                continue
                
            full_path = os.path.join(self.output_folder, fname)
            
            # Check stability before moving
            if not self._is_file_stable(full_path):
                if callback_log: callback_log(f"[Skip] File unstable: {fname}")
                continue
                
            stem = ame_utils.get_stem(fname)
            original_rel = self.matcher.find_original(stem)
            
            if original_rel:
                target_dir_name, target_stem = ame_utils.calculate_target_path(
                    original_rel, 
                    self.final_dest, 
                    find_kw=self.find_kw, 
                    replace_kw=self.replace_kw 
                )
                
                full_dest_folder = os.path.join(self.final_dest, target_dir_name)
                new_filename = target_stem + os.path.splitext(full_path)[1]
                
                # Move
                suc, msg = ame_utils.safe_move_file(full_path, full_dest_folder, new_filename)
                if suc:
                    if callback_log: callback_log(f"[Moved] {fname} -> {new_filename}")
                    moved_count += 1
                else:
                     if callback_log: callback_log(f"[Fail] {fname}: {msg}")
            else:
                if callback_log: callback_log(f"[Skip] No match found for: {fname}")
                
        if callback_log: callback_log(f"[Reorg] Complete. Moved {moved_count} files.")

    def _is_file_stable(self, path):
        # Check if file size is constant for 1 sec
        try:
            s1 = os.path.getsize(path)
            time.sleep(1)
            s2 = os.path.getsize(path)
            return s1 == s2 and s1 > 0
        except:
            return False

    def _safe_copy(self, src, dst, retries=5, delay=1.0):
        for i in range(retries):
            try:
                shutil.copy2(src, dst)
                return True
            except PermissionError:
                time.sleep(delay)
            except Exception as e:
                print(f"[Core] Copy Error: {e}")
                time.sleep(delay)
        return False
