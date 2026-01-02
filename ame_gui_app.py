import os
import time
import json
import threading
import subprocess
import tempfile
import urllib.parse
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# ==========================================
# 🎨 GUI 및 자동화 통합 클래스
# ==========================================
class AMEAutomationGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Adobe Media Encoder Automation Tool (Mirroring)")
        self.root.geometry("800x650")
        self.root.configure(bg="#2c3e50") # 다크 배경

        # 감시 관련 상태 변수
        self.observer = None
        self.is_monitoring = False
        self.config_file = "config.json"

        # 설정 변수 초기화
        self.source_dir = tk.StringVar()
        self.output_dir = tk.StringVar()
        self.preset_path = tk.StringVar()
        self.ae_path = tk.StringVar()
        self.log_dir = tk.StringVar()

        # 설정 로드
        self.load_config()
        
        # UI 구축
        self.setup_ui()

    def setup_ui(self):
        """GUI 레이아웃 구성"""
        # 헤더 라벨
        header = tk.Label(self.root, text="🎬 AME 폴더 미러링 자동화 툴", font=("Malgun Gothic", 18, "bold"), 
                          fg="#ecf0f1", bg="#2c3e50", pady=20)
        header.pack()

        # 입력 필드 프레임
        input_frame = tk.Frame(self.root, bg="#2c3e50", padx=30)
        input_frame.pack(fill="x")

        # 각 입력 항목 생성 (Helper 함수 사용)
        self.create_path_row(input_frame, "소스 폴더 (Watch):", self.source_dir, self.browse_source, 0)
        self.create_path_row(input_frame, "출력 폴더 (Output):", self.output_dir, self.browse_output, 1)
        self.create_path_row(input_frame, "프리셋 (.epr):", self.preset_path, self.browse_preset, 2)
        # 각 입력 항목 생성 (Helper 함수 사용)
        self.create_path_row(input_frame, "소스 폴더 (Watch):", self.source_dir, self.browse_source, 0)
        self.create_path_row(input_frame, "출력 폴더 (Output):", self.output_dir, self.browse_output, 1)
        self.create_path_row(input_frame, "프리셋 (.epr):", self.preset_path, self.browse_preset, 2)
        self.create_path_row(input_frame, "After Effects (AfterFX.exe):", self.ae_path, self.browse_ae, 3)
        self.create_path_row(input_frame, "로그 저장 폴더:", self.log_dir, self.browse_log_dir, 4)

        # 컨트롤 버튼 프레임
        btn_frame = tk.Frame(self.root, bg="#2c3e50", pady=20)
        btn_frame.pack()

        self.start_btn = tk.Button(btn_frame, text="▶ 감시 시작", command=self.toggle_monitoring, 
                                   font=("Malgun Gothic", 12, "bold"), bg="#27ae60", fg="white", 
                                   padx=30, pady=10, relief="flat", activebackground="#2ecc71")
        self.start_btn.pack(side="left", padx=10)

        self.test_btn = tk.Button(btn_frame, text="🧪 연동 테스트", command=self.test_ame_connection, 
                                  font=("Malgun Gothic", 10), bg="#3498db", fg="white", 
                                  padx=20, pady=10, relief="flat", activebackground="#2980b9")
        self.test_btn.pack(side="left", padx=10)

        # 로그 영역
        log_label = tk.Label(self.root, text="[ 작업 로그 ]", font=("Malgun Gothic", 10), 
                             fg="#bdc3c7", bg="#2c3e50", pady=5)
        log_label.pack(anchor="w", padx=30)

        self.log_area = scrolledtext.ScrolledText(self.root, height=15, bg="#34495e", 
                                                 fg="#ecf0f1", font=("Consolas", 10), 
                                                 borderwidth=0, padx=10, pady=10)
        self.log_area.pack(fill="both", expand=True, padx=30, pady=(0, 20))

    def create_path_row(self, parent, label_text, var, browse_cmd, row):
        """공통 경로 선택 레이아웃 생성"""
        label = tk.Label(parent, text=label_text, bg="#2c3e50", fg="#bdc3c7", font=("Malgun Gothic", 10))
        label.grid(row=row, column=0, sticky="w", pady=5)
        
        entry = tk.Entry(parent, textvariable=var, font=("Malgun Gothic", 10), bg="#ecf0f1")
        entry.grid(row=row, column=1, sticky="ew", padx=(10, 5), pady=5)
        
        btn = tk.Button(parent, text="찾아보기", command=browse_cmd, bg="#95a5a6", fg="white", relief="flat")
        btn.grid(row=row, column=2, pady=5)
        
        parent.grid_columnconfigure(1, weight=1)

    # --- 브라우즈 핸들러 ---
    def browse_source(self): 
        path = filedialog.askdirectory()
        if path: self.source_dir.set(path)

    def browse_output(self): 
        path = filedialog.askdirectory()
        if path: self.output_dir.set(path)

    def browse_preset(self): 
        path = filedialog.askopenfilename(filetypes=[("AME Preset", "*.epr")])
        if path: self.preset_path.set(path)

    def browse_ae(self): 
        path = filedialog.askopenfilename(filetypes=[("AfterFX", "AfterFX.exe")])
        if path: self.ae_path.set(path)

    def browse_log_dir(self):
        path = filedialog.askdirectory()
        if path: self.log_dir.set(path)

    # --- 설정 관리 ---
    def load_config(self):
        if os.path.exists(self.config_file):
            with open(self.config_file, "r", encoding="utf-8") as f:
                config = json.load(f)
                self.source_dir.set(config.get("SOURCE_DIR", ""))
                self.output_dir.set(config.get("OUTPUT_DIR", ""))
                self.preset_path.set(config.get("PRESET_PATH", ""))
                self.output_dir.set(config.get("OUTPUT_DIR", ""))
                self.preset_path.set(config.get("PRESET_PATH", ""))
                self.ae_path.set(config.get("AE_EXE_PATH", ""))
                self.log_dir.set(config.get("LOG_DIR", os.getcwd()))

    def save_config(self):
        config = {
            "SOURCE_DIR": self.source_dir.get(),
            "OUTPUT_DIR": self.output_dir.get(),
            "PRESET_PATH": self.preset_path.get(),
            "AE_EXE_PATH": self.ae_path.get(),
            "LOG_DIR": self.log_dir.get()
        }
        with open(self.config_file, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4)

    # --- 로깅 ---
    def log(self, message):
        timestamp = time.strftime("[%H:%M:%S] ")
        self.log_area.insert(tk.END, f"{timestamp}{message}\n")
        self.log_area.see(tk.END)
        print(f"{timestamp}{message}")

    # --- 감시 엔진 제어 ---
    def toggle_monitoring(self):
        if not self.is_monitoring:
            if self.start_monitoring():
                self.is_monitoring = True
                self.start_btn.config(text="■ 감시 중지", bg="#e74c3c", activebackground="#c0392b")
                self.save_config()
        else:
            self.stop_monitoring()
            self.is_monitoring = False
            self.start_btn.config(text="▶ 감시 시작", bg="#27ae60", activebackground="#2ecc71")

    def start_monitoring(self):
        src = self.source_dir.get()
        out = self.output_dir.get()
        pre = self.preset_path.get()
    def start_monitoring(self):
        src = self.source_dir.get()
        out = self.output_dir.get()
        pre = self.preset_path.get()
        ae = self.ae_path.get()
        log_d = self.log_dir.get()

        if not all([src, out, pre, ae, log_d]):
            messagebox.showerror("오류", "모든 경로를 입력해 주세요.")
            return False

        if not os.path.exists(src):
            messagebox.showerror("오류", f"소스 폴더가 존재하지 않습니다: {src}")
            return False

        event_handler = VideoHandler(self, src, out, pre, ae, log_d)
        self.observer = Observer()
        self.observer.schedule(event_handler, src, recursive=True)
        self.observer.start()

        self.log(f"감시 시작: {src}")
        return True

    def stop_monitoring(self):
        if self.observer:
            self.observer.stop()
            self.observer.join()
        self.log("감시 중단됨.")

    def test_ame_connection(self):
        """BridgeTalk를 이용한 AME 연동 테스트 (2단계 검증)"""
        ae = os.path.normpath(self.ae_path.get())
        log_d = self.log_dir.get()
        if not ae or not os.path.exists(ae):
            messagebox.showerror("오류", f"After Effects 실행 파일 경로가 올바르지 않습니다.\n{ae}")
            return
        
        self.log("=========================================")
        self.log("[TEST] 1단계: After Effects 기본 스크립트 실행 테스트")
        
        # [중요] 권한 설정 안내
        if not messagebox.askyesno("필수 설정 확인", "After Effects에서 다음 설정이 켜져 있나요?\n\n[편집 > 환경설정 > 스크립트 및 표현식]\n✅ 스크립트 파일 쓰기 및 네트워크 액세스 허용\n\n이 설정이 꺼져 있으면 연동이 되지 않습니다. 진행할까요?"):
            self.log("[CANCEL] 사용자가 취소했습니다.")
            self.log("TIP: AE 실행 후 [편집 > 환경설정 > 스크립트 및 표현식] 메뉴를 확인해주세요.")
            return

        # 1. 파일 쓰기 테스트 스크립트 (UI 간섭 없이 로그만 남김)
        # 경로 호환성을 위해 시스템 임시 폴더 사용
        temp_dir = tempfile.gettempdir().replace("\\", "/")
        check_log = f"{temp_dir}/ae_connection_check.txt"
        
        if os.path.exists(check_log):
            try: os.remove(check_log)
            except: pass
            
        simple_script = f'''
        var f = new File("{check_log}");
        f.open("w");
        f.write("AE Connection OK");
        f.close();
        '''
        
        try:
            with tempfile.NamedTemporaryFile(mode='w', suffix='.jsx', delete=False, encoding='utf-8') as tmp:
                tmp.write(simple_script)
                tmp_path_simple = tmp.name
            
            # 시도 1: 표준 방식 (-r 플래그)
            cmd_simple = f'"{ae}" -r "{tmp_path_simple}"'
            self.log(f"[DEBUG] 1단계 CMD(표준): {cmd_simple}")
            self.log("AE 실행 및 스크립트 처리 대기 중 (최대 30초)...")
            subprocess.Popen(cmd_simple, shell=True)
            
            # 30초간 파일 생성 대기
            success_1 = False
            for i in range(30):
                self.root.update()
                time.sleep(1)
                if os.path.exists(check_log):
                    success_1 = True
                    break
                if i == 15: self.log("[INFO] 15초 경과... AE가 켜지고 있나요?")
            
            # 시도 2: 플래그 없는 실행 (1차 실패 시)
            if not success_1:
                self.log("[WARN] 1차 시도 실패. 방식 변경하여 재시도...")
                cmd_retry = f'"{ae}" "{tmp_path_simple}"'
                self.log(f"[DEBUG] 1단계 CMD(재시도): {cmd_retry}")
                subprocess.Popen(cmd_retry, shell=True)
                
                for _ in range(15):
                    self.root.update()
                    time.sleep(1)
                    if os.path.exists(check_log):
                        success_1 = True
                        break
            
            if success_1:
                self.log(f"[PASS] 1단계 성공: AE가 정상 반응했습니다. ({check_log})")
            else:
                self.log("[FAIL] 1단계 최종 실패: 로그 파일이 생성되지 않았습니다.")
                self.log("TIP: 1. AE가 켜져 있는지 확인해보세요. 2. 백신이 차단했는지 확인해보세요.")
                
                # 강제 진행 여부 질문
                if not messagebox.askyesno("경고", "AE 연동 확인에 실패했습니다.\n그래도 강제로 2단계(BridgeTalk)를 시도할까요?"):
                    return
            
        except Exception as e:
            self.log(f"[ERROR] 1단계 실행 중 오류: {e}")
            return

        self.log("[TEST] 2단계: BridgeTalk(AE->AME) 메시지 전송 테스트")
        
        # 2. AME로 BridgeTalk 전송
        safe_log_path = log_d.replace("\\", "/") + "/ame_jsx_debug.log"
        ame_target_script = f"""
        var f = new File("{safe_log_path}");
        f.open("a");
        f.writeln(new Date().toLocaleString() + " : BridgeTalk Test Success");
        f.close();
        """
        ame_encoded = urllib.parse.quote(ame_target_script)

        ae_bridge_script = f"""
        var bt = new BridgeTalk();
        bt.target = "ame";
        bt.body = decodeURI("{ame_encoded}");
        bt.onError = function(err) {{ 
            var f = new File("{safe_log_path}");
            f.open("a");
            f.writeln("BridgeTalk Error: " + err.body);
            f.close();
        }};
        bt.send();
        """
        
        try:
            with tempfile.NamedTemporaryFile(mode='w', suffix='.jsx', delete=False, encoding='utf-8') as tmp:
                tmp.write(ae_bridge_script)
                tmp_path_bridge = tmp.name
            
            cmd_bridge = f'"{ae}" -r "{tmp_path_bridge}"'
            self.log(f"[DEBUG] 2단계 CMD: {cmd_bridge}")
            subprocess.Popen(cmd_bridge, shell=True)
            
            self.log("BridgeTalk 메시지 전송 완료. AME 응답 대기 중 (최대 15초)...")
            
            # 2단계 검증: ame_jsx_debug.log에 성공 메시지가 찍히는지 확인
            success_2 = False
            start_time = time.time()
            expected_msg = "BridgeTalk Test Success"
            
            while time.time() - start_time < 15:
                self.root.update()
                time.sleep(1)
                if os.path.exists(safe_log_path):
                    with open(safe_log_path, "r", encoding="utf-8", errors="ignore") as f:
                        if expected_msg in f.read():
                            success_2 = True
                            break
            
            if success_2:
                self.log("[PASS] 2단계 성공: AME가 BridgeTalk 메시지를 정상 수신했습니다!")
                messagebox.showinfo("성공", "AME 연동 테스트에 모두 성공했습니다!\n이제 감시를 시작할 수 있습니다.")
            else:
                self.log("[FAIL] 2단계 실패: AME로부터 응답이 없습니다.")
                
                # 대체 방법 시도 질문
                if messagebox.askyesno("실패", "일반적인 실행 방식이 막혔습니다.\n\n[Startup 폴더] 방식을 시도할까요?\n\n(설명: AE 실행 시 자동으로 스크립트가 로드되도록 'Startup' 폴더에 파일을 복사하는 방식입니다.)"):
                    self.log("[RETRY] Startup 폴더 방식을 시도합니다...")
                    if self.run_via_startup_folder(tmp_path_bridge):
                        self.log("Startup 스크립트 복사 완료. AE가 실행될 때까지 기다리세요.")
                        # 여기서도 로그 확인 루프를 돌릴 수 있음
                        start_time = time.time()
                        success_3 = False
                        while time.time() - start_time < 20:
                            self.root.update()
                            time.sleep(1)
                            if os.path.exists(safe_log_path):
                                with open(safe_log_path, "r", encoding="utf-8", errors="ignore") as f:
                                    if expected_msg in f.read():
                                        success_3 = True
                                        break
                        
                        if success_3:
                             self.log("[PASS] 3단계(Startup) 성공: AME 연동 확인됨!")
                             messagebox.showinfo("성공", "Startup 폴더 방식을 통해 연동에 성공했습니다.")
                        else:
                             self.log("[FAIL] 3단계 실패: 여전히 반응이 없습니다.")
                
        except Exception as e:
            self.log(f"[ERROR] 2단계 실행 중 오류: {e}")

    def run_via_startup_folder(self, jsx_path, source=""):
        """Startup 폴더를 이용한 강제 실행"""
        # 1순위: 사용자 문서 폴더 (권한 문제 없음)
        # Windows: Documents/Adobe/After Effects <Version>/Scripts/Startup
        try:
            # AE 버전 추정 (설정된 경로에서 추출)
            ae_exe = os.path.normpath(self.ae_path.get())
            if "2025" in ae_exe: ae_ver = "2025"
            elif "2024" in ae_exe: ae_ver = "2024"
            else: ae_ver = "2025" # 기본값

            user_docs = os.path.expanduser(f"~\\Documents\\Adobe\\After Effects {ae_ver}\\Scripts\\Startup")
            
            # 사용자 폴더가 없으면 생성 시도
            if not os.path.exists(user_docs):
                os.makedirs(user_docs, exist_ok=True)
            
            startup_dir = user_docs
            self.log(f"[INFO] 타겟 Startup 폴더: {startup_dir}")
            
        except Exception as e:
            self.log(f"[WARN] 사용자 문서 폴더 접근 실패: {e}")
            # 2순위: Program Files (Admin 필요)
            ae_dir = os.path.dirname(ae_exe)
            startup_dir = os.path.join(ae_dir, "Scripts", "Startup")
        
        # 최후 확인
        if not os.path.exists(startup_dir):
            self.log(f"[WARN] Startup 폴더를 찾거나 만들 수 없습니다: {startup_dir}")
            return False

        target_name = f"AME_Link_{int(time.time())}.jsx"
        target_path = os.path.join(startup_dir, target_name)
        
        try:
            # 파일 복사
            with open(jsx_path, 'r', encoding='utf-8') as src:
                content = src.read()
            
            # 자폭 코드 강화 (Startup 폴더는 매번 실행되므로 반드시 지워져야 함)
            # 실행 후 3초 뒤 삭제 시도
            self_destruct = f"""
            $.sleep(3000); // UI 로딩 대기
            try {{
                var myFile = new File($.fileName);
                myFile.remove();
            }} catch(e) {{
                alert("자동 삭제 실패: " + e.toString());
            }}
            """
            
            with open(target_path, 'w', encoding='utf-8') as dst:
                dst.write(content + "\n" + self_destruct)
                
            self.log(f"[INFO] 스크립트 복사됨: {target_name}")
            
            # AE 실행 (이미 켜져 있으면 활성화됨)
            # Startup 스크립트는 AE가 '새로' 켜질 때만 도는 경우가 많으므로
            # AE가 이미 켜져 있다면 재시작 안내가 필요할 수 있음.
            # 하지만 최신 AE는 실행 중에도 Startup 스캔을 하진 않음. -> 재시작 필요.
            subprocess.Popen(f'"{ae_exe}"', shell=True)
            self.log("[INFO] AE 실행 신호를 보냈습니다. (이미 켜져 있다면 재시작해야 스크립트가 돕니다!)")
            return True
            
        except Exception as e:
            self.log(f"[FAIL] 복사 실패: {e}")
            if "Permission denied" in str(e):
                self.log("💡 해결책: 프로그램을 [관리자 권한]으로 실행하거나, 폴더 권한을 확인하세요.")
            return False

    def render_with_ame(self, source, dest):
        # 경로 정규화
        ae_exe = os.path.normpath(self.ae_path.get())
        source_js = source.replace("\\", "/")
        dest_js = dest.replace("\\", "/")
        preset_js = self.preset_path.get().replace("\\", "/")
        debug_log_path = os.path.join(self.log_dir, "ame_jsx_debug.log").replace("\\", "/")
        
        # 로그 폴더 자동 생성
        if not os.path.exists(self.log_dir.get()):
            try: os.makedirs(self.log_dir.get())
            except: pass

        # 1. AME 내부 실행용 스크립트 (Core Logic)
        # 주의: 이 코드는 문자열로 인코딩되어 전달되므로, 따옴표 처리에 매우 유의해야 함
        core_ame_jsx = f"""
        (function() {{
            var logFile = new File("{debug_log_path}");
            function writeLog(msg) {{
                try {{ logFile.open("a"); logFile.writeln(new Date().toLocaleString() + " : " + msg); logFile.close(); }} catch(e) {{}}
            }}
            try {{
                writeLog("--- Job Signal Received via BridgeTalk ---");
                var frontend = app.getFrontend();
                
                if (!frontend) {{ writeLog("Error: app.getFrontend() failed."); return; }}
                
                var success = frontend.addVideoToBatch("{source_js}", "{preset_js}", "{dest_js}");
                if (!success) success = frontend.addAssetToBatch("{source_js}", "{preset_js}", "{dest_js}");
                
                if (success) {{
                    writeLog("Success! Starting Queue.");
                    frontend.runBatch();
                }} else {{
                    writeLog("Error: Failed to add asset.");
                }}
            }} catch (e) {{ writeLog("Exception: " + e.toString()); }}
        }})();
        """
        
        # 2. BridgeTalk 래퍼 (AE 실행용)
        encoded_body = urllib.parse.quote(core_ame_jsx)
        
        bridge_script = f"""
        var bt = new BridgeTalk();
        bt.target = "ame";
        bt.body = decodeURI("{encoded_body}");
        bt.send();
        """

        try:
            with tempfile.NamedTemporaryFile(mode='w', suffix='.jsx', delete=False, encoding='utf-8') as tmp:
                tmp.write(bridge_script)
                tmp_path = tmp.name

            self.app.log(f"[PROCESSING] AE->AME 전송 시도: {os.path.basename(source)}")
            
            # AE를 통해 간접 실행 (화면 없이 실행되면 좋겠지만 AE는 보통 UI 가 뜸)
            # -nosplash 등으로 조금 가볍게 실행 가능할 수 있음
            cmd = f'"{ae_exe}" -r "{tmp_path}"'
            subprocess.Popen(cmd, shell=True)
            self.app.log(f"[SUCCESS] AE로 스크립트 전송 완료.")
            
        except Exception as e:
            self.app.log(f"[FAIL] AE 실행 오류: {e}")

# ==========================================
# 🔍 비디오 핸들러 (이전 로직 재사용 및 GUI 연결)
# ==========================================
class VideoHandler(FileSystemEventHandler):
    def __init__(self, app, source_dir, output_dir, preset_path, ae_path, log_dir):
        self.app = app
        self.source_dir = source_dir
        self.output_dir = output_dir
        self.preset_path = preset_path
        self.ae_path = ae_path
        self.log_dir = log_dir
        self.target_extensions = ('.mp4', '.mov')


    def render_with_ame(self, source, dest):
        # 경로 정규화
        ae_exe = os.path.normpath(self.ae_path.get())
        source_js = source.replace("\\", "/")
        dest_js = dest.replace("\\", "/")
        preset_js = self.preset_path.get().replace("\\", "/")
        debug_log_path = os.path.join(self.log_dir, "ame_jsx_debug.log").replace("\\", "/")

        # 1. AME 내부 실행용 스크립트 (Core Logic)
        # 주의: 이 코드는 문자열로 인코딩되어 전달되므로, 따옴표 처리에 매우 유의해야 함
        core_ame_jsx = f"""
        (function() {{
            var logFile = new File("{debug_log_path}");
            function writeLog(msg) {{
                try {{ logFile.open("a"); logFile.writeln(new Date().toLocaleString() + " : " + msg); logFile.close(); }} catch(e) {{}}
            }}
            try {{
                writeLog("--- Job Signal Received via BridgeTalk ---");
                var frontend = app.getFrontend();
                
                if (!frontend) {{ writeLog("Error: app.getFrontend() failed."); return; }}
                
                var success = frontend.addVideoToBatch("{source_js}", "{preset_js}", "{dest_js}");
                if (!success) success = frontend.addAssetToBatch("{source_js}", "{preset_js}", "{dest_js}");
                
                if (success) {{
                    writeLog("Success! Starting Queue.");
                    frontend.runBatch();
                }} else {{
                    writeLog("Error: Failed to add asset.");
                }}
            }} catch (e) {{ writeLog("Exception: " + e.toString()); }}
        }})();
        """
        
        # 2. BridgeTalk 래퍼 (AE 실행용)
        encoded_body = urllib.parse.quote(core_ame_jsx)
        
        bridge_script = f"""
        var bt = new BridgeTalk();
        bt.target = "ame";
        bt.body = decodeURI("{encoded_body}");
        bt.send();
        """

        try:
            with tempfile.NamedTemporaryFile(mode='w', suffix='.jsx', delete=False, encoding='utf-8') as tmp:
                tmp.write(bridge_script)
                tmp_path = tmp.name

            self.app.log(f"[PROCESSING] AE->AME 전송 시도: {os.path.basename(source)}")
            
            # AE를 통해 간접 실행 (화면 없이 실행되면 좋겠지만 AE는 보통 UI 가 뜸)
            # -nosplash 등으로 조금 가볍게 실행 가능할 수 있음
            cmd = f'"{ae_exe}" -r "{tmp_path}"'
            subprocess.Popen(cmd, shell=True)
            self.app.log(f"[SUCCESS] AE로 스크립트 전송 완료.")
            
        except Exception as e:
            self.app.log(f"[FAIL] AE 실행 오류: {e}")

# ==========================================
# 🏁 메인 실행부
# ==========================================
if __name__ == "__main__":
    root = tk.Tk()
    app = AMEAutomationGUI(root)
    
    # 종료 시 정리
    def on_closing():
        if app.is_monitoring:
            app.stop_monitoring()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_closing)
    root.mainloop()
