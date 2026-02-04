import os
import shutil
import time

def get_stem(filename):
    """확장자를 제외한 파일명 추출"""
    return os.path.splitext(filename)[0]

class StructureMatcher:
    def __init__(self, ref_root):
        self.ref_root = ref_root
        # { "파일명(소문자)": "상대경로" } 형태로 맵핑 데이터를 저장
        self.ref_map = {}
        self._build_map()

    def _build_map(self):
        """기준 폴더를 스캔하여 파일 위치 지도를 생성"""
        if not os.path.exists(self.ref_root):
            return

        for root, dirs, files in os.walk(self.ref_root):
            for file in files:
                # 시스템 파일 등은 무시
                if file.startswith('.'): continue
                
                # 상대 경로 계산 (예: SubFolder/File.mp4)
                rel_path = os.path.relpath(os.path.join(root, file), self.ref_root)
                dirname = os.path.dirname(rel_path)
                
                # 매칭 키: 확장자 뺀 파일명을 소문자로 통일
                stem = get_stem(file).lower()
                
                # 중복 파일이 있다면 덮어쓰거나, 리스트로 관리 가능하나 여기선 최신 경로로 덮어씀
                self.ref_map[stem] = dirname

    def find_original(self, target_stem):
        """
        입력된 파일명(target_stem)이 기준 폴더에 있는지 확인.
        1. 그대로 매칭 시도
        2. _1, _2 등 AME 접미사 제거 후 매칭 시도
        """
        search_key = target_stem.lower()

        # 1차 시도: 정확한 매칭
        if search_key in self.ref_map:
            return self.ref_map[search_key]

        # 2차 시도: 끝에 _1, _2 등이 붙었는지 확인하고 제거
        # AME는 보통 _1, _2 등을 붙임. 안전하게 뒤에서부터 체크
        import re
        # 정규식: 문자열 끝에 '_숫자' 패턴이 있는지 확인
        match = re.search(r'_(\d+)$', search_key)
        if match:
            # _1 부분을 제거한 순수 이름으로 다시 검색
            clean_key = search_key[:match.start()]
            if clean_key in self.ref_map:
                return self.ref_map[clean_key]

        return None

def calculate_target_path(rel_dir, output_root, find_kw="", replace_kw=""):
    """
    최종 이동할 경로를 계산합니다.
    사용자가 입력한 문자열 치환(Find/Replace)도 여기서 적용합니다.
    """
    final_dir_name = rel_dir
    
    # 폴더명에 키워드 치환 적용 (옵션)
    if find_kw and find_kw in final_dir_name:
        final_dir_name = final_dir_name.replace(find_kw, replace_kw)

    # 타겟 파일명은 원본 유지를 원칙으로 하되, 필요시 수정 가능
    # 여기서는 폴더 경로만 계산해서 리턴
    return final_dir_name

def safe_move_file(src_path, dest_folder, dest_filename):
    """
    파일을 안전하게 이동합니다. 폴더가 없으면 생성합니다.
    """
    try:
        if not os.path.exists(dest_folder):
            os.makedirs(dest_folder, exist_ok=True)

        dest_path = os.path.join(dest_folder, dest_filename)

        # 소스와 목적지가 같으면 스킵
        if os.path.abspath(src_path) == os.path.abspath(dest_path):
            return False, "제자리 이동 (Skip)"

        # 파일 이동 (shutil.move는 덮어쓰기 가능, 안전을 위해 기존 파일 있으면 백업 로직 추가 가능)
        # 여기서는 덮어쓰기 모드로 동작 (AME 워크플로우 특성상)
        shutil.move(src_path, dest_path)
        return True, "이동 성공"
    except Exception as e:
        return False, str(e)

def encode_path_to_filename(rel_path):
    """
    상대 경로를 안전한 파일명으로 변환합니다.
    예: "Scene1/Shot3/test.mov" -> "Scene1___Shot3___test.mov"
    """
    # Windows/Unix 경로 구분자 통일
    normalized = rel_path.replace("\\", "/")
    # 구분자를 '___'로 치환
    encoded = normalized.replace("/", "___")
    return encoded

def decode_filename_to_path(filename):
    """
    인코딩된 파일명을 상대 경로와 파일명으로 분리합니다.
    Ref based가 아닌 파일은 (None, filename) 리턴
    """
    if "___" not in filename:
        return None, filename
    
    # 확장자 분리
    stem, ext = os.path.splitext(filename)
    
    # AME 접미사 (_1 등) 제거를 여기서 먼저 시도할수도 있으나
    # 보통 ___ 구조가 깨지지 않았다면 바로 split 가능
    
    parts = stem.split("___")
    real_filename = parts[-1] + ext
    rel_dir = os.path.join(*parts[:-1]) if len(parts) > 1 else ""
    
    return rel_dir, real_filename

