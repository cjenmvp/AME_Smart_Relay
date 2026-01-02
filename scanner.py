import os
import config
import logging

def scan_directory(directory=config.SOURCE_DIR, extensions=config.WATCH_EXTENSIONS):
    """
    지정된 디렉토리에서 특정 확장자를 가진 파일을 검색합니다.
    """
    found_files = []
    
    if not os.path.exists(directory):
        logging.error(f"Directory not found: {directory}")
        return found_files

    for root, dirs, files in os.walk(directory):
        for file in files:
            if file.lower().endswith(extensions):
                full_path = os.path.join(root, file)
                found_files.append(full_path)
    
    return found_files

if __name__ == "__main__":
    # 테스트 코
    files = scan_directory()
    print(f"Found {len(files)} files.")
    for f in files[:5]:
        print(f)
