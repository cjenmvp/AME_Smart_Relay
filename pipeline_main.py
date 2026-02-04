import sys
import os
import cv2 
import threading
import hashlib
import requests # pip install requests
import time
import json
import base64 # [Added] Layout Persistence
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                               QHBoxLayout, QTreeWidget, QTreeWidgetItem, QListWidget, 
                               QListWidgetItem, QLabel, QPushButton, QSplitter, 
                               QFrame, QStatusBar, QHeaderView, QFileDialog, QGroupBox, QLineEdit,
                               QTabWidget, QGridLayout, QMenu, QProgressBar, QTableWidget, QTableWidgetItem, QAbstractItemView, QScrollArea, QCheckBox, QInputDialog)
from PySide6.QtCore import Qt, QSize, QThread, Signal, QTimer, QObject, QByteArray # [Added] QByteArray
from PySide6.QtGui import QIcon, QFont, QPixmap, QColor, QImage, QAction, QPainter

import pipeline_core

# Cache Directory
CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache", "thumbnails")
if not os.path.exists(CACHE_DIR):
    os.makedirs(CACHE_DIR)

# --- Thumbnail Loader ---
class ThumbnailLoader(QThread):
    sig_loaded = Signal(str, QPixmap) # path, pixmap

    def __init__(self):
        super().__init__()
        self.queue = []
        self.mutex = threading.Lock()
        self.keep_running = True
        self.cond = threading.Condition()

    def add_job(self, path):
        with self.cond:
            if path not in self.queue:
                self.queue.append(path)
                self.cond.notify()

    def stop(self):
        with self.cond:
            self.keep_running = False
            self.cond.notify()

    def run(self):
        while True:
            path = None
            with self.cond:
                while not self.queue and self.keep_running:
                    self.cond.wait()
                if not self.keep_running:
                    return
                if self.queue:
                    path = self.queue.pop(0)
            
            if path:
                cache_path = self._get_cache_path(path)
                pix = None
                
                if os.path.exists(cache_path):
                    pix = QPixmap(cache_path)
                else:
                    pix = self._gen_thumbnail(path)
                    if pix:
                        pix.save(cache_path, "JPG")
                
                if pix:
                    self.sig_loaded.emit(path, pix)

    def _get_cache_path(self, file_path):
        mtime = str(os.path.getmtime(file_path))
        raw = f"{file_path}_{mtime}".encode('utf-8')
        hash_name = hashlib.md5(raw).hexdigest() + ".jpg"
        return os.path.join(CACHE_DIR, hash_name)

    def _gen_thumbnail(self, path):
        try:
            cap = cv2.VideoCapture(path)
            if not cap.isOpened(): return None
            ret, frame = cap.read()
            cap.release()
            if ret:
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                h, w, ch = frame.shape
                bytes_per_line = ch * w
                qimg = QImage(frame.data, w, h, bytes_per_line, QImage.Format_RGB888)
                return QPixmap.fromImage(qimg).scaled(220, 124, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        except:
            pass
        return None

# --- Node Monitor (Render Farm) ---
class NodeMonitorThread(QThread):
    sig_update = Signal(str, dict) # ip, data

    def __init__(self, node_ips):
        super().__init__()
        self.node_ips = node_ips
        self.keep_running = True

    def stop(self):
        self.keep_running = False

    def run(self):
        while self.keep_running:
            for ip in self.node_ips:
                try:
                    url = f"http://{ip}:8000/status"
                    resp = requests.get(url, timeout=2)
                    if resp.status_code == 200:
                        self.sig_update.emit(ip, resp.json())
                    else:
                        self.sig_update.emit(ip, {"error": "Error"})
                except:
                    self.sig_update.emit(ip, {"error": "Offline"})
            
            # Sleep 2 sec
            for _ in range(20):
                if not self.keep_running: break
                time.sleep(0.1)

class NodeCard(QFrame):
    def __init__(self, ip):
        super().__init__()
        self.ip = ip
        self.setFrameStyle(QFrame.StyledPanel | QFrame.Raised)
        self.setStyleSheet("background-color: #34495e; border-radius: 8px; margin: 5px;")
        self.setFixedSize(250, 180) # [Modified] Increased size from 200x150
        
        layout = QVBoxLayout(self)
        
        # Header (IP & Status)
        h_layout = QHBoxLayout()
        self.lbl_ip = QLabel(ip)
        self.lbl_ip.setFont(QFont("Arial", 11, QFont.Bold)) # [Modified] Slightly smaller font for safety
        self.lbl_status = QLabel("●") # Green/Red
        self.lbl_status.setStyleSheet("color: gray;")
        h_layout.addWidget(self.lbl_ip)
        h_layout.addStretch()
        h_layout.addWidget(self.lbl_status)
        layout.addLayout(h_layout)
        
        # Stats
        self.lbl_cpu = QLabel("CPU: -%")
        self.bar_cpu = QProgressBar()
        self.bar_cpu.setFixedHeight(12) # [Modified] Thicker bar
        self.bar_cpu.setStyleSheet("QProgressBar::chunk { background-color: #3498db; }")
        
        self.lbl_ram = QLabel("RAM: -%")
        self.bar_ram = QProgressBar()
        self.bar_ram.setFixedHeight(12)
        self.bar_ram.setStyleSheet("QProgressBar::chunk { background-color: #9b59b6; }")
        
        layout.addWidget(self.lbl_cpu)
        layout.addWidget(self.bar_cpu)
        layout.addWidget(self.lbl_ram)
        layout.addWidget(self.bar_ram)
        
        # AME Status
        self.lbl_ame = QLabel("AME: Unknown")
        self.lbl_ame.setStyleSheet("color: gray; font-size: 12px; font-weight: bold;") # [Modified] increased visibility
        layout.addWidget(self.lbl_ame)

    def update_data(self, data):
        if "error" in data:
            self.lbl_status.setStyleSheet("color: red;")
            self.lbl_ame.setText("OFFLINE")
            self.setEnabled(False)
        else:
            self.setEnabled(True)
            self.lbl_status.setStyleSheet("color: #2ecc71;") # Green
            
            cpu = data.get('cpu', 0)
            ram = data.get('ram', 0)
            ame = data.get('ame_running', False)
            
            self.lbl_cpu.setText(f"CPU: {cpu}%")
            self.bar_cpu.setValue(int(cpu))
            
            self.lbl_ram.setText(f"RAM: {ram}%")
            self.bar_ram.setValue(int(ram))
            
            if ame:
                self.lbl_ame.setText("AME: RUNNING")
                self.lbl_ame.setStyleSheet("color: #f1c40f; font-weight: bold;")
            else:
                self.lbl_ame.setText("AME: STOPPED")
                self.lbl_ame.setStyleSheet("color: gray;")

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        act_start = QAction("Start AME", self)
        act_start.triggered.connect(self.req_start_ame)
        act_kill = QAction("Kill AME", self)
        act_kill.triggered.connect(self.req_kill_ame)
        
        menu.addAction(act_start)
        menu.addAction(act_kill)
        menu.exec(event.globalPos())

    def req_start_ame(self):
        try: requests.post(f"http://{self.ip}:8000/start_ame", timeout=1)
        except: pass

    def req_kill_ame(self):
        try: requests.post(f"http://{self.ip}:8000/kill_ame", timeout=1)
        except: pass


# --- Main Application ---
class WorkerSignals(QObject):
    job_updated = Signal(str, str, int, str) # id, status, progress, message

class DrivingPipelineApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Driving Plate Automation Pipeline (Disguise)")
        self.setGeometry(100, 100, 1600, 950)
        self.setStyleSheet("background-color: #2c3e50; color: white;")
        
        # Signals
        self.signals = WorkerSignals()
        self.signals.job_updated.connect(self.update_job_row)
        
        # Core Logic
        self.core = pipeline_core.PipelineCore()
        # Connect Core Callback to Qt Signal
        self.core.on_job_update = self.emit_job_update
        
        # Async Thumbnails
        self.loader = ThumbnailLoader()
        self.loader.sig_loaded.connect(self.update_thumbnail)
        self.loader.start()
        
        # Render Farm Monitor
        self.active_nodes = ["172.16.1.224"] # Default Node (Mac Studio)
        self.monitor = NodeMonitorThread(self.active_nodes)
        self.monitor.sig_update.connect(self.update_node_status)
        self.monitor.start()

        self.node_widgets = {} # ip -> NodeCard
        self.job_rows = {} # job_id -> row_index
        
        self.tag_db = {} # [Added] Tag Database

        self.init_ui()

    def emit_job_update(self, job_id, status, progress, message):
        self.signals.job_updated.emit(job_id, status, progress, message)

    def closeEvent(self, event):
        self.save_config() # [Added] Save on close
        self.loader.stop()
        self.loader.wait()
        self.monitor.stop()
        self.monitor.wait()
        super().closeEvent(event)

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0,0,0,0)
        
        # Header
        header_frame = QFrame()
        header_frame.setStyleSheet("background-color: #34495e; border-bottom: 2px solid #2c3e50;")
        header_frame.setMaximumHeight(60) # [Modified] Limit height
        hl = QHBoxLayout(header_frame)
        hl.setContentsMargins(10, 5, 10, 5) # [Modified] Reduce margins
        title = QLabel("Driving Plate Automation Pipeline")
        title.setFont(QFont("Arial", 14, QFont.Bold)) # [Modified] Smaller font
        title.setStyleSheet("color: #f1c40f;")
        hl.addWidget(title)
        hl.addStretch()
        self.btn_load_root = QPushButton("📂 Set Library Root")
        self.btn_load_root.setStyleSheet("background-color: #2980b9; padding: 5px 15px; font-size: 12px; color: white; border-radius: 3px;") 
        self.btn_load_root.clicked.connect(self.select_root_folder)
        hl.addWidget(self.btn_load_root)
        main_layout.addWidget(header_frame)

        # Main Splitter (Left | Center | Right)
        self.main_splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(self.main_splitter)
        
        # --- 1. Left Sidebar (Library Tree & Config) ---
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setStyleSheet("background-color: #2c3e50; border: none;") # Match bg
        
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_scroll.setWidget(left_widget)
        
        # AME Config Group
        grp_ame = QGroupBox("1. Path Configuration (경로 설정)")
        # [Fix] Added margin-top: 20px and padding-top to prevent title clipping
        grp_ame.setStyleSheet("QGroupBox { font-weight: bold; border: 1px solid #7f8c8d; margin-top: 10px; padding-top: 15px; font-size: 12px; } QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 3px; }")
        ame_l = QVBoxLayout()
        
        # [Added] Reference Root Display
        self.ipt_ref = self.create_path_input(ame_l, "Reference Library (기준 라이브러리):")
        # Connect Ref input changes to Core (manual edit support)
        self.ipt_ref.textChanged.connect(lambda txt: self.core.set_reference_root(txt) if os.path.exists(txt) else None)

        self.ipt_watch = self.create_path_input(ame_l, "Watch Folder (AME 감시 폴더):")
        self.ipt_output = self.create_path_input(ame_l, "Output Folder (AME 출력 폴더):")
        
        # [Added] Path Replacement Config
        h_rep = QHBoxLayout()
        self.ipt_find = self.create_text_input(h_rep, "Find (찾을 문자):", "422")
        self.ipt_replace = self.create_text_input(h_rep, "Replace (바꿀 문자):", "nclc")
        ame_l.addLayout(h_rep)
        
        btn_save = QPushButton("💾 Save Config (설정 저장)")
        btn_save.setStyleSheet("background-color: #7f8c8d; font-size: 11px; margin-top: 5px;")
        btn_save.clicked.connect(self.save_config)
        ame_l.addWidget(btn_save)
        grp_ame.setLayout(ame_l)
        left_layout.addWidget(grp_ame)
        
        # Tree Label
        lbl_tree = QLabel("Reference Library (기준 라이브러리)")
        lbl_tree.setStyleSheet("font-weight: bold; margin-top: 10px; font-size: 13px;")
        left_layout.addWidget(lbl_tree)
        
        # [Added] Search Bar
        self.ipt_search = QLineEdit()
        self.ipt_search.setPlaceholderText("Search Name or #Tag...")
        self.ipt_search.setStyleSheet("background-color: #34495e; color: white; border: 1px solid #7f8c8d; padding: 4px;")
        self.ipt_search.textChanged.connect(self.filter_tree)
        left_layout.addWidget(self.ipt_search)
        
        # Tree Widget
        self.tree_widget = QTreeWidget()
        self.tree_widget.setHeaderHidden(True)
        self.tree_widget.setStyleSheet("background-color: #233140; border: none; font-size: 13px;")
        self.tree_widget.itemClicked.connect(self.on_tree_item_clicked)
        self.tree_widget.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree_widget.customContextMenuRequested.connect(self.on_tree_context_menu)
        left_layout.addWidget(self.tree_widget)
        
        self.main_splitter.addWidget(left_scroll)
        
        # --- 2. Center Area (Thumbnails + Job Queue) ---
        self.center_splitter = QSplitter(Qt.Vertical) # Make accessible for persistence
        
        # Top: Content Grid
        content_widget = QWidget()
        cont_layout = QVBoxLayout(content_widget)
        
        # --- [Step 1: Queue & Send] ---
        grp_step1 = QGroupBox("Step 1: Send to Render (렌더링 전송)")
        # [Fix] CSS for Title Clipping
        grp_step1.setStyleSheet("QGroupBox { font-weight: bold; border: 1px solid #7f8c8d; padding: 15px; margin-top: 15px; } QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 3px; }")
        layout_step1 = QVBoxLayout(grp_step1)
        
        self.grid_widget = QListWidget()
        self.grid_widget.setViewMode(QListWidget.IconMode)
        self.grid_widget.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.grid_widget.setIconSize(QSize(240, 135))
        self.grid_widget.setSpacing(15)
        self.grid_widget.setResizeMode(QListWidget.Adjust)
        self.grid_widget.setStyleSheet("""
            QListWidget { background-color: #2c3e50; border: none; } 
            QListWidget::item { background-color: #34495e; border-radius: 5px; color: white; padding: 5px; }
            QListWidget::item:selected { background-color: #d35400; }
        """)
        self.grid_widget.itemDoubleClicked.connect(self.on_grid_double_click)
        layout_step1.addWidget(self.grid_widget)
        
        btn_proc = QPushButton("▶ Run Step 1 (렌더팜 전송 시작)")
        btn_proc.setMinimumHeight(45)
        btn_proc.setStyleSheet("background-color: #27ae60; font-weight: bold; font-size: 14px;")
        btn_proc.clicked.connect(self.run_pipeline)
        layout_step1.addWidget(btn_proc)
        
        cont_layout.addWidget(grp_step1)
        
        # --- [Step 2: Relay Integration] ---
        grp_step2 = QGroupBox("Step 2: Organize & Sync (정리 및 전송)")
        # [Fix] CSS for Title Clipping
        grp_step2.setStyleSheet("QGroupBox { font-weight: bold; border: 1px solid #7f8c8d; padding: 15px; margin-top: 15px; } QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 3px; }")
        layout_step2 = QVBoxLayout(grp_step2)
        
        # Row 1: Director Path
        h_dir = QHBoxLayout()
        h_dir.addWidget(QLabel("Director Path (최종 목적지):"))
        self.ipt_director = QLineEdit()
        self.ipt_director.setPlaceholderText("Network Path e.g. Z:/Content")
        self.ipt_director.setStyleSheet("background-color: #34495e; color: white; border: 1px solid #7f8c8d;") 
        h_dir.addWidget(self.ipt_director)
        btn_browse_dir = QPushButton("...")
        btn_browse_dir.setFixedWidth(30)
        btn_browse_dir.clicked.connect(lambda: self.browse_path(self.ipt_director))
        h_dir.addWidget(btn_browse_dir)
        layout_step2.addLayout(h_dir)
        
        # Row 2: Options
        self.chk_delete_local = QCheckBox("Delete Local Output after Copy (복사 후 로컬 원본 삭제)")
        self.chk_delete_local.setStyleSheet("margin-top: 5px;")
        layout_step2.addWidget(self.chk_delete_local)
        
        # Row 3: Run Buttons
        h_btns = QHBoxLayout()
        
        # System Start Button (Toggle)
        self.btn_toggle_relay = QPushButton("▶ System Start (시스템 가동)")
        self.btn_toggle_relay.setMinimumHeight(45)
        self.btn_toggle_relay.setStyleSheet("background-color: #2ecc71; font-weight: bold; font-size: 14px; margin-top: 5px;")
        self.btn_toggle_relay.clicked.connect(self.toggle_relay_system)
        h_btns.addWidget(self.btn_toggle_relay)
        
        # Manual Scan Button
        self.btn_run_relay = QPushButton("Manual Scan (수동 정리)")
        self.btn_run_relay.setMinimumHeight(45) # Match Start button height
        self.btn_run_relay.setStyleSheet("background-color: #3498db; font-weight: bold; font-size: 12px; margin-top: 5px;")
        self.btn_run_relay.clicked.connect(self.run_relay_process)
        h_btns.addWidget(self.btn_run_relay)

        layout_step2.addLayout(h_btns)
        
        layout_step2.addLayout(h_btns)

        # Row 4: SyncBack Integration
        grp_sync = QGroupBox("3. SyncBack Settings (동기화 설정)")
        grp_sync.setStyleSheet("border: 1px solid #7f8c8d; margin-top: 10px; padding: 10px; font-weight: bold;")
        layout_sync = QVBoxLayout(grp_sync)
        
        h_sb1 = QHBoxLayout()
        h_sb1.addWidget(QLabel("Exe Path:"))
        self.ipt_sb_exe = QLineEdit(r"C:\Program Files\SyncBack\SyncBackPro.exe")
        self.ipt_sb_exe.setStyleSheet("background-color: #34495e; color: white; border: 1px solid #7f8c8d;")
        h_sb1.addWidget(self.ipt_sb_exe)
        layout_sync.addLayout(h_sb1)
        
        h_sb2 = QHBoxLayout()
        h_sb2.addWidget(QLabel("Profile:"))
        self.ipt_sb_profile = QLineEdit()
        self.ipt_sb_profile.setPlaceholderText("Profile Name (e.g., 'DisguiseSync')")
        self.ipt_sb_profile.setStyleSheet("background-color: #34495e; color: white; border: 1px solid #7f8c8d;")
        h_sb2.addWidget(self.ipt_sb_profile)
        
        self.btn_run_sync = QPushButton("Run SyncBack")
        self.btn_run_sync.setStyleSheet("background-color: #8e44ad; font-weight: bold; margin-left: 5px;")
        self.btn_run_sync.clicked.connect(self.run_manual_syncback)
        h_sb2.addWidget(self.btn_run_sync)
        layout_sync.addLayout(h_sb2)

        self.chk_sb_auto = QCheckBox("Run SyncBack after Manual Scan (스캔 후 자동 실행)")
        self.chk_sb_auto.setChecked(True)
        layout_sync.addWidget(self.chk_sb_auto)
        
        layout_step2.addWidget(grp_sync)
        
        cont_layout.addWidget(grp_step2)
        
        self.center_splitter.addWidget(content_widget)
        
        # Bottom: Job Queue
        self.job_panel = QGroupBox("Job Queue (작업 대기열)")
        # [Fix] Added min-height AND proper margin for title
        self.job_panel.setMinimumHeight(200) 
        self.job_panel.setStyleSheet("QGroupBox { font-weight: bold; font-size: 14px; border: 1px solid #7f8c8d; margin-top: 15px; padding-top: 15px; } QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 3px; }")
        job_layout = QVBoxLayout(self.job_panel)
        self.job_table = QTableWidget()
        self.job_table.setColumnCount(4)
        self.job_table.setHorizontalHeaderLabels(["SOURCE (원본)", "STATUS (상태)", "PROG", "MESSAGE (메시지)"])
        
        # [Modified] Allow User Resizing
        header = self.job_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Interactive) 
        header.setSectionResizeMode(1, QHeaderView.Interactive)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setSectionResizeMode(3, QHeaderView.Interactive)
        header.setStretchLastSection(True)
        
        self.job_table.setColumnWidth(0, 300) 
        self.job_table.setColumnWidth(1, 100)
        self.job_table.setColumnWidth(2, 150)
        
        self.job_table.setStyleSheet("background-color: #233140; gridline-color: #34495e; selection-background-color: #2980b9;")
        self.job_table.setSelectionBehavior(QAbstractItemView.SelectRows) 
        self.job_table.setEditTriggers(QAbstractItemView.NoEditTriggers) 
        
        job_layout.addWidget(self.job_table)
        self.center_splitter.addWidget(self.job_panel)
        self.center_splitter.setSizes([600, 300]) # Default, will be overwritten by load_config
        
        self.main_splitter.addWidget(self.center_splitter)
        
        # --- 3. Right Sidebar (Render Farm) ---
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        
        lbl_farm = QLabel("Render Nodes (렌더팜 상태)")
        lbl_farm.setStyleSheet("font-weight: bold; font-size: 14px; margin-bottom: 5px;")
        right_layout.addWidget(lbl_farm)
        
        # Simple Add UI
        farm_tool = QHBoxLayout()
        self.ipt_node_ip = QLineEdit("172.16.1.224")
        self.ipt_node_ip.setPlaceholderText("IP Address")
        btn_add_node = QPushButton("+")
        btn_add_node.setFixedWidth(30)
        btn_add_node.clicked.connect(self.add_node)
        farm_tool.addWidget(self.ipt_node_ip)
        farm_tool.addWidget(btn_add_node)
        right_layout.addLayout(farm_tool)

        # Scroll Area for Nodes
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background-color: #233140; border: none;")
        
        self.farm_container = QWidget()
        self.farm_layout = QVBoxLayout(self.farm_container)
        self.farm_layout.setAlignment(Qt.AlignTop)
        self.farm_layout.setSpacing(10)
        scroll.setWidget(self.farm_container)
        
        right_layout.addWidget(scroll)
        
        # System Log at bottom right
        lbl_log = QLabel("System Log (로그)")
        lbl_log.setStyleSheet("font-weight: bold; margin-top: 10px;")
        right_layout.addWidget(lbl_log)
        self.log_list = QListWidget()
        self.log_list.setStyleSheet("background-color: #233140; font-family: Consolas; font-size: 11px;")
        self.log_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.log_list.setFixedHeight(150)
        right_layout.addWidget(self.log_list)

        self.main_splitter.addWidget(right_widget)
        
        # Initial Sizes (Left, Center, Right)
        self.main_splitter.setSizes([280, 800, 240])

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

        self.load_config()

    # Re-impl add_node/card for vertical layout
    def add_node(self):
        ip = self.ipt_node_ip.text()
        if ip and ip not in self.active_nodes:
            self.active_nodes.append(ip)
            self.monitor.node_ips = self.active_nodes
            self.add_node_card(ip)

    def add_node_card(self, ip):
        if ip in self.node_widgets: return
        card = NodeCard(ip)
        self.node_widgets[ip] = card
        self.farm_layout.addWidget(card)

    def update_node_status(self, ip, data):
        if ip in self.node_widgets:
            self.node_widgets[ip].update_data(data)

    def run_pipeline(self):
        items = self.grid_widget.selectedItems()
        if not items:
            self.log_message("[Warning] No files selected.")
            return
        
        if not self.ipt_watch.text() or not self.ipt_output.text() or not self.ipt_director.text():
             self.log_message("[Error] Please configure ALL folder paths first.")
             return
             
        self.core.watch_folder = self.ipt_watch.text()
        self.core.output_folder = self.ipt_output.text()
        self.core.final_dest = self.ipt_director.text()
        # [Added] Pass replacement configs
        self.core.find_kw = self.ipt_find.text()
        self.core.replace_kw = self.ipt_replace.text()
        
        files = [item.data(Qt.UserRole) for item in items if item.data(Qt.UserRole)]
        count = self.queue_files_with_ui(files)

        self.core.start_queue()
        self.core.start_queue()
        self.log_message(f"Queued {count} jobs.")

    def run_relay_process(self):
        """Step 3 & 4: Trigger Relay Logic"""
        # Determine Reference Root (Config or Tree)
        # If tree loaded, use that. Or self.core.library_root
        ref_root = ""
        if hasattr(self.core, 'library_root') and self.core.library_root:
            ref_root = self.core.library_root
        else:
             # Fallback to config text? No config text for ref, only tree.
             # Check tree top item
             top = self.tree_widget.topLevelItem(0)
             if top: ref_root = top.data(0, Qt.UserRole)
        
        out_root = self.ipt_output.text()
        director_root = self.ipt_director.text()
        del_local = self.chk_delete_local.isChecked()
        k_find = self.ipt_find.text()
        k_replace = self.ipt_replace.text()
        
        # [Added] SyncBack Params
        sb_exe = ""
        sb_prof = ""
        if self.chk_sb_auto.isChecked():
            sb_exe = self.ipt_sb_exe.text()
            sb_prof = self.ipt_sb_profile.text()
        
        if not ref_root or not out_root:
             self.log_message("[Error] Reference Root (Library) and Output Path are required.")
             return
             
        self.log_message(">>> Starting Step 2: Post-Process Relay...")
        
        # Run in thread
        t = threading.Thread(target=self.core.run_relay_task, args=(out_root, ref_root, director_root, del_local, k_find, k_replace, sb_exe, sb_prof))
        t.daemon = True
        t.start()
    
    def run_manual_syncback(self):
        exe = self.ipt_sb_exe.text()
        prof = self.ipt_sb_profile.text()
        if not exe or not prof:
             self.log_message("[Error] SyncBack Exe Path or Profile Name is missing.")
             return
        self.log_message(f">>> Manually triggering SyncBack Profile: {prof}")
        # Run in thread to not freeze UI
        threading.Thread(target=self.core.run_syncback, args=(exe, prof, self.log_message), daemon=True).start()

    def toggle_relay_system(self):
        # Configuration Validation
        ref_root = ""
        top = self.tree_widget.topLevelItem(0)
        if top: ref_root = top.data(0, Qt.UserRole)
        else: ref_root = self.ipt_ref.text() # Fallback

        out_root = self.ipt_output.text()
        director_root = self.ipt_director.text()
        
        if not ref_root or not out_root or not director_root:
            self.log_message("[Error] 모든 경로(Ref, Output, Director)를 설정해주세요.")
            return

        # Core Config Update
        self.core.output_folder = out_root
        self.core.library_root = ref_root
        self.core.final_dest = director_root
        self.core.find_kw = self.ipt_find.text()
        self.core.replace_kw = self.ipt_replace.text()
        
        if not self.core.relay_running:
            # Start
            self.core.start_relay_watchdog()
            if self.core.relay_running:
                self.btn_toggle_relay.setText("■ Stop System (시스템 중지)")
                self.btn_toggle_relay.setStyleSheet("background-color: #e74c3c; font-weight: bold; font-size: 14px; margin-top: 5px;")
                self.log_message(">>> 시스템 가동 시작 (Auto Relay)")
        else:
            # Stop
            self.core.stop_relay_watchdog()
            self.btn_toggle_relay.setText("▶ System Start (시스템 가동)")
            self.btn_toggle_relay.setStyleSheet("background-color: #2ecc71; font-weight: bold; font-size: 14px; margin-top: 5px;")
            # self.log_message(">>> 시스템 중지됨") # Core에서 이미 로그 출력함


    def update_job_row(self, job_id, status, progress, message):
        if job_id == "SYSTEM":
            # Direct Log Message
            self.log_message(message)
            return

        row = self.job_rows.get(job_id)
        if row is not None:
            self.job_table.item(row, 1).setText(status)
            color = QColor("#bdc3c7")
            if status == "Processing": color = QColor("#f1c40f")
            elif status == "Completed": color = QColor("#2ecc71")
            elif status == "Failed": color = QColor("#e74c3c")
            self.job_table.item(row, 1).setForeground(color)
            self.job_table.cellWidget(row, 2).setValue(progress)
            self.job_table.item(row, 3).setText(message)

    # ... [Rest of methods: create_path_input, select_root_folder, load_tree, etc...]
    # Copying previous helper methods for brevity
    
    def create_path_input(self, parent_layout, label_text):
        lbl = QLabel(label_text)
        lbl.setStyleSheet("color: #bdc3c7; font-size: 11px;")
        parent_layout.addWidget(lbl)
        h = QHBoxLayout()
        le = QLineEdit()
        le.setStyleSheet("background-color: #34495e; color: white; border: 1px solid #7f8c8d;")
        btn = QPushButton("...")
        btn.setFixedWidth(30)
        btn.clicked.connect(lambda: self.browse_path(le))
        h.addWidget(le)
        h.addWidget(btn)
        parent_layout.addLayout(h)
        return le

    # [Added] Helper for simple text inputs
    def create_text_input(self, parent_layout, label_text, default_text=""):
        lbl = QLabel(label_text)
        lbl.setStyleSheet("color: #bdc3c7; font-size: 11px;")
        parent_layout.addWidget(lbl)
        le = QLineEdit(default_text)
        le.setStyleSheet("background-color: #34495e; color: white; border: 1px solid #7f8c8d;")
        parent_layout.addWidget(le)
        return le

    def browse_path(self, line_edit):
        p = QFileDialog.getExistingDirectory(self, "Select Folder")
        if p:
            line_edit.setText(p)
            if line_edit == self.ipt_watch: self.core.watch_folder = p
            elif line_edit == self.ipt_output: self.core.output_folder = p
            elif line_edit == self.ipt_final: self.core.final_dest = p

    def select_root_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Library Root")
        if folder:
            self.load_tree(folder)
            self.core.set_reference_root(folder)

    def load_tree(self, root_path):
        self.tree_widget.clear()
        self.load_tags() # [Added] Load tags first
        
        root_item = QTreeWidgetItem(self.tree_widget, [root_path])
        root_item.setData(0, Qt.UserRole, root_path)
        self._populate_tree_recursive(root_path, root_item)
        self.tree_widget.expandItem(root_item)

    def _populate_tree_recursive(self, current_path, parent_item):
        try:
            for name in sorted(os.listdir(current_path)):
                full_path = os.path.join(current_path, name)
                if os.path.isdir(full_path) and not name.startswith('.'):
                    # [Modified] Append tags to name if exists
                    tags = self.tag_db.get(full_path, [])
                    display_text = name
                    if tags:
                        display_text += f"   [{', '.join(tags)}]"
                        
                    item = QTreeWidgetItem(parent_item, [display_text])
                    item.setData(0, Qt.UserRole, full_path)
                    self._populate_tree_recursive(full_path, item)
        except: pass

    def on_tree_item_clicked(self, item, column):
        folder_path = item.data(0, Qt.UserRole)
        if folder_path: self.load_thumbnails(folder_path)

    # [Added] Context Menu for Tree
    def on_tree_context_menu(self, position):
        item = self.tree_widget.itemAt(position)
        if not item: return
        
        menu = QMenu()
        act_queue = QAction(f"Queue ALL files in '{item.text(0)}'", self)
        act_queue.triggered.connect(lambda: self.queue_folder_recursive(item.data(0, Qt.UserRole)))
        menu.addAction(act_queue)
        menu.addAction(act_queue)
        
        # [Added] Tag Edit Action
        act_tag = QAction(f"Edit Tags (#{item.text(0)})", self)
        act_tag.triggered.connect(lambda: self.edit_tags(item))
        menu.addAction(act_tag)
        
        menu.exec(self.tree_widget.viewport().mapToGlobal(position))

    def edit_tags(self, item):
        path = item.data(0, Qt.UserRole)
        # Load current tags
        current_tags = self.tag_db.get(path, [])
        tag_str = ", ".join(current_tags)
        
        text, ok = QInputDialog.getText(self, "Edit Tags", "Enter tags (comma separated):", text=tag_str)
        if ok:
            new_tags = [t.strip() for t in text.split(",") if t.strip()]
            self.tag_db[path] = new_tags
            self.save_tags()
            # Update Item Text or Tooltip to show tags?
            # Append tags to text for visibility? or just keep in search index?
            # Let's verify existing text first to avoid dupes
            base_name = os.path.basename(path)
            if new_tags:
                item.setText(0, f"{base_name}   [{', '.join(new_tags)}]")
            else:
                item.setText(0, base_name)

    def load_tags(self):
        self.tag_db = {}
        if hasattr(self.core, 'library_root') and self.core.library_root:
            json_path = os.path.join(self.core.library_root, "metadata.json")
            if os.path.exists(json_path):
                try:
                    with open(json_path, 'r', encoding='utf-8') as f:
                        self.tag_db = json.load(f)
                except: pass

    def save_tags(self):
        if hasattr(self.core, 'library_root') and self.core.library_root:
            json_path = os.path.join(self.core.library_root, "metadata.json")
            try:
                with open(json_path, 'w', encoding='utf-8') as f:
                    json.dump(self.tag_db, f, indent=4, ensure_ascii=False)
            except: pass

    def filter_tree(self, text):
        search_key = text.lower()
        
        def check_item(item):
            visible = False
            # Check self
            path = item.data(0, Qt.UserRole)
            name = item.text(0).lower()
            tags = [t.lower() for t in self.tag_db.get(path, [])]
            
            # Simple match: name or any tag contains search key
            match = (search_key in name)
            for t in tags:
                if search_key in t:
                    match = True
                    break
            
            # Check children
            for i in range(item.childCount()):
                child = item.child(i)
                child_visible = check_item(child)
                if child_visible: visible = True
            
            if match or not search_key: visible = True
            
            item.setHidden(not visible)
            if visible:
                p = item.parent()
                while p:
                    p.setHidden(False)
                    p = p.parent()
            return visible

        # Iterate top level
        for i in range(self.tree_widget.topLevelItemCount()):
            top = self.tree_widget.topLevelItem(i)
            check_item(top)

    def queue_folder_recursive(self, folder_path):
        if not folder_path: return
        
        if not self.ipt_watch.text() or not self.ipt_output.text() or not self.ipt_director.text():
             self.log_message("[Error] Please configure ALL folder paths first.")
             return

        self.core.watch_folder = self.ipt_watch.text()
        self.core.output_folder = self.ipt_output.text()
        self.core.final_dest = self.ipt_director.text() 
        self.core.find_kw = self.ipt_find.text()
        self.core.replace_kw = self.ipt_replace.text()
        
        files_found = []
        for root, dirs, files in os.walk(folder_path):
            for f in files:
                if f.lower().endswith(('.mp4', '.mov', '.mxf')):
                    files_found.append(os.path.join(root, f))
        
        if files_found:
             count = self.queue_files_with_ui(files_found)
             self.core.start_queue()
             self.log_message(f"[Queue] Added {count} files from folder.")
        else:
             self.log_message("[Queue] No video files found in folder.")

    # Re-implementing this properly to sync with UI table
    def queue_files_with_ui(self, file_paths):
        count = 0
        for path in file_paths:
            job = self.core.create_job(path)
            
            row = self.job_table.rowCount()
            self.job_table.insertRow(row)
            self.job_table.setItem(row, 0, QTableWidgetItem(os.path.basename(path)))
            self.job_table.setItem(row, 1, QTableWidgetItem("Queued"))
            p_bar = QProgressBar()
            p_bar.setStyleSheet("QProgressBar { border: 1px solid #555; border-radius: 3px; text-align: center; } QProgressBar::chunk { background-color: #3498db; }")
            p_bar.setValue(0)
            self.job_table.setCellWidget(row, 2, p_bar)
            self.job_table.setItem(row, 3, QTableWidgetItem("Waiting..."))
            
            self.job_rows[job.id] = row
            count += 1
        return count

    def load_thumbnails(self, folder_path):
        self.grid_widget.clear()
        self.loader.queue.clear()
        for f in sorted(os.listdir(folder_path)):
            if f.lower().endswith(('.mp4', '.mov', '.mxf')):
                full_path = os.path.join(folder_path, f)
                item = QListWidgetItem(f)
                item.setData(Qt.UserRole, full_path)
                pix = QPixmap(220, 124)
                pix.fill(QColor("#3d3d3d"))
                item.setIcon(QIcon(pix))
                self.grid_widget.addItem(item)
                self.loader.add_job(full_path)

    def update_thumbnail(self, path, pixmap):
        for i in range(self.grid_widget.count()):
            item = self.grid_widget.item(i)
            if item.data(Qt.UserRole) == path:
                item.setIcon(QIcon(pixmap))
                break

    def on_grid_double_click(self, item):
        path = item.data(Qt.UserRole)
        if path: os.startfile(path)

    # --- Config Logic ---
    def load_config(self):
        config_path = "pipeline_config.json"
        print(f"[DEBUG] Loading config from: {os.path.abspath(config_path)}")
        
        if os.path.exists(config_path):
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    
                    root = data.get("library_root", "")
                    if root and os.path.exists(root):
                        self.load_tree(root)
                        self.core.set_reference_root(root)
                        self.ipt_ref.setText(root) # [Added] Sync text input
                        
                    watch = data.get("watch_folder", "")
                    if watch: 
                        self.ipt_watch.setText(watch)
                        self.core.watch_folder = watch
                        
                    output = data.get("output_folder", "")
                    if output:
                        self.ipt_output.setText(output)
                        self.core.output_folder = output
                    
                    # final_dest logic removed as it duplicates director_path
                    # final = data.get("final_dest", "")
                    # if final:
                    #     self.ipt_director.setText(final)
                    #     self.core.final_dest = final
                    
                    # [Added] Load Find/Replace
                    self.ipt_find.setText(data.get("replace_find", "422"))
                    self.ipt_replace.setText(data.get("replace_with", "nclc"))

                    # [Added] Relay Settings
                    self.ipt_director.setText(data.get("director_path", ""))
                    self.chk_delete_local.setChecked(data.get("delete_local", False))
                    
                    # [Added] SyncBack Settings
                    self.ipt_sb_exe.setText(data.get("syncback_exe", r"C:\Program Files\SyncBack\SyncBackPro.exe"))
                    self.ipt_sb_profile.setText(data.get("syncback_profile", ""))

                    nodes = data.get("active_nodes", [])
                    for ip in nodes:
                        self.add_node_card(ip)
                        if ip not in self.active_nodes:
                            self.active_nodes.append(ip)
                    self.monitor.node_ips = self.active_nodes 
                    
                    # [Added] Restore Layout
                    geom = data.get("win_geometry")
                    if geom: self.restoreGeometry(QByteArray(base64.b64decode(geom)))
                    
                    sp_main = data.get("main_splitter")
                    if sp_main: self.main_splitter.restoreState(QByteArray(base64.b64decode(sp_main)))
                    
                    sp_center = data.get("center_splitter")
                    if sp_center: self.center_splitter.restoreState(QByteArray(base64.b64decode(sp_center)))
                        
            except Exception as e:
                self.log_message(f"[Config] Error loading: {e}")

    def save_config(self):
        print("[DEBUG] Saving Config...")
        data = {
            "library_root": self.ipt_ref.text(), # [Modified] Use text input
            "watch_folder": self.ipt_watch.text(),
            "output_folder": self.ipt_output.text(),
            "director_path": self.ipt_director.text(),
            "replace_with": self.ipt_replace.text(),
            
            # Relay Settings
            "director_path": self.ipt_director.text(),
            "delete_local": self.chk_delete_local.isChecked(),
            "active_nodes": self.active_nodes,
            
            # [Added] SyncBack Settings
            "syncback_exe": self.ipt_sb_exe.text(),
            "syncback_profile": self.ipt_sb_profile.text(),

            # [Added] Layout Persistence
            "win_geometry": base64.b64encode(self.saveGeometry().data()).decode('utf-8'),
            "main_splitter": base64.b64encode(self.main_splitter.saveState().data()).decode('utf-8'),
            "center_splitter": base64.b64encode(self.center_splitter.saveState().data()).decode('utf-8')
        }
        
        # Get root from tree if exists
        root_item = self.tree_widget.topLevelItem(0)
        if root_item:
            data["library_root"] = root_item.data(0, Qt.UserRole)
            
        try:
            with open("pipeline_config.json", "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
            print(f"[DEBUG] Saved to {os.path.abspath('pipeline_config.json')}")
        except Exception as e:
            print(f"Error saving config: {e}")

    def log_message(self, msg):
        if hasattr(self, 'log_list'):
            item = QListWidgetItem(f"[{time.strftime('%H:%M:%S')}] {msg}")
            self.log_list.addItem(item)
            self.log_list.scrollToBottom()
        else:
            print(f"[Log] {msg}")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = DrivingPipelineApp()
    
    # [Fix] Connect save on quit explicitly
    app.aboutToQuit.connect(window.save_config)
    
    window.show()
    sys.exit(app.exec())
