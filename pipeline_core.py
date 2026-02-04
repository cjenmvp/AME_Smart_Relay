import os
import time
import threading
import shutil
import ame_utils # [Added]
import subprocess # [Added] for SyncBack
import json # [Added] for potential usage
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# Status Constants
STATUS_READY = "Ready"
STATUS_QUEUED = "Queued"
STATUS_PROCESSING = "Processing"
STATUS_COMPLETED = "Completed"
STATUS_FAILED = "Failed"

class RelayHandler(FileSystemEventHandler):
    def __init__(self, core_ref):
        self.core = core_ref
        
    def on_created(self, event):
        if event.is_directory: return
        # UI 업데이트 등을 위해 콜백 스레드 안전성 고려 필요할 수 있음
        self.core.process_single_relay_file(event.src_path, auto_mode=True)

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
        # Configurable Replacement
        self.find_kw = "422"
        self.replace_kw = "nclc"

        # Relay Watchdog
        self.observer = None
        self.relay_running = False
        self.on_log_message = None # f(msg)

    def start_relay_watchdog(self):
        if self.relay_running: return
        
        if not self.output_folder or not os.path.exists(self.output_folder):
            self._log_relay("[Error] Output 폴더가 설정되지 않았거나 없습니다.")
            return

        self.observer = Observer()
        handler = RelayHandler(self)
        self.observer.schedule(handler, self.output_folder, recursive=False)
        self.observer.start()
        self.relay_running = True
        self._log_relay(">>> Relay 시스템 가동 시작 (자동 감시 중)")

    def stop_relay_watchdog(self):
        if self.observer:
            self.observer.stop()
            self.observer.join()
        self.observer = None
        self.relay_running = False
        self._log_relay(">>> Relay 시스템 중지됨")

    def _log_relay(self, msg):
        if self.on_log_message:
            self.on_log_message(msg)
        else:
            print(f"[Relay] {msg}")

    def process_single_relay_file(self, full_path, auto_mode=False):
        """단일 파일에 대한 Relay 처리 (이동) 로직"""
        fname = os.path.basename(full_path)
        if not fname.lower().endswith(('.mov', '.mp4', '.mxf')):
            return False

        if not hasattr(self, 'matcher') or not self.matcher:
            # 자동 모드인데 매처가 없으면 리로드 시도
            if self.library_root: self.set_reference_root(self.library_root)
            if not getattr(self, 'matcher', None):
                self._log_relay("[Error] Library Matcher가 초기화되지 않았습니다.")
                return False

        # 안정화 대기 (자동 모드일 때만)
        if auto_mode:
            self._log_relay(f"[감지] 파일 안정화 대기 중: {fname}")
            if not self._wait_for_file_stable(full_path):
                self._log_relay(f"[Skip] 파일이 불안정하거나 잠김: {fname}")
                return False

        # [Modified] Decoding Logic
        decoded_rel_dir, decoded_filename = ame_utils.decode_filename_to_path(fname)
        
        target_rel_dir = None
        target_filename = fname
        
        if decoded_rel_dir:
            # Case 1: Encoded Filename
            target_rel_dir = decoded_rel_dir
            target_filename = decoded_filename
            # Remove AME suffix _1 if present on the decoded filename
            import re
            stem = ame_utils.get_stem(target_filename)
            clean_stem = re.sub(r'_\d+$', '', stem)
            target_filename = clean_stem + os.path.splitext(target_filename)[1]
            
        else:
             # Case 2: Legacy / Manual File (Use Structure Matcher)
             if not hasattr(self, 'matcher') or not self.matcher:
                 # 자동 모드인데 매처가 없으면 리로드 시도
                 if self.library_root: self.set_reference_root(self.library_root)
                 if not getattr(self, 'matcher', None):
                     self._log_relay("[Error] Library Matcher가 초기화되지 않았습니다.")
                     return False

             stem = ame_utils.get_stem(fname)
             target_rel_dir = self.matcher.find_original(stem)
             # Clean filename suffix
             clean_stem = re.sub(r'_\d+$', '', stem)
             target_filename = clean_stem + os.path.splitext(fname)[1]

        if target_rel_dir:
            target_dir_name = ame_utils.calculate_target_path(
                target_rel_dir, 
                self.final_dest, 
                find_kw=self.find_kw, 
                replace_kw=self.replace_kw 
            )
            
            full_dest_folder = os.path.join(self.final_dest, target_dir_name)
            
            suc, msg = ame_utils.safe_move_file(full_path, full_dest_folder, target_filename)
            if suc:
                self._log_relay(f"[이동 완료] {fname} -> {target_dir_name}/{target_filename}")
                return True
            else:
                if "제자리" not in msg:
                    self._log_relay(f"[Fail] {fname}: {msg}")
        else:
            if not auto_mode: # 수동일 때만 로그 권장
                self._log_relay(f"[Skip] 매칭 원본 없음: {fname}")
        
        return False

    def _wait_for_file_stable(self, path, timeout=600):
        """파일이 쓰기 완료될 때까지 대기"""
        last_size = -1
        stable_count = 0
        for _ in range(timeout):
            try:
                if not os.path.exists(path): return False
                size = os.path.getsize(path)
                if size == last_size and size > 0:
                    stable_count += 1
                else:
                    stable_count = 0
                last_size = size
                
                if stable_count >= 3:
                     # 파일 핸들러 오픈 테스트
                     try: 
                         with open(path, 'ab'): pass
                         return True
                     except: stable_count = 0
            except: pass
            time.sleep(1)
        return False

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
            
            # [Modified] Path Encoding Logic
            new_name = fname
            if hasattr(self, 'library_root') and self.library_root and job.source_path.startswith(self.library_root):
                try:
                    rel_path = os.path.relpath(job.source_path, self.library_root)
                    new_name = ame_utils.encode_path_to_filename(rel_path)
                except:
                    pass # Fallback to original name
            
            # Use .tmp extension first
            dest_tmp = os.path.join(self.watch_folder, "_" + new_name + ".tmp")
            dest_final = os.path.join(self.watch_folder, new_name)
            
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

    # [Modified] Step 2: Separate Reorganization Logic (Refactored)
    def reorganize_output_files(self, callback_log=None):
        if not self.output_folder or not os.path.exists(self.output_folder):
            if callback_log: callback_log("[Error] Output folder not found.")
            return

        # 임시로 로깅 콜백 연결
        old_cb = self.on_log_message
        if callback_log: self.on_log_message = callback_log

        if callback_log: callback_log(f"[Reorg] Scanning {self.output_folder}...")
        
        moved_count = 0
        try:
            for fname in os.listdir(self.output_folder):
                full_path = os.path.join(self.output_folder, fname)
                if os.path.isfile(full_path):
                    # 수동 모드로 처리 (auto_mode=False) -> 안정화 대기 없이 즉시 처리 시도
                    if self.process_single_relay_file(full_path, auto_mode=False):
                        moved_count += 1
        finally:
            self.on_log_message = old_cb # 복원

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

    # [Added] SyncBack Integration
    def run_syncback(self, exe_path, profile_name, callback_log=None):
        if not exe_path or not os.path.exists(exe_path):
            if callback_log: callback_log("[SyncBack] Error: Executable not found.")
            return False
        if not profile_name:
             if callback_log: callback_log("[SyncBack] Error: Profile name is empty.")
             return False
        
        cmd = [exe_path, "-m", profile_name]
        if callback_log: callback_log(f"[SyncBack] Starting profile '{profile_name}'...")
        
        try:
            # Using subprocess.run to wait for completion (Blocking)
            # SyncBackPro returns 0 on success.
            # Reference: https://help.2brightsparks.com/support/solutions/articles/43000335856-command-line-parameters
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode == 0:
                if callback_log: callback_log(f"[SyncBack] Success.")
                return True
            else:
                 if callback_log: callback_log(f"[SyncBack] Finished with Code {result.returncode}. (Check Logs)")
                 # Note: SyncBack might return non-zero for warnings too.
                 return False
        except Exception as e:
            if callback_log: callback_log(f"[SyncBack] Exception: {e}")
            return False

    def run_relay_task(self, output_root: str, ref_root: str, director_root: str, del_local: bool, kw_find: str, kw_replace: str, syncback_exe: str = "", syncback_profile: str = ""):
         """
         UI 스레드와 분리되어 실행되는 Relay 메인 함수
         1. 매개변수 설정
         2. reorganize_output_files 실행
         """
         # UI에서 전달받은 값 설정
         self.output_folder = output_root
         self.library_root = ref_root
         self.final_dest = director_root
         self.find_kw = kw_find
         self.replace_kw = kw_replace
         
         # 필요시 매처 초기화
         if not hasattr(self, 'matcher') or not self.matcher:
             self.set_reference_root(ref_root)

         def log_wrapper(msg):
             # UI 콜백이 연결되어 있다며 호출하겠지만, 여기서는 print로 fallback하거나 
             # self.on_job_update를 System 메시지로 활용 가능
             if self.on_job_update:
                 self.on_job_update("SYSTEM", "Info", 0, msg)
             else:
                 print(f"[Relay] {msg}")

         log_wrapper(f"Relay 작업 시작: Output={output_root} -> Director={director_root}")
         
         # 실행
         self.reorganize_output_files(callback_log=log_wrapper)
         
         # [Added] SyncBack Trigger
         if syncback_exe and syncback_profile:
             log_wrapper(">>> SyncBack 동기화 요청 중...")
             self.run_syncback(syncback_exe, syncback_profile, callback_log=log_wrapper)

         
         # 복사 후 삭제 옵션 처리
         if del_local:
            log_wrapper("로컬 파일 정리 (옵션 켜짐)...")
            # reorganize_output_files가 성공적으로 이동했다면 원본은 이미 없을 수 있음(shutil.move 사용시).
            # 하지만 안전을 위해 남은 파일 체크 등 추가 로직이 필요할 수 있음.
            # safe_move_file은 shutil.move를 쓰므로 원본이 삭제됨.
            # 따라서 별도의 삭제 로직은 불필요할 수 있으나, 만약 move가 실패한 파일이 있다면 남겨야 함.
            pass
            
         log_wrapper("Relay 작업 완료.")
