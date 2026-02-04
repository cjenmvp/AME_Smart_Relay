import tkinter as tk
from tkinter import filedialog, scrolledtext, messagebox
import os
import time
import shutil
import json
import threading
import re # [Added] for regex
import platform # [Added] for OS detection
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
import ame_utils  # 위에서 만든 파일 import

# ==========================================
# 설정
# ==========================================
CONFIG_FILE = "config_relay.json"

class RelayHandler(FileSystemEventHandler):
    """파일 이벤트를 처리하는 핸들러"""
    def __init__(self, app_ref, output_root, ref_root):
        self.app = app_ref
        self.log = app_ref.log
        self.output_root = output_root
        self.ref_root = ref_root
        
        # Matcher 초기화
        self.matcher = None
        self.refresh_matcher()

    def refresh_matcher(self):
        """기준 폴더가 변경되었을 때 맵을 다시 그림"""
        if os.path.exists(self.ref_root):
            self.matcher = ame_utils.StructureMatcher(self.ref_root)
            self.log(f"[초기화] Reference 맵핑 완료: {len(self.matcher.ref_map)}개 파일 인덱싱됨")
        else:
            self.log("[경고] Reference 경로가 존재하지 않습니다.")

    def wait_for_file(self, filepath):
        """AME가 파일을 다 쓸 때까지 대기 (파일 잠금 확인)"""
        last_size = -1
        stable_count = 0
        retries = 0
        max_retries = 600  # 10분 대기

        while retries < max_retries:
            try:
                if not os.path.exists(filepath): return False # 파일이 사라지면 중단
                
                size = os.path.getsize(filepath)
                if size == last_size and size > 0:
                    stable_count += 1
                else:
                    stable_count = 0
                
                last_size = size
                
                # 사이즈가 3초간 변동 없고, 파일 열기가 가능하면 완료로 간주
                if stable_count >= 3:
                    try:
                        with open(filepath, 'ab'): pass
                        return True
                    except OSError:
                        stable_count = 0 # 아직 다른 프로세스가 잡고 있음
                
                time.sleep(1)
                retries += 1
            except OSError:
                time.sleep(1)
                retries += 1
        return False

    def process_file(self, filename):
        """실제 파일 분류 로직 (on_created와 manual_scan에서 공통 사용)"""
        # 영상 파일만 처리
        if not filename.lower().endswith(('.mp4', '.mov', '.avi', '.mxf')): 
            return

        # 대기 (이미 다른 스레드에서 처리중인지 체크할 필요가 있을 수 있음)
        self.log(f"[감지] 검토 시작: {os.path.basename(filename)}")
        
        if self.wait_for_file(filename):
            try:
                current_stem = ame_utils.get_stem(os.path.basename(filename))
                
                if not self.matcher:
                    self.log("[에러] Matcher가 없습니다.")
                    return

                # 1. 원본 폴더 찾기 ( ame_utils에서 _1 제거 및 대소문자 매칭 수행 )
                target_rel_dir = self.matcher.find_original(current_stem)
                
                if not target_rel_dir:
                    self.log(f"[패스] 매칭되는 원본 없음: {current_stem}")
                    # 원본에 없는 파일은 그냥 둡니다. (또는 별도 폴더로 이동 가능)
                    return

                # 2. 이동할 경로 계산
                k_find = self.app.str_find.get()
                k_replace = self.app.str_replace.get()
                
                # 최종 목적지: Output 폴더 내부에 구조를 만들 것인지 확인
                final_rel_dir = ame_utils.calculate_target_path(
                    target_rel_dir, self.output_root, find_kw=k_find, replace_kw=k_replace
                )
                
                full_dest_folder = os.path.join(self.output_root, final_rel_dir)
                
                # [Modified] Strip _1 suffix from filename
                stem = ame_utils.get_stem(os.path.basename(filename))
                ext = os.path.splitext(filename)[1]
                # Regex to remove trailing _\d+
                clean_stem = re.sub(r'_\d+$', '', stem)
                new_filename = clean_stem + ext

                # 3. 이동 실행
                suc, msg = ame_utils.safe_move_file(filename, full_dest_folder, new_filename)
                
                if suc:
                    self.log(f" -> [이동 완료] {final_rel_dir}/{new_filename}")
                else:
                    if "제자리" in msg:
                        pass # 로그 너무 많이 남지 않게 생략 가능
                    else:
                        self.log(f" -> [에러] {msg}")

            except Exception as e:
                self.log(f"[에러] 처리 중 예외 발생: {e}")

    def on_created(self, event):
        if event.is_directory: return
        # Watchdog 이벤트 스레드에서 처리
        self.process_file(event.src_path)
# ==========================================
# GUI 클래스
# ==========================================
class SmartRelayApp:
    def __init__(self, root):
        self.root = root
        self.root.title("AME 스마트 분류기 (Ref-Based)")
        self.root.geometry("600x600")
        self.root.configure(bg="#34495e")

        # [Added] OS별 폰트 설정
        system_os = platform.system()
        if system_os == "Darwin": # macOS
            self.font_ui = ("AppleGothic", 12)
            self.font_ui_bold = ("AppleGothic", 14, "bold")
            self.font_btn = ("AppleGothic", 12, "bold")
            self.font_mono = ("Menlo", 10)
        else: # Windows and others
            self.font_ui = ("맑은 고딕", 10) # 기본 폰트 사이즈 조정
            self.font_ui_bold = ("맑은 고딕", 16, "bold")
            self.font_btn = ("맑은 고딕", 12, "bold")
            self.font_mono = ("Consolas", 9)

        self.observer = None

        self.handler = None # 핸들러 참조 저장
        self.is_running = False

        # 변수
        self.dir_ref = tk.StringVar()
        self.dir_output = tk.StringVar()
        self.str_find = tk.StringVar()
        self.str_replace = tk.StringVar()

        self.init_ui()
        self.load_config()

    def init_ui(self):
        tk.Label(self.root, text="AME 스마트 분류기 v2.0", font=self.font_ui_bold, 
                 bg="#34495e", fg="white", pady=15).pack()

        form_frame = tk.Frame(self.root, bg="#34495e", padx=20)
        form_frame.pack(fill="x")

        self.create_folder_row(form_frame, "1. Reference (기준 폴더):", self.dir_ref, 0)
        self.create_folder_row(form_frame, "2. AME Output (정리 대상):", self.dir_output, 1)

        # 키워드 옵션
        frame = tk.Frame(form_frame, bg="#34495e")
        frame.grid(row=2, column=0, columnspan=3, sticky="w", pady=10)
        tk.Label(frame, text="[경로명 수정] Find:", bg="#34495e", fg="white", font=self.font_ui).pack(side=tk.LEFT)
        tk.Entry(frame, textvariable=self.str_find, width=10).pack(side=tk.LEFT, padx=5)
        tk.Label(frame, text="Replace:", bg="#34495e", fg="white", font=self.font_ui).pack(side=tk.LEFT)
        tk.Entry(frame, textvariable=self.str_replace, width=10).pack(side=tk.LEFT, padx=5)

        # 버튼
        btn_frame = tk.Frame(self.root, bg="#34495e")
        btn_frame.pack(pady=10)
        
        self.btn_start = tk.Button(btn_frame, text="▶ 시스템 가동", command=self.toggle_process, 
                                   bg="#2ecc71", fg="white", font=self.font_btn, width=15, height=2, relief="flat")
        self.btn_start.pack(side=tk.LEFT, padx=10)

        self.btn_scan = tk.Button(btn_frame, text="수동 검토 (기존파일)", command=self.trigger_manual_scan,
                                   bg="#3498db", fg="white", font=self.font_ui, width=15, height=2, relief="flat")
        self.btn_scan.pack(side=tk.LEFT, padx=10)

        # 로그
        log_frame = tk.Frame(self.root, bg="#34495e", padx=20, pady=10)
        log_frame.pack(fill="both", expand=True)
        self.log_area = tk.Text(log_frame, height=10, bg="#2c3e50", fg="white", font=self.font_mono)
        self.log_area.pack(fill="both", expand=True)

    def create_folder_row(self, parent, label, var, r):
        tk.Label(parent, text=label, bg="#34495e", fg="white", font=self.font_ui).grid(row=r, column=0, sticky="w", pady=5)
        tk.Entry(parent, textvariable=var, width=40).grid(row=r, column=1, padx=5)
        tk.Button(parent, text="선택", command=lambda: self.browse(var), font=self.font_ui).grid(row=r, column=2)

    def browse(self, var):
        path = filedialog.askdirectory()
        if path: var.set(path)

    def log(self, msg):
        self.log_area.insert(tk.END, f"[{time.strftime('%H:%M:%S')}] {msg}\n")
        self.log_area.see(tk.END)

    def toggle_process(self):
        if not self.is_running: self.start_process()
        else: self.stop_process()

    def start_process(self):
        if not all([self.dir_ref.get(), self.dir_output.get()]):
            messagebox.showerror("오류", "폴더 경로를 모두 입력해주세요.")
            return

        self.observer = Observer()
        # 핸들러 생성 및 저장
        self.handler = RelayHandler(self, self.dir_output.get(), self.dir_ref.get())
        
        # recursive=False: Output 폴더 바로 아래에 생기는 파일만 감지 (정리되어 들어간 파일 재감지 방지)
        self.observer.schedule(self.handler, self.dir_output.get(), recursive=False)
        self.observer.start()
        
        self.is_running = True
        self.btn_start.config(text="■ 시스템 중지", bg="#e74c3c")
        self.save_config()
        self.log(">>> 시스템 가동 시작")

        # [수정됨] 자동 스캔 시작 (별도 스레드)
        threading.Thread(target=self.manual_scan, daemon=True).start()

    def stop_process(self):
        if self.observer:
            self.observer.stop()
            self.observer.join()
        self.is_running = False
        self.btn_start.config(text="▶ 시스템 가동", bg="#2ecc71")
        self.log(">>> 시스템 중지됨")

    def trigger_manual_scan(self):
        """버튼을 눌러 수동 스캔 실행"""
        if not self.is_running:
            messagebox.showinfo("알림", "시스템을 먼저 가동해주세요.")
            return
        threading.Thread(target=self.manual_scan, daemon=True).start()

    def manual_scan(self):
        """[추가된 기능] 기존 파일들을 훑어서 정리"""
        self.log(">>> 기존 파일 스캔 중...")
        out_dir = self.dir_output.get()
        if not os.path.exists(out_dir): return

        # Output 폴더 바로 아래에 있는 파일들만 검사
        files = [f for f in os.listdir(out_dir) if os.path.isfile(os.path.join(out_dir, f))]
        
        for f in files:
            if not self.is_running: break
            full_path = os.path.join(out_dir, f)
            # 핸들러의 process_file 로직 재사용
            if self.handler:
                self.handler.process_file(full_path)
        
        self.log(">>> 스캔 및 정리 완료")

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    data = json.load(f)
                    self.dir_ref.set(data.get("ref", ""))
                    self.dir_output.set(data.get("output", ""))
                    self.str_find.set(data.get("str_find", ""))
                    self.str_replace.set(data.get("str_replace", ""))
            except: pass

    def save_config(self):
        data = {
            "ref": self.dir_ref.get(),
            "output": self.dir_output.get(),
            "str_find": self.str_find.get(),
            "str_replace": self.str_replace.get()
        }
        with open(CONFIG_FILE, "w") as f:
            json.dump(data, f, indent=4)

if __name__ == "__main__":
    root = tk.Tk()
    app = SmartRelayApp(root)
    root.mainloop()