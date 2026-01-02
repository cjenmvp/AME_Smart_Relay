
import os
import time
import shutil
import logging
import sys
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# ==============================================================================
# [Configuration] 사용자가 수정해야 할 경로 설정
# ==============================================================================
# 1. 원본 소스 폴더 (사용자가 영상을 넣는 곳)
DIR_SOURCE = r"Y:\0_DrivingPlate_ing\03_Footage\actioncam_bitrata120m_codec_vs_10s\soc"

# 2. AME 감시 폴더 (AME Watch Folder가 바라보는 곳)
DIR_HOT_FOLDER = r"Y:\ame_watch_hotfolder"

# 3. AME 출력 폴더 (AME가 변환 결과를 뱉는 곳)
# 주의: AME 설정에서 이 폴더를 출력 경로로 지정해야 합니다.
DIR_OUTPUT = r"Y:\ame_output_temp"

# 4. 최종 저장 폴더 (원래 폴더 구조대로 복원되어 저장될 곳)
DIR_FINAL = r"Y:\0_DrivingPlate_ing\03_Footage\actioncam_bitrata120m_codec_vs_10s\soc\converted"

# 경로 구분자 (파일명에 사용될 특수 문자열)
PATH_DELIMITER = "___PATH___"

# ==============================================================================
# [Logging Setup] 로그 설정
# ==============================================================================
# 로깅 포맷: [시간] [레벨] 메시지
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] [%(levelname)s] %(message)s',
    datefmt='%H:%M:%S',
    handlers=[
        logging.StreamHandler(sys.stdout) # 콘솔 출력
    ]
)
logger = logging.getLogger("AME_Relay")

# ==============================================================================
# [Utilities] 유틸리티 함수
# ==============================================================================
def wait_for_file_ready(filepath, stable_seconds=3, timeout=600):
    """
    파일이 완전히 쓰여질 때까지 대기합니다.
    :param filepath: 파일 경로
    :param stable_seconds: 파일 크기가 변하지 않아야 하는 시간 (초)
    :param timeout: 최대 대기 시간 (초)
    :return: True(준비됨), False(타임아웃 또는 실패)
    """
    if not os.path.exists(filepath):
        return False

    logger.info(f"Checking file stability: {os.path.basename(filepath)}...")
    last_size = -1
    stable_count = 0
    start_time = time.time()

    while True:
        try:
            # 타임아웃 체크
            if time.time() - start_time > timeout:
                logger.error(f"Timeout waiting for file: {filepath}")
                return False

            current_size = os.path.getsize(filepath)
            
            if current_size == last_size and current_size > 0:
                stable_count += 1
            else:
                stable_count = 0 # 크기가 변했으면 카운트 리셋
            
            last_size = current_size

            # 지정된 시간만큼 크기가 그대로라면 완료로 간주
            if stable_count >= stable_seconds:
                return True

            time.sleep(1) # 1초 대기

        except OSError as e:
            logger.warning(f"File access error (retrying): {e}")
            time.sleep(1)

# ==============================================================================
# [Event Handler] Watchdog 핸들러
# ==============================================================================
class RelayHandler(FileSystemEventHandler):
    """
    파일 생성 이벤트를 감지하여 Relay 로직(Input/Output)을 수행하는 핸들러
    """
    def __init__(self, mode):
        self.mode = mode # 'INPUT' or 'OUTPUT'

    def on_created(self, event):
        if event.is_directory:
            return

        filepath = event.src_path
        filename = os.path.basename(filepath)
        
        # 영상 파일 확장자 체크 (필요시 추가)
        valid_exts = ('.mp4', '.mov', '.avi', '.mxf', '.prproj') 
        # .xml, .tmp 등 AME가 생성하는 임시 파일 무시
        if filename.startswith('.') or not filename.lower().endswith(valid_exts):
            return

        # -------------------------------------------------------
        # MODE 1: Input Monitor (Source -> HotFolder)
        # -------------------------------------------------------
        if self.mode == 'INPUT':
            logger.info(f"[{self.mode}] Detected: {filename}")
            
            # 안정화 대기
            if not wait_for_file_ready(filepath):
                logger.error(f"File skipped (not ready): {filename}")
                return

            try:
                # 1. 상대 경로 계산 (폴더 구조 파악)
                # 예: Source/CameraA/Take1.mov -> rel_path: CameraA\Take1.mov
                rel_path = os.path.relpath(filepath, DIR_SOURCE)
                
                # 2. 경로 평탄화 (Flattening)
                # 예: CameraA\Take1.mov -> CameraA___PATH___Take1.mov
                # os.sep (윈도우는 \)를 구분자로 치환
                flat_name = rel_path.replace(os.sep, PATH_DELIMITER)
                
                # 3. 목적지 경로 설정
                dest_path = os.path.join(DIR_HOT_FOLDER, flat_name)
                
                # 4. 복사 (Copy) - 원본 보존
                logger.info(f" -> Copying to HotFolder as: {flat_name}")
                shutil.copy2(filepath, dest_path)
                logger.info(f" -> [Success] Ready for AME: {flat_name}")

            except Exception as e:
                logger.error(f"Error processing Input file {filename}: {e}")

        # -------------------------------------------------------
        # MODE 2: Output Monitor (AME Output -> Final)
        # -------------------------------------------------------
        elif self.mode == 'OUTPUT':
            # 치환자가 없는 파일(일반 파일)은 무시하거나, 그냥 이동시킬 수도 있음.
            # 여기서는 치환자가 있는 파일만 '구조 복원 대상'으로 처리
            if PATH_DELIMITER not in filename:
                return

            logger.info(f"[{self.mode}] Detected Result: {filename}")

            # 안정화 대기
            if not wait_for_file_ready(filepath):
                logger.error(f"File skipped (not ready): {filename}")
                return

            try:
                # 1. 경로 복원 (Restoring)
                # 예: CameraA___PATH___Take1.mov -> CameraA\Take1.mov
                # 주의: AME가 변환하면서 확장자가 바뀌었을 수 있음 (.mp4 등)
                original_structure = filename.replace(PATH_DELIMITER, os.sep)
                
                # 2. 최종 목적지 경로
                final_dest_path = os.path.join(DIR_FINAL, original_structure)
                final_dest_dir = os.path.dirname(final_dest_path)

                # 3. 폴더 생성
                if not os.path.exists(final_dest_dir):
                    os.makedirs(final_dest_dir, exist_ok=True)

                # 4. 이동 (Move)
                # 혹시 이미 파일이 있다면? (덮어쓰기 or 스킵) -> 여기선 덮어쓰기 로직(remove then move)
                if os.path.exists(final_dest_path):
                    os.remove(final_dest_path)
                    
                logger.info(f" -> Restoring to: {original_structure}")
                shutil.move(filepath, final_dest_path)
                logger.info(f" -> [Success] Moved to Final: {final_dest_path}")

            except Exception as e:
                logger.error(f"Error processing Output file {filename}: {e}")


# ==============================================================================
# [Main] 메인 실행부
# ==============================================================================
def main():
    # 1. 경로 존재 여부 확인 및 생성
    required_dirs = [DIR_SOURCE, DIR_HOT_FOLDER, DIR_OUTPUT, DIR_FINAL]
    dir_names = ["SOURCE", "HOT_FOLDER", "OUTPUT", "FINAL"]
    
    for d, name in zip(required_dirs, dir_names):
        if not os.path.exists(d):
            try:
                os.makedirs(d, exist_ok=True)
                logger.info(f"Created directory: {d}")
            except Exception as e:
                logger.critical(f"Failed to create {name} directory: {d} / Error: {e}")
                return

    # 2. Observer 설정
    observer = Observer()

    # Input Monitor (Recursive=True: 하위 폴더 감지 필수)
    input_handler = RelayHandler(mode='INPUT')
    observer.schedule(input_handler, DIR_SOURCE, recursive=True)
    logger.info(f"Helper 1: Input Monitor attached to {DIR_SOURCE}")

    # Output Monitor (Recursive=False: AME는 보통 출력 폴더 루트에 파일을 뱉음)
    # 만약 AME가 하위 폴더를 만들 가능성이 있다면 True로 변경.
    # 하지만 Relay 방식의 핵심은 AME가 'Flat'하게 뱉은 걸 우리가 회수하는 것임.
    output_handler = RelayHandler(mode='OUTPUT')
    observer.schedule(output_handler, DIR_OUTPUT, recursive=False)
    logger.info(f"Helper 2: Output Monitor attached to {DIR_OUTPUT}")

    # 3. 시작
    observer.start()
    logger.info("="*50)
    logger.info("AME Relay System Started... (Press Ctrl+C to stop)")
    logger.info("="*50)

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
        logger.info("Stopping Relay System...")
    
    observer.join()

if __name__ == "__main__":
    main()
