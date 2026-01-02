import os
import time
import shutil
import subprocess
import tempfile
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# ==========================================
# ⚙️ 설정 변수 (사용자 환경에 맞게 수정하세요)
# ==========================================
SOURCE_DIR = r"C:\Path\To\Input"         # 감시할 소스 폴더 (원본)
OUTPUT_DIR = r"C:\Path\To\Output"        # 변환된 파일이 저장될 폴더 (타겟)
PRESET_PATH = r"C:\Path\To\NotchLC.epr"   # AME .epr 프리셋 파일 경로
AME_EXE_PATH = r"C:\Program Files\Adobe\Adobe Media Encoder 2025\Adobe Media Encoder.exe" # AME 실행 파일 경로

# 감시할 확장자
TARGET_EXTENSIONS = ('.mp4', '.mov')

def check_file_ready(filepath):
    """
    파일의 크기가 3초 동안 변하지 않을 때까지 대기하여 
    대용량 파일 복사가 완료되었는지 확인합니다.
    """
    print(f"[WAIT] 파일 안정성 검사 중: {os.path.basename(filepath)}")
    last_size = -1
    while True:
        try:
            current_size = os.path.getsize(filepath)
            if current_size == last_size and current_size > 0:
                print(f"[READY] 파일 복사 완료 확인: {os.path.basename(filepath)}")
                break
            last_size = current_size
            time.sleep(3) # 3초 대기
        except Exception as e:
            print(f"[ERROR] 파일 접근 오류 (대기 중): {e}")
            time.sleep(1)
            continue

def render_with_ame(source, dest, preset):
    """
    임시 JSX(ExtendScript) 파일을 생성하고 AME를 실행하여 
    파일을 큐에 추가한 뒤 즉시 렌더링을 시작합니다.
    """
    # 경로 내 백슬래시를 슬래시로 변환 (Javascript 호환)
    source_js = source.replace("\\", "/")
    dest_js = dest.replace("\\", "/")
    preset_js = preset.replace("\\", "/")

    # 동적 JSX 스크립트 작성
    jsx_content = f"""
    (function() {{
        var sourcePath = "{source_js}";
        var presetPath = "{preset_js}";
        var destinationPath = "{dest_js}";

        // AME 프론트엔드 인터페이스 가져오기
        var frontend = app.getFrontendInterface();
        
        // 큐에 자산 추가 (소스, 프리셋, 출력경로)
        var success = frontend.addAssetToBatch(sourcePath, presetPath, destinationPath);
        
        if (success) {{
            // 즉시 렌더링 시작
            frontend.processQueue();
        }}
    }})();
    """

    try:
        # 임시 JSX 파일 생성
        with tempfile.NamedTemporaryFile(mode='w', suffix='.jsx', delete=False, encoding='utf-8') as tmp:
            tmp.write(jsx_content)
            tmp_path = tmp.name

        print(f"[PROCESSING] AME 큐 추가 중: {os.path.basename(source)}")
        
        # AME 실행 및 JSX 로드
        # -r 플래그는 스크립트 실행 후 AME를 열린 상태로 유지하거나 실행함
        subprocess.Popen([AME_EXE_PATH, "-r", tmp_path])
        
        # 큐 추가 완료 메시지 (실제 렌더링 성공 여부는 AME 내에서 확인 필요)
        print(f"[SUCCESS] AME에 작업 추가됨: {os.path.basename(source)}")

    except Exception as e:
        print(f"[FAIL] AME 제어 중 오류 발생: {e}")

class VideoHandler(FileSystemEventHandler):
    """
    파일 시스템 이벤트를 감지하고 폴더 구조 미러링 및 변환 로직을 트리거합니다.
    """
    def on_created(self, event):
        if event.is_directory:
            return
        
        filepath = event.src_path
        if filepath.lower().endswith(TARGET_EXTENSIONS):
            self.process_video(filepath)

    def process_video(self, source_path):
        # 1. 파일 복사 완료 대기
        check_file_ready(source_path)

        # 2. 폴더 구조 미러링 (Folder Mirroring)
        # 소스 루트에서의 상대 경로 계산
        rel_path = os.path.relpath(source_path, SOURCE_DIR)
        # 출력 대상 경로 생성
        dest_path = os.path.join(OUTPUT_DIR, rel_path)
        dest_dir = os.path.dirname(dest_path)

        # 출력 폴더가 없으면 생성
        if not os.path.exists(dest_dir):
            os.makedirs(dest_dir, exist_ok=True)
            print(f"[MKDIR] 폴더 구조 생성: {dest_dir}")

        # 3. AME 렌더링 지시
        render_with_ame(source_path, dest_path, PRESET_PATH)

if __name__ == "__main__":
    # 필수 변수 확인
    if not all([SOURCE_DIR, OUTPUT_DIR, PRESET_PATH, AME_EXE_PATH]):
        print("[CRITICAL] 설정 변수(SOURCE_DIR, OUTPUT_DIR 등)를 먼저 입력해주세요.")
        exit()

    # 경로 존재 여부 체크
    if not os.path.exists(SOURCE_DIR):
        print(f"[ERROR] 소스 폴더가 존재하지 않습니다: {SOURCE_DIR}")
        exit()
    
    if not os.path.exists(PRESET_PATH):
        print(f"[ERROR] 프리셋 파일이 존재하지 않습니다: {PRESET_PATH}")
        exit()

    # 폴더 감시 시작
    event_handler = VideoHandler()
    observer = Observer()
    observer.schedule(event_handler, SOURCE_DIR, recursive=True)

    print("=" * 50)
    print("🎬 AME 폴더 미러링 자동화 툴 가동 중...")
    print(f"📡 감시 중: {SOURCE_DIR}")
    print(f"📁 출력 저장: {OUTPUT_DIR}")
    print(f"⚙️ 프리셋: {os.path.basename(PRESET_PATH)}")
    print("=" * 50)
    print("새로운 영상 파일(.mp4, .mov)을 감지하면 자동으로 작업을 시작합니다.")
    print("중단하려면 Ctrl+C를 누르세요.")

    try:
        observer.start()
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[STOP] 도구 종료 중...")
        observer.stop()
    observer.join()
