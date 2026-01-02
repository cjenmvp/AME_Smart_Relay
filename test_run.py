import logging
import config
import scanner
import ame_connector

# 로깅 설정
logging.basicConfig(
    filename=config.LOG_FILE,
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

def main():
    print("=== AME Automation Tool Starting ===")
    logging.info("Automation started.")
    
    # 1. 파일 스캔
    print(f"Scanning directory: {config.SOURCE_DIR}")
    files = scanner.scan_directory()
    
    if not files:
        print("No files found.")
        logging.info("No files found.")
        return

    print(f"Found {len(files)} files. Processing first 5 for test...")
    
    # 2. AME 큐에 추가 (테스트로 처음 5개만)
    for file_path in files[:5]:
        ame_connector.add_file_to_ame_queue(file_path)
    
    print("=== Test Run Completed ===")

if __name__ == "__main__":
    main()
