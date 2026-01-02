import os
import time
import json
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext
import ame_utils  # [모듈 추가]

# 설정 파일 경로
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config_reorganizer.json")

class ReorganizerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("AME 구조 복원기 V2 (Modular)")
        self.root.geometry("650x700")
        self.root.configure(bg="#2c3e50")

        self.is_running = False
        self.stop_event = threading.Event()
        self.thread = None
        
        # [모듈] 매처 인스턴스
        self.matcher = None

        # 변수 초기화
        self.dir_ref = tk.StringVar()
        self.dir_flat = tk.StringVar()
        self.dir_final = tk.StringVar()
        
        self.str_find = tk.StringVar()
        self.str_replace = tk.StringVar()

        # UI 생성
        self.create_widgets()
        
        # 설정 로드
        self.load_config()

    def create_widgets(self):
        # 스타일
        lbl_style = {"bg": "#2c3e50", "fg": "white", "font": ("맑은 고딕", 10)}
        
        # 헤더
        tk.Label(self.root, text="AME Smart Reorganizer (Module)", bg="#2c3e50", fg="#f1c40f", 
                 font=("맑은 고딕", 18, "bold"), pady=15).pack()

        # 메인 프레임
        main_frame = tk.Frame(self.root, bg="#2c3e50", padx=20)
        main_frame.pack(fill="x")

        # 1. 경로 설정 섹션
        self.create_path_row(main_frame, "1. 원본 참조 폴더 (Reference Root):", self.dir_ref)
        self.create_path_row(main_frame, "2. AME 출력 폴더 (Mixed Output):", self.dir_flat)
        self.create_path_row(main_frame, "3. 최종 정리 폴더 (Final Dest):", self.dir_final)

        tk.Frame(self.root, height=1, bg="#7f8c8d").pack(fill="x", padx=20, pady=15)

        # 2. 키워드 변경 섹션
        opt_frame = tk.Frame(self.root, bg="#2c3e50")
        opt_frame.pack(pady=5)
        
        tk.Label(opt_frame, text="[키워드 일괄 변경]", **lbl_style).grid(row=0, column=0, padx=5)
        
        tk.Label(opt_frame, text="Find:", **lbl_style).grid(row=0, column=1)
        tk.Entry(opt_frame, textvariable=self.str_find, width=12).grid(row=0, column=2, padx=5)
        
        tk.Label(opt_frame, text="Replace:", **lbl_style).grid(row=0, column=3)
        tk.Entry(opt_frame, textvariable=self.str_replace, width=12).grid(row=0, column=4, padx=5)

        tk.Label(self.root, text="※ 원본 폴더명/파일명에 포함된 단어를 찾아 바꿉니다. (예: 422 -> nclc)", 
                 bg="#2c3e50", fg="#95a5a6", font=("맑은 고딕", 8)).pack(pady=2)

        tk.Frame(self.root, height=1, bg="#7f8c8d").pack(fill="x", padx=20, pady=15)

        # 3. 제어 버튼
        btn_frame = tk.Frame(self.root, bg="#2c3e50")
        btn_frame.pack(pady=10)

        self.btn_start = tk.Button(btn_frame, text="▶ 시스템 가동", command=self.toggle_process, 
                                   bg="#2ecc71", fg="white", font=("맑은 고딕", 12, "bold"), width=20, height=2)
        self.btn_start.pack()

        # 4. 로그 영역
        log_frame = tk.Frame(self.root, bg="#2c3e50", padx=20, pady=10)
        log_frame.pack(fill="both", expand=True)

        tk.Label(log_frame, text="Process Log", **lbl_style).pack(anchor="w")
        
        self.log_area = scrolledtext.ScrolledText(log_frame, height=15, bg="#34495e", fg="#ecf0f1", font=("Consolas", 9))
        self.log_area.pack(fill="both", expand=True)

    def create_path_row(self, parent, label, var):
        frame = tk.Frame(parent, bg="#2c3e50", pady=5)
        frame.pack(fill="x")
        
        tk.Label(frame, text=label, bg="#2c3e50", fg="white", width=30, anchor="w").pack(side="left")
        tk.Entry(frame, textvariable=var).pack(side="left", fill="x", expand=True, padx=5)
        tk.Button(frame, text="선택", command=lambda: self.browse_dir(var)).pack(side="left")

    def browse_dir(self, var):
        path = filedialog.askdirectory()
        if path: var.set(path)

    def log(self, msg):
        timestamp = time.strftime("[%H:%M:%S] ")
        self.log_area.insert(tk.END, timestamp + msg + "\n")
        self.log_area.see(tk.END)

    def toggle_process(self):
        if not self.is_running:
            self.start_process()
        else:
            self.stop_process()

    def start_process(self):
        # 유효성 검사
        if not all([self.dir_ref.get(), self.dir_flat.get(), self.dir_final.get()]):
            messagebox.showerror("오류", "모든 폴더 경로를 지정해주세요.")
            return

        for d in [self.dir_ref.get(), self.dir_flat.get(), self.dir_final.get()]:
            if not os.path.exists(d):
                try: os.makedirs(d)
                except: 
                    messagebox.showerror("오류", f"폴더 생성 실패: {d}")
                    return
        
        # [모듈] Matcher 초기화 (Reference 스캔)
        self.log(">>> Reference 폴더 스캔 중...")
        try:
            self.matcher = ame_utils.StructureMatcher(self.dir_ref.get())
            count = len(self.matcher.ref_map)
            self.log(f">>> 스캔 완료: {count}개 원본 파일 인덱싱됨.")
        except Exception as e:
            self.log(f"[에러] 초기화 실패: {e}")
            return

        self.is_running = True
        self.stop_event.clear()
        self.btn_start.config(text="■ 시스템 중지", bg="#e74c3c")
        self.save_config()
        self.log(">>> 시스템 가동 (3초 주기)")
        
        # 스레드 시작
        self.thread = threading.Thread(target=self.run_loop, daemon=True)
        self.thread.start()

    def stop_process(self):
        self.is_running = False
        self.stop_event.set()
        self.btn_start.config(text="▶ 시스템 가동", bg="#2ecc71")
        self.log(">>> 시스템 중지됨.")

    def run_loop(self):
        while not self.stop_event.is_set():
            try:
                self.reorganize_step()
            except Exception as e:
                self.log(f"[치명적 오류] {e}")
            
            # 3초 대기 
            self.stop_event.wait(3)

    def reorganize_step(self):
        flat_output = self.dir_flat.get()
        final_dest = self.dir_final.get()
        
        find_kw = self.str_find.get()
        replace_kw = self.str_replace.get()

        # 1. 출력 폴더 스캔
        if not os.path.exists(flat_output): return
        
        output_files = [f for f in os.listdir(flat_output) 
                        if f.lower().endswith(('.mov', '.mp4', '.mxf', '.avi'))]
        
        if not output_files: return 

        # 2. 파일 처리
        for f in output_files:
            if self.stop_event.is_set(): break
            
            output_full_path = os.path.join(flat_output, f)
            output_stem = ame_utils.get_stem(f) # [모듈]
            output_ext = os.path.splitext(f)[1]

            # [모듈] 원본 찾기 (Suffix 무시 포함)
            original_rel = self.matcher.find_original(output_stem)
            
            if original_rel:
                # [모듈] 타겟 경로 계산 (키워드 치환 포함)
                # target_dir_name: "Scene_nclc"
                # target_stem: "Shot_nclc" (원본이름 기준, _1 제거됨)
                target_dir_name, target_stem = ame_utils.calculate_target_path(
                    original_rel, final_dest, find_kw, replace_kw
                )
                
                final_folder = os.path.join(final_dest, target_dir_name)
                final_filename = target_stem + output_ext # 확장자는 AME 결과물 따름
                
                # [모듈] 파일 이동
                success, msg = ame_utils.safe_move_file(output_full_path, final_folder, final_filename)
                
                log_msg = f"[완료] {f} -> {target_dir_name}/{final_filename}"
                if 'remove' in str(msg): log_msg += " (덮어씀)"
                
                if success:
                    self.root.after(0, self.log, log_msg)
                else:
                    self.root.after(0, self.log, f"[실패] {msg}")

            else:
                # 매칭 실패 시 그냥 둠 (아직 변환 덜 됐거나 관련 없는 파일)
                pass


if __name__ == "__main__":
    root = tk.Tk()
    app = ReorganizerApp(root)
    root.mainloop()
