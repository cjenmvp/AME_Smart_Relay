import os

# 설정 (Configuration)
SOURCE_DIR = r"Y:\1_DrivingPlate_Prores Library"
OUTPUT_DIR = r"Y:\1_DrivingPlate_Prores Library\Converted"  # 변환된 파일이 저장될 위치 예시
WATCH_EXTENSIONS = ('.mp4', '.mov')

# Adobe Media Encoder 관련 설정
AME_PATH = r"C:\Program Files\Adobe\Adobe Media Encoder 2025.exe" # 사용자 환경에 맞게 수정 필요
PRESET_PATH = r"D:\1_coding\codec convert Rendering\NotchLC.epr" # 프리셋 경로 예시

# 로그 설정
LOG_FILE = "ame_automation.log"
