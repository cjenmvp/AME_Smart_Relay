import sys
import os
import cv2 
import threading
import hashlib
import requests # pip install requests
import time
import json # [Added] Fix NameError
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                               QHBoxLayout, QTreeWidget, QTreeWidgetItem, QListWidget, 
                               QListWidgetItem, QLabel, QPushButton, QSplitter, 
                               QFrame, QStatusBar, QHeaderView, QFileDialog, QGroupBox, QLineEdit,
                               QTabWidget, QGridLayout, QMenu, QProgressBar, QTableWidget, QTableWidgetItem, QAbstractItemView, QScrollArea)
from PySide6.QtCore import Qt, QSize, QThread, Signal, QTimer, QObject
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
        self.active_nodes = ["172.16.1.191"] # Default Node
        self.monitor = NodeMonitorThread(self.active_nodes)
        self.monitor.sig_update.connect(self.update_node_status)
        self.monitor.start()

        self.node_widgets = {} # ip -> NodeCard
        self.job_rows = {} # job_id -> row_index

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
        grp_ame = QGroupBox("AME Configuration")
        grp_ame.setStyleSheet("QGroupBox { font-weight: bold; border: 1px solid #7f8c8d; margin-top: 10px; padding-top: 10px; font-size: 12px; }")
        ame_l = QVBoxLayout()
        self.ipt_watch = self.create_path_input(ame_l, "Watch Folder:")
        self.ipt_output = self.create_path_input(ame_l, "Output Folder:")
        self.ipt_final = self.create_path_input(ame_l, "Final Destination (Reorg):") 
        
        # [Added] Path Replacement Config
        h_rep = QHBoxLayout()
        self.ipt_find = self.create_text_input(h_rep, "Find (File/Folder):", "422")
        self.ipt_replace = self.create_text_input(h_rep, "Replace with:", "nclc")
        ame_l.addLayout(h_rep)
        
        btn_save = QPushButton("💾 Save Config")
        btn_save.setStyleSheet("background-color: #7f8c8d; font-size: 11px; margin-top: 5px;")
        btn_save.clicked.connect(self.save_config)
        ame_l.addWidget(btn_save)
        grp_ame.setLayout(ame_l)
        left_layout.addWidget(grp_ame)
        
        # Tree Label
        lbl_tree = QLabel("Reference Library")
        lbl_tree.setStyleSheet("font-weight: bold; margin-top: 10px; font-size: 13px;")
        left_layout.addWidget(lbl_tree)
        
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
        center_splitter = QSplitter(Qt.Vertical)
        
        # Top: Content Grid
        content_widget = QWidget()
        cont_layout = QVBoxLayout(content_widget)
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
        cont_layout.addWidget(self.grid_widget)
        
        btn_proc = QPushButton("▶ Start Pipeline (Queue Selected)")
        btn_proc.setMinimumHeight(45)
        btn_proc.setStyleSheet("background-color: #27ae60; font-weight: bold; font-size: 14px;")
        btn_proc.clicked.connect(self.run_pipeline)
        cont_layout.addWidget(btn_proc)
        
        center_splitter.addWidget(content_widget)
        
        # Bottom: Job Queue
        self.job_panel = QGroupBox("Job Queue")
        self.job_panel.setStyleSheet("QGroupBox { font-weight: bold; font-size: 14px; border: 1px solid #7f8c8d; margin-top: 10px; }")
        job_layout = QVBoxLayout(self.job_panel)
        self.job_table = QTableWidget()
        self.job_table.setColumnCount(4)
        self.job_table.setHorizontalHeaderLabels(["Source File", "Status", "Progress", "Log Message"])
        
        # [Modified] Allow User Resizing
        header = self.job_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Interactive) 
        header.setSectionResizeMode(1, QHeaderView.Interactive)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setSectionResizeMode(3, QHeaderView.Interactive)
        header.setStretchLastSection(True)
        
        self.job_table.setColumnWidth(0, 300) # Give more space to Source
        self.job_table.setColumnWidth(1, 100)
        self.job_table.setColumnWidth(2, 150)
        
        self.job_table.setStyleSheet("background-color: #233140; gridline-color: #34495e; selection-background-color: #2980b9;")
        self.job_table.setSelectionBehavior(QAbstractItemView.SelectRows) # Select full row
        self.job_table.setEditTriggers(QAbstractItemView.NoEditTriggers) # Read-only text, but selectable
        
        job_layout.addWidget(self.job_table)
        center_splitter.addWidget(self.job_panel)
        center_splitter.setSizes([600, 300])
        
        self.main_splitter.addWidget(center_splitter)
        
        # --- 3. Right Sidebar (Render Farm) ---
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        
        lbl_farm = QLabel("Render Farm Nodes")
        lbl_farm.setStyleSheet("font-weight: bold; font-size: 14px; margin-bottom: 5px;")
        right_layout.addWidget(lbl_farm)
        
        # Simple Add UI
        farm_tool = QHBoxLayout()
        self.ipt_node_ip = QLineEdit("172.16.1.191")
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
        lbl_log = QLabel("System Log")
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
        
        if not self.ipt_watch.text() or not self.ipt_output.text() or not self.ipt_final.text():
             self.log_message("[Error] Please configure ALL folder paths first.")
             return
             
        self.core.watch_folder = self.ipt_watch.text()
        self.core.output_folder = self.ipt_output.text()
        self.core.final_dest = self.ipt_final.text()
        # [Added] Pass replacement configs
        self.core.find_kw = self.ipt_find.text()
        self.core.replace_kw = self.ipt_replace.text()
        
        files = [item.data(Qt.UserRole) for item in items if item.data(Qt.UserRole)]
        count = self.queue_files_with_ui(files)

        self.core.start_queue()
        self.log_message(f"Queued {count} jobs.")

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
        root_item = QTreeWidgetItem(self.tree_widget, [root_path])
        root_item.setData(0, Qt.UserRole, root_path)
        self._populate_tree_recursive(root_path, root_item)
        self.tree_widget.expandItem(root_item)

    def _populate_tree_recursive(self, current_path, parent_item):
        try:
            for name in sorted(os.listdir(current_path)):
                full_path = os.path.join(current_path, name)
                if os.path.isdir(full_path) and not name.startswith('.'):
                    item = QTreeWidgetItem(parent_item, [name])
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
        menu.exec(self.tree_widget.viewport().mapToGlobal(position))

    def queue_folder_recursive(self, folder_path):
        if not folder_path: return
        
        if not self.ipt_watch.text() or not self.ipt_output.text() or not self.ipt_final.text():
             self.log_message("[Error] Please configure ALL folder paths first.")
             return

        self.core.watch_folder = self.ipt_watch.text()
        self.core.output_folder = self.ipt_output.text()
        self.core.final_dest = self.ipt_final.text() 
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
                        
                    watch = data.get("watch_folder", "")
                    if watch: 
                        self.ipt_watch.setText(watch)
                        self.core.watch_folder = watch
                        
                    output = data.get("output_folder", "")
                    if output:
                        self.ipt_output.setText(output)
                        self.core.output_folder = output
                    
                    final = data.get("final_dest", "")
                    if final:
                        self.ipt_final.setText(final)
                        self.core.final_dest = final
                    
                    # [Added] Load Find/Replace
                    self.ipt_find.setText(data.get("replace_find", "422"))
                    self.ipt_replace.setText(data.get("replace_with", "nclc"))

                    # Load Nodes
                    nodes = data.get("active_nodes", [])
                    for ip in nodes:
                        self.add_node_card(ip)
                        if ip not in self.active_nodes:
                            self.active_nodes.append(ip)
                    self.monitor.node_ips = self.active_nodes 
                        
            except Exception as e:
                self.log_message(f"[Config] Error loading: {e}")

    def save_config(self):
        print("[DEBUG] Saving Config...")
        data = {
            "library_root": "", 
            "watch_folder": self.ipt_watch.text(),
            "output_folder": self.ipt_output.text(),
            "final_dest": self.ipt_final.text(),
            "replace_find": self.ipt_find.text(), # [Added]
            "replace_with": self.ipt_replace.text(), # [Added]
            "active_nodes": self.active_nodes 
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
