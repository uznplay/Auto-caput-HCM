import customtkinter as ctk
from tkinter import filedialog, messagebox
import json
import os
import math
from pathlib import Path
import configparser
import random
import subprocess
import time
import pyautogui
import winreg
import threading
from threading import Thread
import datetime
import cv2
import numpy as np
from PIL import ImageGrab
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
import psutil
import sys
import uuid # ===== NEW CODE: Thêm uuid để tạo ID duy nhất cho hiệu ứng

# Fix encoding for Windows console
if sys.platform == 'win2in32':
    import io
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding='utf-8')
    if isinstance(sys.stderr, io.TextIOWrapper):
        sys.stderr.reconfigure(encoding='utf-8')

def safe_print(text):
    """Print text safely, handling encoding errors"""
    try:
        print(text)
    except UnicodeEncodeError:
        # Fallback: remove non-ASCII characters
        safe_text = text.encode('ascii', errors='ignore').decode('ascii')
        print(safe_text)

class MP4ExportHandler(FileSystemEventHandler):
    """Handler để theo dõi file .mp4 mới được export
    
    LOGIC MỚI:
    1. File đầu tiên (.mp4) → LÀ PREVIEW → Lưu lại tên & timestamp
    2. File thứ 2 (.mp4) → LÀ EXPORT THẬT → Verify
    """
    def __init__(self, manager):
        super().__init__()
        self.manager = manager  # Reference to CapCutManager
        
    def on_created(self, event):
        """Được gọi khi có file mới được tạo"""
        if event.is_directory:
            return
        
        # Chỉ xử lý file .mp4
        if event.src_path.lower().endswith('.mp4'):
            file_name = os.path.basename(event.src_path)
            safe_print(f"🎬 Phát hiện file MP4 mới: {file_name}")
            
            # CASE 1: File preview chưa có → ĐÂY LÀ FILE PREVIEW
            if self.manager.preview_file is None:
                safe_print(f"📌 ĐÂY LÀ FILE PREVIEW: {file_name}")
                safe_print(f"   → Lưu lại và chờ file export thật...")
                
                # Lưu tên file preview & timestamp
                self.manager.preview_file = event.src_path
                try:
                    self.manager.preview_timestamp = os.path.getmtime(event.src_path)
                except:
                    self.manager.preview_timestamp = time.time()
                
                # Thu hẹp watchdog về folder chứa file này
                preview_folder = os.path.dirname(event.src_path)
                safe_print(f"🔍 Thu hẹp watchdog về: {preview_folder}")
                
                # KHÔNG verify, chỉ đợi file tiếp theo
                return
            
            # CASE 2: ĐÃ CÓ FILE PREVIEW → Kiểm tra xem có phải file export thật không
            else:
                # Kiểm tra: File này KHÁC file preview & timestamp mới hơn
                if event.src_path != self.manager.preview_file:
                    try:
                        current_timestamp = os.path.getmtime(event.src_path)
                    except:
                        current_timestamp = time.time()
                    
                    if current_timestamp > self.manager.preview_timestamp:
                        safe_print(f"✅ ĐÂY LÀ FILE EXPORT THẬT: {file_name}")
                        safe_print(f"   (Timestamp: {current_timestamp} > Preview: {self.manager.preview_timestamp})")
                        
                        # Reset preview file
                        self.manager.preview_file = None
                        self.manager.preview_timestamp = None
                        
                        # VERIFY video này
                        self.manager.verify_exported_video(event.src_path)
                    else:
                        safe_print(f"⚠️ File này CŨ HƠN preview → BỎ QUA")
                else:
                    safe_print(f"⚠️ File này TRÙNG với preview → BỎ QUA")

class CapCutManager(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("CapCut Project Manager Pro")
        self.geometry("1200x750")
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        
        # Load config
        self.config_file = "config.ini"
        self.load_config()
        
        self.projects = []
        
        # Project type selection
        self.project_type = "Elena"  # Default to Elena
        
        # Export batch state
        self.is_exporting = False
        self.export_thread = None
        
        # Project status tracking
        self.project_status = {}  # {project_name: {'status': 'idle/rendering/rendered/error', 'label': CTkLabel}}
        
        # Watchdog để theo dõi file .mp4
        self.mp4_observer = None
        self.mp4_handler = None
        self.current_exporting_project = None  # Lưu thông tin project đang export
        self.expected_video_duration = None  # Độ dài video mong đợi (giây)
        self.export_completed_event = threading.Event()  # Event để signal export xong
        self.preview_file = None  # File preview đầu tiên (d3156fdc-xxx.mp4)
        self.preview_timestamp = None  # Timestamp của file preview
        
        # ===== PROJECT TYPE CONFIG =====
        self.setup_project_configs()
        
        self.setup_ui()
        
        # Auto-load projects on startup
        self.after(100, self.load_projects)
    
    def setup_project_configs(self):
        """Setup configurations for different project types"""
        
        # Elena project config (original)
        self.elena_config = {
        # Kích thước chữ
            'font_size': 7,
            'text_size': 30,  # px render
            
            # In đậm
            'bold': True,
            
            # Màu chữ & viền (từ preset)
            'text_color': "#ffffff",
            'stroke_color': "#000000",
            'border_width': 0.08,
            
            # Dãn dòng & dãn chữ
            'line_spacing': 0.25,  # Line = 5 trong UI (giá trị thực tế từ Elena draft)
            'letter_spacing': 0.0,  # Character = 0
            
            # Căn lề & bề rộng dòng
            'alignment': 1,  # center
            'line_max_width': 0.82,
            
            # Vị trí
            'transform_y': -0.73,  # đẩy lên trên
            'transform_x': 0.0,
            
            # Không đổ bóng/nền
            'has_shadow': False,
            'background_style': 0,
            
            # Audio volume
            'audio_volume_db': 15.0,
            
            # Project type specific
            'randomize_videos': False,
            'sync_character_timing': False
        }
        
        # Reddit Anh project config
        self.reddit_config = {
            # Kích thước chữ (GIỐNG ELENA)
            'font_size': 7,
            'text_size': 30,  # px render
            
            # In đậm (GIỐNG ELENA)
            'bold': True,
            
            # Màu chữ & viền (GIỐNG ELENA)
            'text_color': "#ffffff",
            'stroke_color': "#000000",
            'border_width': 0.08,
            
            # Dãn dòng & dãn chữ (GIỐNG ELENA)
            'line_spacing': 0.25,  # Line = 5 trong UI (giá trị thực tế từ Elena draft)
            'letter_spacing': 0.0,  # Character = 0
            
            # Căn lề & bề rộng dòng (GIỐNG ELENA)
            'alignment': 1,  # center
            'line_max_width': 0.82,
            
            # Vị trí (GIỐNG ELENA)
            'transform_y': -0.73,  # đẩy lên trên
            'transform_x': 0.0,
            
            # KHÔNG đổ bóng/nền (GIỐNG ELENA - ĐÃ SỬA)
            'has_shadow': False,
            'background_style': 0,
            
            # Audio volume (18dB cho Reddit)
            'audio_volume_db': 18.0,
            
            # Project type specific
            'randomize_videos': True,
            'sync_character_timing': True
        }
        
        # Set current config based on project type
        self.update_current_config()
    
    def update_current_config(self):
        """Update current config based on selected project type"""
        if self.project_type == "Elena":
            self.current_config = self.elena_config
        elif self.project_type == "Reddit Anh":
            self.current_config = self.reddit_config
        else:
            self.current_config = self.elena_config  # Default fallback
    
    def fix_subtitle_text(self, text):
        """
        Fix subtitle text formatting:
        1. Fix apostrophes: 'LL → 'll, 'Re → 're, etc.
        2. Title case: capitalize each word
        """
        # Fix apostrophes (case-insensitive replacements)
        replacements = {
            "'LL": "'ll",
            "'ll": "'ll",
            "'M": "'m",
            "'RE": "'re",
            "'Re": "'re",
            "'D": "'d",
            "'T": "'t",
            "'S": "'s",
            "'VE": "'ve",
            "'Ve": "'ve",
        }
        
        for old, new in replacements.items():
            text = text.replace(old, new)
        
        # Title case: capitalize first letter of each word
        # Split by spaces and capitalize each word
        words = text.split()
        capitalized_words = [word.capitalize() for word in words]
        text = ' '.join(capitalized_words)
        
        return text
    
    def load_config(self):
        """Load configuration from config.ini"""
        config = configparser.ConfigParser()
        
        if os.path.exists(self.config_file):
            config.read(self.config_file, encoding='utf-8')
            self.projects_path = config.get('Settings', 'projects_path', fallback="D:\\project\\CapCut Drafts")
        else:
            # Create default config
            self.projects_path = "D:\\project\\CapCut Drafts"
            self.save_config()
    
    def save_config(self):
        """Save configuration to config.ini"""
        config = configparser.ConfigParser()
        config['Settings'] = {
            'projects_path': self.projects_path
        }
        
        with open(self.config_file, 'w', encoding='utf-8') as f:
            config.write(f)
        
    def setup_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        
        # Header
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        header_frame.grid_columnconfigure(1, weight=1)
        
        # Row 1: Project type selection
        ctk.CTkLabel(header_frame, text="🎬", font=("Arial", 16)).grid(row=0, column=0, padx=(0, 10))
        self.project_type_combo = ctk.CTkComboBox(header_frame, values=["Elena", "Reddit Anh"], 
                                                command=self.on_project_type_change, width=120)
        self.project_type_combo.set("Elena")
        self.project_type_combo.grid(row=0, column=1, padx=5, sticky="w")
        
        # Row 2: Folder selection
        ctk.CTkLabel(header_frame, text="📁", font=("Arial", 16)).grid(row=1, column=0, padx=(0, 10), pady=(10, 0))
        self.path_entry = ctk.CTkEntry(header_frame, placeholder_text="Chọn thư mục CapCut Drafts...")
        self.path_entry.insert(0, self.projects_path)
        self.path_entry.grid(row=1, column=1, padx=5, sticky="ew", pady=(10, 0))
        
        ctk.CTkButton(header_frame, text="📂 Chọn", command=self.select_folder, width=90, 
                     corner_radius=8).grid(row=1, column=2, padx=5, pady=(10, 0))
        ctk.CTkButton(header_frame, text="🔄 Tải", command=self.load_projects, width=90,
                     corner_radius=8, fg_color="#1f6aa5", hover_color="#144870").grid(row=1, column=3, padx=5, pady=(10, 0))
        
        # Main content
        main_container = ctk.CTkFrame(self, fg_color="transparent")
        main_container.grid(row=1, column=0, padx=20, pady=(0, 10), sticky="nsew")
        main_container.grid_columnconfigure(1, weight=1)
        main_container.grid_rowconfigure(0, weight=1)
        
        # Left: Projects list
        projects_frame = ctk.CTkFrame(main_container)
        projects_frame.grid(row=0, column=0, padx=(0, 10), sticky="nsew")
        projects_frame.grid_columnconfigure(0, weight=1)
        projects_frame.grid_rowconfigure(1, weight=1)
        
        projects_header = ctk.CTkFrame(projects_frame, fg_color=("#3b3b3b", "#2b2b2b"))
        projects_header.grid(row=0, column=0, sticky="ew", padx=2, pady=2)
        ctk.CTkLabel(projects_header, text="📋 PROJECTS", font=("Arial", 14, "bold")).pack(pady=12)
        
        self.projects_listbox = ctk.CTkScrollableFrame(projects_frame, width=300)
        self.projects_listbox.grid(row=1, column=0, sticky="nsew", padx=2, pady=(0, 2))
        self.projects_listbox.grid_columnconfigure(0, weight=1)
        
        self.project_checkboxes = []
        
        # Right: Settings/Info
        settings_container = ctk.CTkFrame(main_container)
        settings_container.grid(row=0, column=1, sticky="nsew")
        settings_container.grid_columnconfigure(0, weight=1)
        settings_container.grid_rowconfigure(1, weight=1)
        
        tabs_header = ctk.CTkFrame(settings_container, fg_color=("#3b3b3b", "#2b2b2b"))
        tabs_header.grid(row=0, column=0, sticky="ew", padx=2, pady=2)
        ctk.CTkLabel(tabs_header, text="ℹ️ THÔNG TIN", font=("Arial", 14, "bold")).pack(pady=12)
        
        # Info display
        info_frame = ctk.CTkFrame(settings_container)
        info_frame.grid(row=1, column=0, sticky="nsew", padx=2, pady=(0, 2))
        
        self.info_text = ctk.CTkTextbox(info_frame, font=("Consolas", 11), wrap="word")
        self.info_text.pack(fill="both", expand=True, padx=10, pady=10)
        
        # Show current config
        self.update_info_display()
        
        # Footer: Action buttons
        button_frame = ctk.CTkFrame(self, fg_color="transparent")
        button_frame.grid(row=2, column=0, padx=20, pady=(10, 20), sticky="ew")
        button_frame.grid_columnconfigure((0, 1), weight=1)
        
        ctk.CTkButton(button_frame, text="✅ ÁP DỤNG CHO TẤT CẢ", command=self.apply_all,
                     font=("Arial", 14, "bold"), height=45, corner_radius=10,
                     fg_color="#2fa572", hover_color="#1f7850").grid(row=0, column=0, padx=5, sticky="ew")
        ctk.CTkButton(button_frame, text="📌 ÁP DỤNG CHO CÁC PROJECT CHỌN", command=self.apply_selected,
                     font=("Arial", 14, "bold"), height=45, corner_radius=10,
                     fg_color="#1f6aa5", hover_color="#144870").grid(row=0, column=1, padx=5, sticky="ew")
        
        # Export button
        export_frame = ctk.CTkFrame(self, fg_color="transparent")
        export_frame.grid(row=3, column=0, padx=20, pady=(10, 20), sticky="ew")
        export_frame.grid_columnconfigure(0, weight=1)
        
        self.export_btn = ctk.CTkButton(export_frame, text="AUTO EXPORT BATCH (SELECTED PROJECTS)", 
                                       command=self.start_batch_export,
                                       font=("Arial", 14, "bold"), height=45, corner_radius=10,
                                       fg_color="#d97706", hover_color="#b45309")
        self.export_btn.grid(row=0, column=0, sticky="ew")
    
    def on_project_type_change(self, choice):
        """Handle project type change"""
        self.project_type = choice
        self.update_current_config()
        self.update_info_display()
    
    # ===== NEW CODE: Update the UI to show new Elena features =====
    def update_info_display(self):
        """Update info display based on current project type"""
        config = self.current_config
        
        if self.project_type == "Elena":
            config_info = f"""⚙️  CẤU HÌNH ELENA PROJECT
═══════════════════════════════════════════════════

🔊 AUDIO SETTINGS:
  • Volume: {config['audio_volume_db']} dB (cố định)

🎬 VIDEO PROCESSING:
  • Randomize Order: {'Yes' if config['randomize_videos'] else 'No'}
  • Sync Character: {'Yes' if config['sync_character_timing'] else 'No'}
  • Auto Adjust Duration: Yes
  • Auto-add Mix Transition: Yes (1.5 giây)

✍️ SUBTITLE PROCESSING:
  • Auto-style Subtitles: Yes (Giống style Reddit Anh)
  • Fix Apostrophe & Title Case: Yes

═══════════════════════════════════════════════════

📝 HƯỚNG DẪN SỬ DỤNG:
1. Click "🔄 Tải" để load danh sách projects
2. Chọn projects muốn xử lý (hoặc áp dụng tất cả)
3. Click "✅ ÁP DỤNG" để xử lý

Tất cả settings được áp dụng tự động theo config Elena.
"""
        else:  # Reddit Anh
            config_info = f"""⚙️  CẤU HÌNH REDDIT ANH PROJECT
═══════════════════════════════════════════════════

🔊 AUDIO SETTINGS:
  • Volume: {config['audio_volume_db']} dB (Reddit style)

🎬 VIDEO PROCESSING:
  • Randomize Video Order: Yes
  • Sync Character Timing: Yes
  • Auto Adjust Video Duration: Yes
  • Duration Sync: Video duration = Audio duration
  
✍️ SUBTITLE PROCESSING:
  • Auto-style Subtitles: Yes
  • Fix Apostrophe & Title Case: Yes
  • Auto Adjust Position: Yes (tự động tìm nhóm subtitle 
    nhiều nhất và chỉnh vị trí y về -0.6296)

═══════════════════════════════════════════════════

📝 HƯỚNG DẪN SỬ DỤNG:
1. Click "🔄 Tải" để load danh sách projects
2. Chọn projects muốn xử lý (hoặc áp dụng tất cả)
3. Click "✅ ÁP DỤNG" để xử lý

Tất cả settings được áp dụng tự động theo config Reddit Anh.
"""
        
        self.info_text.configure(state="normal")
        self.info_text.delete("1.0", "end")
        self.info_text.insert("1.0", config_info)
        self.info_text.configure(state="disabled")
        
    def select_folder(self):
        folder = filedialog.askdirectory(initialdir=self.projects_path)
        if folder:
            self.projects_path = folder
            self.path_entry.delete(0, "end")
            self.path_entry.insert(0, folder)
            self.save_config()  # Save to config
            
    def load_projects(self):
        self.projects = []
        for checkbox, var in self.project_checkboxes:
            checkbox.destroy()
        self.project_checkboxes.clear()
        
        if not os.path.exists(self.projects_path):
            self.update_info("❌ Thư mục không tồn tại!")
            return
            
        try:
            items = os.listdir(self.projects_path)
            valid_projects = []
            
            for item in items:
                if item.startswith('.'):
                    continue
                    
                item_path = os.path.join(self.projects_path, item)
                if os.path.isdir(item_path):
                    draft_content = os.path.join(item_path, "draft_content.json")
                    draft_meta = os.path.join(item_path, "draft_meta_info.json")
                    
                    if os.path.exists(draft_content) and os.path.exists(draft_meta):
                        # Get modification time
                        mtime = os.path.getmtime(draft_content)
                        valid_projects.append((item, mtime))
                        
            # Sort by modification time (newest first)
            valid_projects.sort(key=lambda x: x[1], reverse=True)
            self.projects = [p[0] for p in valid_projects]
            
            # Clear old status tracking
            self.project_status.clear()
            
            # Configure grid columns
            self.projects_listbox.grid_columnconfigure(0, weight=1)
            self.projects_listbox.grid_columnconfigure(1, weight=0)
            
            for i, project in enumerate(self.projects):
                var = ctk.StringVar(value="off")
                
                # Checkbox
                checkbox = ctk.CTkCheckBox(self.projects_listbox, text=project, variable=var, 
                                          onvalue="on", offvalue="off", font=("Arial", 11),
                                          corner_radius=6)
                checkbox.grid(row=i, column=0, padx=10, pady=5, sticky="w")
                
                # Status label
                status_label = ctk.CTkLabel(self.projects_listbox, text="⚪ Idle", 
                                          font=("Arial", 10), 
                                          text_color="#9ca3af",
                                          width=100)
                status_label.grid(row=i, column=1, padx=10, pady=5, sticky="e")
                
                self.project_checkboxes.append((checkbox, var))
                
                # Track status
                self.project_status[project] = {
                    'status': 'idle',
                    'label': status_label
                }
                
            info_text = f"✅ Đã tìm thấy {len(self.projects)} projects:\n\n"
            for p in self.projects:
                info_text += f"📁 {p}\n"
            
            self.update_info(info_text)
            
        except Exception as e:
            self.update_info(f"❌ Lỗi khi load projects:\n{str(e)}")
            
    def update_info(self, text):
        self.info_text.configure(state="normal")
        self.info_text.delete("1.0", "end")
        self.info_text.insert("1.0", text)
        self.info_text.configure(state="disabled")
    
    def update_project_status(self, project_name, status):
        """Update status của project
        
        Args:
            project_name: Tên project
            status: 'idle' | 'rendering' | 'rendered' | 'error'
        """
        if project_name not in self.project_status:
            return
        
        # Status config
        status_config = {
            'idle': {
                'icon': '⚪',
                'text': 'Idle',
                'color': '#9ca3af'  # Gray
            },
            'rendering': {
                'icon': '🔵',
                'text': 'Rendering',
                'color': '#3b82f6'  # Blue
            },
            'rendered': {
                'icon': '🟢',
                'text': 'Rendered',
                'color': '#22c55e'  # Green
            },
            'error': {
                'icon': '🔴',
                'text': 'Error',
                'color': '#ef4444'  # Red
            }
        }
        
        config = status_config.get(status, status_config['idle'])
        
        # Update label
        label = self.project_status[project_name]['label']
        label.configure(
            text=f"{config['icon']} {config['text']}",
            text_color=config['color']
        )
        
        # Update status
        self.project_status[project_name]['status'] = status
        
    def apply_all(self):
        if not self.projects:
            messagebox.showwarning("Cảnh báo", "Chưa có projects nào!")
            return
            
        if messagebox.askyesno("Xác nhận", f"Áp dụng thay đổi cho TẤT CẢ {len(self.projects)} projects?"):
            self.process_projects(self.projects)
            
    def apply_selected(self):
        selected = [self.projects[i] for i, (cb, var) in enumerate(self.project_checkboxes) if var.get() == "on"]
        
        if not selected:
            messagebox.showwarning("Cảnh báo", "Chưa chọn project nào!")
            return
            
        if messagebox.askyesno("Xác nhận", f"Áp dụng thay đổi cho {len(selected)} projects đã chọn?"):
            self.process_projects(selected)
            
    def process_projects(self, projects_list):
        success = 0
        failed = 0
        results = []
        
        for project_name in projects_list:
            try:
                project_path = os.path.join(self.projects_path, project_name)
                result = self.modify_project(project_path)
                
                if result["success"]:
                    success += 1
                    results.append(f"✅ {project_name}")
                    results.append(f"   🎬 Project Type: {result['project_type']}")
                    results.append(f"   ⏱️  {result['videos_count']} videos × {result['duration_per_video_ms']:.0f} ms")
                    
                    if result['audio_duration'] > 0:
                        results.append(f"   🔊 Audio: {result['old_volume_db']:.1f}dB → {result['new_volume_db']:.1f}dB ({result['audio_duration']/1000000:.1f}s)")
                        results.append(f"   📝 Text: {result.get('synced_text', 0)} text đã đồng bộ với audio")
                        results.append(f"   ✨ Effects: {result['synced_effects']} effects đã đồng bộ với audio")
                        results.append(f"   🎨 Stickers: {result.get('synced_stickers', 0)} stickers đã đồng bộ với audio")
                    else:
                        results.append(f"   🔊 Audio: Không có")
                        results.append(f"   📝 Text: Không đồng bộ (không có audio)")
                        results.append(f"   ✨ Effects: Không đồng bộ (không có audio)")
                        results.append(f"   🎨 Stickers: Không đồng bộ (không có audio)")
                    
                    results.append(f"   🎬 Video: {result['videos_processed']} video đã xử lý")
                    
                    # ===== NEW CODE: Cập nhật log cho các tính năng mới =====
                    # Elena specific features
                    if result['project_type'] == "Elena":
                        if result.get('transitions_added', 0) > 0:
                            results.append(f"   ✨ Transitions: {result['transitions_added']} hiệu ứng 'Mix' đã được thêm")
                        if result.get('subtitle_fixed', 0) > 0:
                            results.append(f"   📄 Subtitle: {result['subtitle_fixed']} subtitle đã sửa & định dạng")

                    # Reddit Anh specific features
                    if result['project_type'] == "Reddit Anh":
                        if result['randomized']:
                            results.append(f"   🎲 Video Order: Randomized")
                        if result['character_synced']:
                            results.append(f"   👤 Character Timing: Synced with audio")
                        if result.get('subtitle_fixed', 0) > 0:
                            results.append(f"   📄 Subtitle: {result['subtitle_fixed']} subtitle đã sửa (apostrophe + Title Case)")
                        if result.get('adjusted_positions', 0) > 0:
                            results.append(f"   📍 Position: {result['adjusted_positions']} subtitle đã điều chỉnh vị trí về y=-0.6296")
                    
                    results.append("")
                else:
                    failed += 1
                    results.append(f"❌ {project_name}")
                    results.append(f"   Error: {result['error']}")
                    results.append("")
                    
            except Exception as e:
                failed += 1
                results.append(f"❌ {project_name}")
                results.append(f"   Exception: {str(e)}")
                results.append("")
                
        result_text = f"{'='*50}\n"
        result_text += f"📊 KẾT QUẢ XỬ LÝ\n"
        result_text += f"{'='*50}\n\n"
        result_text += f"✅ Thành công: {success}\n"
        result_text += f"❌ Thất bại: {failed}\n"
        result_text += f"📦 Tổng cộng: {len(projects_list)}\n\n"
        result_text += f"{'='*50}\n\n"
        result_text += "\n".join(results)
        
        # Add config summary
        result_text += f"\n{'='*50}\n"
        result_text += f"⚙️  CẤU HÌNH ĐÃ ÁP DỤNG ({self.project_type}):\n"
        result_text += f"{'='*50}\n"
        result_text += f"🔊 Audio Volume: {self.current_config['audio_volume_db']} dB\n"
        
        if self.project_type == "Elena":
            result_text += f"✨ Mix Transition: Yes (1.5s)\n"
            result_text += f"📄 Subtitle Style: Yes (Reddit Style)\n"
        
        if self.project_type == "Reddit Anh":
            result_text += f"🎲 Video Randomization: {'Yes' if self.current_config['randomize_videos'] else 'No'}\n"
            result_text += f"👤 Character Sync: {'Yes' if self.current_config['sync_character_timing'] else 'No'}\n"
            result_text += f"🎬 Video Processing: Duration sync with audio\n"
            result_text += f"📄 Subtitle Style: Yes\n"
        
        self.update_info(result_text)
        
        if failed == 0:
            messagebox.showinfo("Hoàn thành", 
                              f"Đã xử lý thành công tất cả {success} projects!")
        else:
            messagebox.showwarning("Hoàn thành với lỗi", 
                                 f"Thành công: {success}\nThất bại: {failed}\n\nXem chi tiết trong Info.")
        
    def _apply_style_to_content_json(self, content_str):
        """Apply styles to embedded JSON string in content/base_content"""
        try:
            obj = json.loads(content_str)
        except Exception:
            return content_str  # không phải JSON, bỏ qua
        
        styles = obj.get("styles", [])
        for st in styles:
            # Font size & Bold
            st["size"] = int(self.current_config['font_size'])
            st["bold"] = bool(self.current_config['bold'])
            
            # Màu chữ (fill) = trắng preset
            if "fill" not in st:
                st["fill"] = {"content": {"render_type": "solid", "solid": {}}}
            if "content" not in st["fill"]:
                st["fill"]["content"] = {"render_type": "solid", "solid": {}}
            if "solid" not in st["fill"]["content"]:
                st["fill"]["content"]["solid"] = {}
            st["fill"]["content"]["solid"]["color"] = [1.0, 1.0, 1.0]
            
            # Stroke = đen preset (màu 0..1)
            if "strokes" not in st or not st["strokes"]:
                st["strokes"] = [{"content": {"render_type": "solid", "solid": {}}}]
            for sk in st["strokes"]:
                solid = sk.setdefault("content", {}).setdefault("solid", {})
                solid["color"] = [0.0, 0.0, 0.0]
                sk["width"] = float(self.current_config['border_width'])
            
            # Tắt underline/italic
            st["underline"] = False
            st["italic_degree"] = 0
        
        return json.dumps(obj, ensure_ascii=False)
    
    # ===== NEW CODE: Refactored function for subtitle processing =====
    def _process_subtitle_styles_and_text(self, materials):
        """
        Xử lý văn bản và style của subtitle.
        Hàm này được gọi bởi cả project Elena và Reddit Anh.
        """
        subtitle_fixed_count = 0
        text_materials = materials.get('texts', [])
        
        for text_mat in text_materials:
            # Fix recognize_text (nếu có)
            if 'recognize_text' in text_mat and text_mat['recognize_text']:
                original_text = text_mat['recognize_text']
                fixed_text = self.fix_subtitle_text(original_text)
                if original_text != fixed_text:
                    text_mat['recognize_text'] = fixed_text
                    subtitle_fixed_count += 1
            
            # Fix content JSON (text + style)
            if 'content' in text_mat and text_mat['content']:
                try:
                    content_obj = json.loads(text_mat['content'])
                    
                    # Fix text
                    if 'text' in content_obj:
                        content_obj['text'] = self.fix_subtitle_text(content_obj['text'])
                    
                    # Apply style
                    if 'styles' in content_obj and len(content_obj['styles']) > 0:
                        for style in content_obj['styles']:
                            style['bold'] = self.current_config['bold']
                            style['size'] = self.current_config['font_size']
                            style['fill'] = {"content": {"render_type": "solid", "solid": {"color": [1, 1, 1]}}}
                            style['strokes'] = [{"content": {"render_type": "solid", "solid": {"color": [0, 0, 0]}}, "width": self.current_config['border_width']}]
                            if 'shadow' in style: del style['shadow']
                    
                    text_mat['content'] = json.dumps(content_obj, ensure_ascii=False)
                except:
                    pass
            
            # Apply material-level attributes
            text_mat['text_size'] = self.current_config['text_size']
            text_mat['line_spacing'] = self.current_config['line_spacing']
            text_mat['letter_spacing'] = self.current_config['letter_spacing']
            text_mat['alignment'] = self.current_config['alignment']
            
        return subtitle_fixed_count
    
    def _adjust_reddit_subtitle_positions(self, tracks):
        """
        Điều chỉnh vị trí subtitle cho Reddit project.
        
        Logic:
        1. Quét tất cả text segments trong dự án
        2. Nhóm subtitle theo vị trí y (transform.y)
        3. Tìm nhóm có nhiều subtitle nhất
        4. Chỉnh vị trí y của nhóm đó về -0.6296296296296297
        
        Returns:
            int: Số lượng subtitle đã điều chỉnh
        """
        # Thu thập tất cả text segments và vị trí y của chúng
        subtitle_positions = []  # List of (segment, y_position)
        
        for track in tracks:
            if track.get('type') == 'text':
                for segment in track.get('segments', []):
                    # Lấy vị trí y từ clip.transform.y
                    clip = segment.get('clip', {})
                    transform = clip.get('transform', {})
                    y_pos = transform.get('y', None)
                    
                    if y_pos is not None:
                        subtitle_positions.append({
                            'segment': segment,
                            'y': y_pos
                        })
        
        if not subtitle_positions:
            print("⚠️ Không tìm thấy subtitle nào có vị trí y")
            return 0
        
        # Nhóm subtitle theo vị trí y (với tolerance 0.01 để coi các vị trí gần nhau là giống nhau)
        tolerance = 0.01
        groups = []
        
        for item in subtitle_positions:
            y_pos = item['y']
            
            # Tìm nhóm phù hợp
            found_group = False
            for group in groups:
                # Lấy y trung bình của nhóm
                avg_y = sum(g['y'] for g in group) / len(group)
                if abs(y_pos - avg_y) <= tolerance:
                    group.append(item)
                    found_group = True
                    break
            
            # Nếu không tìm thấy nhóm phù hợp, tạo nhóm mới
            if not found_group:
                groups.append([item])
        
        # Tìm nhóm lớn nhất
        if not groups:
            return 0
        
        largest_group = max(groups, key=len)
        largest_group_size = len(largest_group)
        
        # Lấy vị trí y trung bình của nhóm lớn nhất
        avg_y = sum(item['y'] for item in largest_group) / len(largest_group)
        
        print(f"📊 Phân tích subtitle positions:")
        print(f"   Tổng số subtitle: {len(subtitle_positions)}")
        print(f"   Số nhóm vị trí: {len(groups)}")
        for i, group in enumerate(groups):
            group_avg_y = sum(item['y'] for item in group) / len(group)
            print(f"   - Nhóm {i+1}: {len(group)} subtitle (y ≈ {group_avg_y:.4f})")
        print(f"   → Nhóm lớn nhất: {largest_group_size} subtitle (y ≈ {avg_y:.4f})")
        print(f"   → Sẽ điều chỉnh về y = -0.6296296296296297")
        
        # Điều chỉnh vị trí y cho nhóm lớn nhất
        target_y = -0.6296296296296297
        adjusted_count = 0
        
        for item in largest_group:
            segment = item['segment']
            if 'clip' not in segment:
                segment['clip'] = {}
            if 'transform' not in segment['clip']:
                segment['clip']['transform'] = {}
            
            segment['clip']['transform']['y'] = target_y
            adjusted_count += 1
        
        print(f"✅ Đã điều chỉnh {adjusted_count} subtitle về vị trí y = {target_y}")
        return adjusted_count

    def modify_project(self, project_path):
        draft_content_path = os.path.join(project_path, "draft_content.json")
        draft_meta_path = os.path.join(project_path, "draft_meta_info.json")
        
        with open(draft_content_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        with open(draft_meta_path, 'r', encoding='utf-8') as f:
            meta = json.load(f)
            
        total_duration = data.get('duration', 0)
        tracks = data.get('tracks', [])
        materials = data.get('materials', {})
        
        # Initialize counters
        subtitle_fixed_count = 0
        transitions_added = 0
        adjusted_positions_count = 0
        
        # Tìm tất cả video tracks và audio track
        video_tracks = []
        audio_track = None
        
        for track in tracks:
            if track.get('type') == 'video':
                video_tracks.append(track)
            elif track.get('type') == 'audio':
                audio_track = track
                
        if not video_tracks:
            return {"success": False, "error": "Không tìm thấy video track"}
        
        # === STEP 1: CALCULATE AUDIO DURATION FIRST ===
        old_volume = 1.0
        old_volume_db = 0.0
        new_volume_db = self.current_config['audio_volume_db']
        audio_duration = 0
        
        if audio_track:
            audio_segments = audio_track.get('segments', [])
            for segment in audio_segments:
                old_volume = segment.get('volume', 1.0)
                old_volume_db = 20 * math.log10(old_volume) if old_volume > 0 else -100
                
                new_volume = math.pow(10, new_volume_db / 20)
                segment['volume'] = new_volume
                segment['last_nonzero_volume'] = new_volume
                
                target_range = segment.get('target_timerange', {})
                seg_start = target_range.get('start', 0)
                seg_duration = target_range.get('duration', 0)
                seg_end = seg_start + seg_duration
                if seg_end > audio_duration:
                    audio_duration = seg_end
        
        # === STEP 2: XỬ LÝ TẤT CẢ VIDEO TRACKS ===
        total_videos_processed = 0
        num_videos = 0
        duration_per_video = 0
        
        for video_track in video_tracks:
            video_segments = video_track.get('segments', [])
            track_video_count = len(video_segments)
            if track_video_count == 0: continue
            
            total_videos_processed += track_video_count
            if num_videos == 0: num_videos = track_video_count
            
            if self.current_config['randomize_videos']:
                random.shuffle(video_segments)
                video_track['segments'] = video_segments
            
            if audio_duration > 0:
                duration_per_video = audio_duration // track_video_count
                remainder = audio_duration % track_video_count
            else:
                duration_per_video, remainder = 0, 0
            
            current_start = 0
            for i, segment in enumerate(video_segments):
                extra = 1 if i < remainder else 0
                duration = duration_per_video + extra
                
                segment.setdefault('target_timerange', {})['start'] = current_start
                segment.setdefault('target_timerange', {})['duration'] = duration
                segment.setdefault('source_timerange', {})['start'] = 0
                segment.setdefault('source_timerange', {})['duration'] = duration
                
                current_start += duration
            
            video_track['segments'] = video_segments
        
        if total_videos_processed == 0:
            return {"success": False, "error": "Không tìm thấy video nào"}
        
        # === PROJECT-SPECIFIC MODIFICATIONS ===

        # --- ELENA PROJECT ---
        if self.project_type == "Elena":
            # 1. ADD MIX TRANSITION
            if 'transitions' not in materials: materials['transitions'] = []

            for video_track in video_tracks:
                segments = video_track.get('segments', [])
                for i, segment in enumerate(segments):
                    # Add transition to all clips except the last one
                    if i < len(segments) - 1:
                        transition_id = str(uuid.uuid4()).upper()
                        
                        new_transition = {
                            "duration": 1500000,  # 1.5 seconds in microseconds
                            "effect_id": "6724845717472416269",
                            "id": transition_id,
                            "is_overlap": True,
                            "name": "Mix",
                            "resource_id": "6724845717472416269",
                            "source_platform": 1,
                            "type": "transition"
                        }
                        
                        materials['transitions'].append(new_transition)
                        
                        # Add ref to segment
                        if 'extra_material_refs' not in segment:
                            segment['extra_material_refs'] = []
                        segment['extra_material_refs'].append(transition_id)
                        
                        transitions_added += 1

            # 2. APPLY SUBTITLE STYLE
            subtitle_fixed_count = self._process_subtitle_styles_and_text(materials)

        # --- REDDIT ANH PROJECT ---
        elif self.project_type == "Reddit Anh":
            # 1. APPLY SUBTITLE STYLE
            subtitle_fixed_count = self._process_subtitle_styles_and_text(materials)
            
            # 2. ADJUST SUBTITLE POSITIONS (tự động tìm nhóm subtitle nhiều nhất và đổi vị trí)
            adjusted_positions_count = self._adjust_reddit_subtitle_positions(tracks)

        # === SYNC TEXT/EFFECTS/STICKERS (Common logic) ===
        synced_text_count = 0
        synced_effects_count = 0
        synced_stickers_count = 0
        if audio_duration > 0:
            # Sync Character Text
            for track in tracks:
                if track.get('type') == 'text' and len(track.get('segments', [])) == 1:
                    segment = track['segments'][0]
                    segment.setdefault('target_timerange', {})['start'] = 0
                    segment.setdefault('target_timerange', {})['duration'] = audio_duration
                    synced_text_count += 1
            
            # Sync "Bột vàng" effects
            bot_vang_effect_ids = [ve['id'] for ve in materials.get('video_effects', []) if 'Bột vàng' in ve.get('name', '')]
            for track in tracks:
                if track.get('type') == 'effect':
                    for segment in track.get('segments', []):
                        if segment.get('material_id') in bot_vang_effect_ids:
                            segment.setdefault('target_timerange', {})['start'] = 0
                            segment.setdefault('target_timerange', {})['duration'] = audio_duration
                            synced_effects_count += 1

            # Sync ALL stickers
            for track in tracks:
                if track.get('type') == 'sticker':
                    for segment in track.get('segments', []):
                        segment.setdefault('target_timerange', {})['start'] = 0
                        segment.setdefault('target_timerange', {})['duration'] = audio_duration
                        synced_stickers_count += 1
        
        # === FINALIZE AND SAVE ===
        if audio_duration > 0: data['duration'] = audio_duration
            
        backup_path = draft_content_path + ".bak"
        if not os.path.exists(backup_path):
            with open(backup_path, 'w', encoding='utf-8') as f_bak:
                # Re-read original data for a clean backup
                with open(draft_content_path, 'r', encoding='utf-8') as f_orig:
                    original_data = json.load(f_orig)
                json.dump(original_data, f_bak, ensure_ascii=False, indent=4)
                
        with open(draft_content_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
            
        return {
            "success": True,
            "videos_count": num_videos,
            "duration_per_video_ms": duration_per_video,
            "old_volume_db": old_volume_db,
            "new_volume_db": new_volume_db,
            "videos_processed": total_videos_processed,
            "audio_duration": audio_duration,
            "synced_text": synced_text_count,
            "synced_effects": synced_effects_count,
            "synced_stickers": synced_stickers_count,
            "subtitle_fixed": subtitle_fixed_count,
            "transitions_added": transitions_added,
            "adjusted_positions": adjusted_positions_count,
            "project_type": self.project_type,
            "randomized": self.current_config['randomize_videos'],
            "character_synced": self.current_config['sync_character_timing']
        }

    # ===== AUTO EXPORT BATCH FUNCTIONS (No changes below this line) =====
    
    def find_capcut_paths(self):
        """Find CapCut installation and data paths"""
        username = os.getenv('USERNAME')
        possible_paths = [
            os.path.join(os.getenv('LOCALAPPDATA'), 'CapCut'),
            os.path.join(os.getenv('APPDATA'), 'CapCut'),
            os.path.join(os.getenv('USERPROFILE'), 'Documents', 'CapCut'),
            os.path.join(os.getenv('LOCALAPPDATA'), 'JianyingPro'),
            os.path.join(os.getenv('APPDATA'), 'JianyingPro')
        ]
        
        for base_path in possible_paths:
            if os.path.exists(base_path):
                draft_path = os.path.join(base_path, 'User Data', 'Projects', 'com.lveditor.draft')
                return {
                    'userDataPath': base_path,
                    'projectsPath': os.path.join(base_path, 'User Data', 'Projects'),
                    'draftPath': draft_path
                }
        
        return None
    
    def find_capcut_executable(self):
        """Find CapCut executable"""
        possible_exes = [
            r"C:\Program Files\CapCut\CapCut.exe",
            r"C:\Program Files (x86)\CapCut\CapCut.exe",
            os.path.join(os.getenv('LOCALAPPDATA'), 'CapCut', 'Apps', 'CapCut.exe'),
            os.path.join(os.getenv('LOCALAPPDATA'), 'Microsoft', 'WindowsApps', 
                        'ByteDance.CapCut_8wekyb3d8bbwe', 'CapCut.exe')
        ]
        
        for exe_path in possible_exes:
            if os.path.exists(exe_path):
                return exe_path
        
        return None
    
    def get_capcut_export_path(self):
        """Get CapCut export path from Windows Registry"""
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, 
                               r"SOFTWARE\Bytedance\CapCut\Modules\Export")
            export_path, _ = winreg.QueryValueEx(key, "ExportPath")
            winreg.CloseKey(key)
            return export_path
        except:
            # Default fallback
            username = os.getenv('USERNAME')
            return os.path.join(f"C:\\Users\\{username}\\AppData\\Local\\CapCut\\Videos")
    
    def update_project_modified_time(self, project_id):
        """Update project modified time to bring it to top of list"""
        try:
            capcut_paths = self.find_capcut_paths()
            if not capcut_paths:
                return False
            
            root_meta_path = os.path.join(capcut_paths['draftPath'], 'root_meta_info.json')
            if not os.path.exists(root_meta_path):
                return False
            
            with open(root_meta_path, 'r', encoding='utf-8') as f:
                root_meta = json.load(f)
            
            if 'all_draft_store' not in root_meta:
                return False
            
            # Find project by ID or folder name
            project_index = -1
            for i, draft in enumerate(root_meta['all_draft_store']):
                if draft.get('draft_id') == project_id:
                    project_index = i
                    break
                folder_name = os.path.basename(draft.get('draft_fold_path', ''))
                if folder_name == project_id:
                    project_index = i
                    break
            
            if project_index == -1:
                return False
            
            # Update modified time to now (in microseconds)
            new_time = int(time.time() * 1000 * 1000)
            root_meta['all_draft_store'][project_index]['tm_draft_modified'] = new_time
            
            # Save
            with open(root_meta_path, 'w', encoding='utf-8') as f:
                json.dump(root_meta, f, ensure_ascii=False, indent=4)
            
            return True
        except Exception as e:
            print(f"Error updating project time: {e}")
            return False
    
    def check_export_status(self, project_name):
        """Check if project has been exported"""
        try:
            export_path = self.get_capcut_export_path()
            
            if not os.path.exists(export_path):
                return {'status': 'not_started', 'message': 'Export folder not found'}
            
            files = os.listdir(export_path)
            
            # Look for exported video file matching project name
            for file in files:
                name_part = os.path.splitext(file)[0]
                ext = os.path.splitext(file)[1].lower()
                
                if name_part == project_name and ext in ['.mp4', '.mov']:
                    file_path = os.path.join(export_path, file)
                    file_stat = os.stat(file_path)
                    return {
                        'status': 'done',
                        'message': 'Export completed',
                        'filePath': file_path,
                        'fileSize': file_stat.st_size,
                        'modifiedTime': file_stat.st_mtime
                    }
            
            return {'status': 'exporting', 'message': 'No export file yet...'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}
    
    def kill_capcut_process(self):
        """Kill CapCut process if running"""
        try:
            subprocess.run(['taskkill', '/F', '/IM', 'CapCut.exe'], 
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(1)
        except:
            pass
    
    def find_projects_text_position(self):
        """Tìm vị trí chữ 'Projects' bằng Template Matching
        
        Strategy:
        1. Load template ảnh Projects.png
        2. Chụp màn hình
        3. Dùng cv2.matchTemplate() để tìm
        4. Trả về vị trí khớp nhất
        
        Returns:
            dict: {'x': int, 'y': int, 'width': int, 'height': int} hoặc None
        """
        try:
            # Load template image
            template_path = os.path.join(os.path.dirname(__file__), 'Projects.png')
            
            if not os.path.exists(template_path):
                print(f"❌ Template not found: {template_path}")
                return None
            
            print(f"📂 Loading template: {template_path}")
            template = cv2.imread(template_path)
            
            if template is None:
                print("❌ Failed to load template image!")
                return None
            
            # Get template dimensions
            template_h, template_w = template.shape[:2]
            print(f"📐 Template size: {template_w}x{template_h}")
            
            # Capture screenshot
            print("📸 Capturing screenshot...")
            screenshot = ImageGrab.grab()
            screenshot_np = np.array(screenshot)
            screenshot_bgr = cv2.cvtColor(screenshot_np, cv2.COLOR_RGB2BGR)
            
            # Template matching
            print("🔍 Performing template matching...")
            result = cv2.matchTemplate(screenshot_bgr, template, cv2.TM_CCOEFF_NORMED)
            
            # Find best match
            min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)
            
            # Confidence threshold
            if max_val < 0.6:
                print(f"❌ Low confidence match: {max_val:.2f}")
                return None
            
            # Get position
            top_left = max_loc
            x, y = top_left
            
            projects_text = {
                'x': x,
                'y': y,
                'width': template_w,
                'height': template_h,
                'bottom': y + template_h,
                'confidence': max_val
            }
            
            print(f"✅ Found 'Projects' at: x={x}, y={y}")
            print(f"   📐 Size: {template_w}x{template_h}")
            print(f"   🎯 Confidence: {max_val:.2%}")
            
            return projects_text
            
        except Exception as e:
            print(f"❌ Error finding 'Projects' text: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def calculate_first_project_position(self):
        """Tính toán vị trí project đầu tiên dựa trên vị trí chữ 'Projects'
        
        Logic THEO BẠN:
        - Tìm chữ "Projects" bằng template matching
        - Xuống dưới theo trục Y thẳng đứng
        - Khoảng 30-40px là đến project đầu tiên
        - X = giữa template "Projects"
        
        Returns:
            tuple: (x, y) hoặc None
        """
        try:
            projects_text = self.find_projects_text_position()
            
            if not projects_text:
                print("⚠️ Could not find 'Projects' text, using fallback position")
                return None
            
            # TÍNH TOÁN VỊ TRÍ PROJECT ĐẦU TIÊN (THEO GỢI Ý CỦA BẠN):
            
            # X: Giữa chữ "Projects" (để click vào giữa thumbnail)
            click_x = projects_text['x'] + (projects_text['width'] // 2) + 60
            
            # Y: DƯỚI chữ "Projects" khoảng 30-40px (theo bạn nói)
            # Tôi chọn 35px (giữa 30-40)
            click_y = projects_text['bottom'] + 35
            
            print(f"🎯 Calculated first project position:")
            print(f"   'Projects' at: x={projects_text['x']}, y={projects_text['y']}")
            print(f"   'Projects' bottom: {projects_text['bottom']}")
            print(f"   → Click X: {projects_text['x']} + {projects_text['width']//2} + 60 = {click_x}")
            print(f"   → Click Y: {projects_text['bottom']} + 35 = {click_y}")
            print(f"   → Final position: ({click_x}, {click_y})")
            
            return (click_x, click_y)
            
        except Exception as e:
            print(f"❌ Error calculating position: {e}")
            return None
    
    # ===== WATCHDOG METHODS =====
    
    def start_watchdog(self, export_folder):
        """Bắt đầu theo dõi thư mục export để phát hiện file .mp4 mới"""
        if self.mp4_observer:
            self.stop_watchdog()
        
        # Reset preview file tracking
        self.preview_file = None
        self.preview_timestamp = None
        
        safe_print(f"⏳ Đang chờ file MP4 được export tới: {export_folder}")
        
        self.mp4_handler = MP4ExportHandler(self)
        self.mp4_observer = Observer()
        
        try:
            # Theo dõi thư mục export (recursive=False vì chỉ cần thư mục gốc)
            self.mp4_observer.schedule(self.mp4_handler, export_folder, recursive=False)
            self.mp4_observer.start()
            safe_print("✅ Watchdog started - waiting for MP4 file...")
        except Exception as e:
            safe_print(f"❌ Lỗi khi khởi động Watchdog: {e}")
    
    def stop_watchdog(self, wait=True):
        """Dừng theo dõi file
        
        Args:
            wait: Nếu True, đợi thread kết thúc (join). 
                  Nếu False, chỉ stop mà không join (dùng khi gọi từ chính watchdog thread)
        """
        if self.mp4_observer:
            self.mp4_observer.stop()
            if wait:
                self.mp4_observer.join()
            self.mp4_observer = None
            safe_print("🛑 Watchdog stopped")
    
    def get_audio_duration_from_project(self, project_path):
        """Lấy độ dài TIMELINE (thực tế) từ draft_content.json"""
        try:
            draft_content_path = os.path.join(project_path, "draft_content.json")
            with open(draft_content_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Tính timeline duration bằng cách tìm điểm kết thúc xa nhất
            tracks = data.get('tracks', [])
            max_end_time = 0
            
            for track in tracks:
                for segment in track.get('segments', []):
                    # Lấy start + duration = end time
                    target_timerange = segment.get('target_timerange', {})
                    start = target_timerange.get('start', 0)
                    duration = target_timerange.get('duration', 0)
                    end_time = start + duration
                    
                    if end_time > max_end_time:
                        max_end_time = end_time
            
            if max_end_time > 0:
                # Convert từ microseconds sang seconds
                timeline_duration_sec = max_end_time / 1_000_000
                print(f"📊 Độ dài timeline: {timeline_duration_sec:.2f}s")
                return timeline_duration_sec
            else:
                print("⚠️ Không tìm thấy segments trong project!")
                return None
        except Exception as e:
            print(f"❌ Lỗi khi đọc timeline duration: {e}")
            return None
    
    def get_video_duration(self, video_path):
        """Lấy độ dài video từ file .mp4 (đợi cho đến khi file export xong)"""
        from moviepy.editor import VideoFileClip
        normalized_path = os.path.normpath(video_path)
        
        print(f"⏳ Đang đợi file export hoàn thành...")
        
        # Đợi vô thời hạn cho đến khi file hoàn thành
        stable_count = 0  # Đếm số lần size ổn định
        last_size = 0
        
        while True:
            try:
                # Kiểm tra file tồn tại
                if not os.path.exists(normalized_path):
                    print(f"⏳ File chưa tồn tại, đợi 3s...")
                    time.sleep(3)
                    continue
                
                # Kiểm tra file size
                current_size = os.path.getsize(normalized_path)
                
                # Nếu size thay đổi → reset counter
                if current_size != last_size:
                    if current_size > 0:  # Chỉ log khi có data
                        print(f"⏳ File đang tăng: {current_size/1024/1024:.1f} MB...")
                    last_size = current_size
                    stable_count = 0
                    time.sleep(3)
                    continue
                
                # Size không đổi → tăng counter
                stable_count += 1
                
                # Cần ổn định 3 lần liên tiếp (9s) trước khi đọc
                if stable_count < 3:
                    time.sleep(3)
                    continue
                
                # Size đã ổn định, thử đọc video
                print(f"✅ File ổn định ({current_size/1024/1024:.1f} MB), đọc video...")
                clip = VideoFileClip(normalized_path)
                duration = clip.duration
                clip.close()
                print(f"🎬 Độ dài video: {duration:.2f}s")
                return duration
                
            except Exception as e:
                # Nếu lỗi đọc, reset và thử lại
                print(f"⚠️ Chưa đọc được ({e}), đợi thêm...")
                stable_count = 0
                time.sleep(3)
    
    def verify_exported_video(self, video_path):
        """Verify xem video vừa export có phải của project đang export không"""
        if not self.current_exporting_project or not self.expected_video_duration:
            print("⚠️ Không có thông tin project đang export!")
            return
        
        print(f"\n🔍 VERIFY VIDEO: {os.path.basename(video_path)}")
        
        # Lấy độ dài video (có retry bên trong)
        video_duration = self.get_video_duration(video_path)
        if not video_duration:
            return
        
        # So sánh với độ dài mong đợi (tolerance ±2s)
        tolerance = 2.0
        duration_diff = abs(video_duration - self.expected_video_duration)
        
        print(f"📊 So sánh:")
        print(f"   Expected: {self.expected_video_duration:.2f}s")
        print(f"   Actual:   {video_duration:.2f}s")
        print(f"   Diff:     {duration_diff:.2f}s")
        
        if duration_diff <= tolerance:
            safe_print(f"\n{'='*60}")
            safe_print(f"✅ EXPORT THÀNH CÔNG!")
            safe_print(f"📁 Project: {self.current_exporting_project}")
            safe_print(f"📹 File MP4 đã lưu tại:")
            safe_print(f"   {video_path}")
            safe_print(f"⏱️  Duration: {video_duration:.2f}s (Expected: {self.expected_video_duration:.2f}s)")
            safe_print(f"{'='*60}\n")
            
            # Cập nhật status
            project_name = self.current_exporting_project
            if project_name in self.project_status:
                self.update_project_status(project_name, 'rendered')
            
            # Dừng watchdog (KHÔNG join vì đang trong watchdog thread)
            self.stop_watchdog(wait=False)
            
            # Signal export completed
            self.export_completed_event.set()
            
            # Reset state
            self.current_exporting_project = None
            self.expected_video_duration = None
        else:
            safe_print(f"⚠️ Video KHÔNG KHỚP! (có thể là video khác), tiếp tục chờ...")
    
    def find_image_on_screen(self, template_name, confidence=0.7):
        """Tìm ảnh trên màn hình bằng template matching
        
        Args:
            template_name: Tên file ảnh (vd: "Export.png")
            confidence: Ngưỡng confidence (0.0-1.0)
        
        Returns:
            dict: {'x', 'y', 'width', 'height', 'center_x', 'center_y', 'confidence'} hoặc None
        """
        try:
            # Load template
            template_path = os.path.join(os.path.dirname(__file__), template_name)
            
            if not os.path.exists(template_path):
                print(f"❌ Template not found: {template_path}")
                return None
            
            template = cv2.imread(template_path)
            if template is None:
                print(f"❌ Failed to load: {template_name}")
                return None
            
            template_h, template_w = template.shape[:2]
            
            # Capture screenshot
            screenshot = ImageGrab.grab()
            screenshot_np = np.array(screenshot)
            screenshot_bgr = cv2.cvtColor(screenshot_np, cv2.COLOR_RGB2BGR)
            
            # Template matching
            result = cv2.matchTemplate(screenshot_bgr, template, cv2.TM_CCOEFF_NORMED)
            min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)
            
            if max_val < confidence:
                return None
            
            x, y = max_loc
            center_x = x + template_w // 2
            center_y = y + template_h // 2
            
            return {
                'x': x,
                'y': y,
                'width': template_w,
                'height': template_h,
                'center_x': center_x,
                'center_y': center_y,
                'confidence': max_val
            }
            
        except Exception as e:
            print(f"❌ Error finding {template_name}: {e}")
            return None
    
    def find_all_images_on_screen(self, template_name, confidence=0.7, threshold=0.5):
        """Tìm TẤT CẢ các vị trí của ảnh trên màn hình
        
        Args:
            template_name: Tên file ảnh
            confidence: Ngưỡng confidence tối thiểu
            threshold: Khoảng cách tối thiểu giữa các match (để loại duplicate)
        
        Returns:
            list: Danh sách các dict, mỗi dict chứa thông tin vị trí
        """
        try:
            template_path = os.path.join(os.path.dirname(__file__), template_name)
            if not os.path.exists(template_path):
                return []
            
            template = cv2.imread(template_path)
            if template is None:
                return []
            
            template_h, template_w = template.shape[:2]
            
            # Capture screenshot
            screenshot = ImageGrab.grab()
            screenshot_np = np.array(screenshot)
            screenshot_bgr = cv2.cvtColor(screenshot_np, cv2.COLOR_RGB2BGR)
            
            # Template matching
            result = cv2.matchTemplate(screenshot_bgr, template, cv2.TM_CCOEFF_NORMED)
            
            # Tìm tất cả vị trí có confidence >= threshold
            locations = np.where(result >= confidence)
            matches = []
            
            for pt in zip(*locations[::-1]):  # (x, y)
                x, y = pt
                conf = result[y, x]
                
                # Kiểm tra xem có bị duplicate không (quá gần match khác)
                is_duplicate = False
                for existing in matches:
                    if abs(x - existing['x']) < threshold * template_w and \
                       abs(y - existing['y']) < threshold * template_h:
                        # Nếu match mới có confidence cao hơn → thay thế
                        if conf > existing['confidence']:
                            matches.remove(existing)
                            break
                        else:
                            is_duplicate = True
                            break
                
                if not is_duplicate:
                    matches.append({
                        'x': x,
                        'y': y,
                        'width': template_w,
                        'height': template_h,
                        'center_x': x + template_w // 2,
                        'center_y': y + template_h // 2,
                        'confidence': float(conf)
                    })
            
            # Sort theo confidence (cao nhất lên đầu)
            matches.sort(key=lambda m: m['confidence'], reverse=True)
            return matches
            
        except Exception as e:
            print(f"❌ Error finding all {template_name}: {e}")
            return []
    
    def wait_for_export_dialog(self, max_attempts=10):
        """Đợi Export dialog mở bằng cách:
        1. Bấm Ctrl+E
        2. Đợi 1-2 giây
        3. Check xem có Export.png không
        4. Nếu không → lặp lại
        
        Returns:
            bool: True nếu Export dialog mở thành công
        """
        for attempt in range(max_attempts):
            print(f"🔄 Attempt {attempt + 1}/{max_attempts}: Opening Export dialog...")
            
            # Bấm Ctrl+E
            pyautogui.hotkey('ctrl', 'e')
            time.sleep(1.5)  # Đợi 1-2 giây
            
            # Check xem có Export.png không
            result = self.find_image_on_screen('Export.png', confidence=0.7)
            
            if result:
                print(f"✅ Export dialog opened! (Confidence: {result['confidence']:.2%})")
                return True
            else:
                print(f"⚠️ Export dialog not found, retrying...")
        
        print(f"❌ Failed to open Export dialog after {max_attempts} attempts")
        return False
    
    def wait_for_project_load(self, project_path, timeout=240):
        """Wait for project to load by monitoring folder changes"""
        try:
            initial_mtime = os.path.getmtime(project_path)
            start_time = time.time()
            
            while time.time() - start_time < timeout:
                time.sleep(1)
                current_mtime = os.path.getmtime(project_path)
                
                if current_mtime != initial_mtime:
                    # Project loaded
                    time.sleep(3)  # Extra wait for UI to stabilize
                    return True
            
            # Timeout
            return False
        except:
            return False
    
    def perform_auto_export(self, project_path):
        """Perform auto click and keyboard actions to export project
        
        WORKFLOW MỚI (v3.0 - CỰC KỲ ĐƠN GIẢN):
        1. Click vào project đầu tiên
        2. Đợi 2-3 giây (project load)
        3. Ctrl+E → Đợi + Verify Export dialog đã mở
        4. Enter (bắt đầu render ngay với settings mặc định)
        """
        try:
            # Wait for CapCut to fully load
            time.sleep(2)
            
            # STEP 1: 🎯 TÌM VÀ CLICK VÀO PROJECT ĐẦU TIÊN
            print("🔍 Step 1: Finding first project position...")
            position = self.calculate_first_project_position()
            
            if position:
                click_x, click_y = position
                print(f"✅ Using auto-detected position: ({click_x}, {click_y})")
            else:
                # Fallback position
                click_x = 295
                click_y = 585
                print(f"⚠️ Using fallback position: ({click_x}, {click_y})")
            
            # Save current mouse position
            original_pos = pyautogui.position()
            
            # Click on project
            print(f"🖱️ Clicking project at ({click_x}, {click_y})...")
            pyautogui.moveTo(click_x, click_y, duration=0.3)
            time.sleep(0.2)
            pyautogui.click()
            
            # STEP 2: ⏳ ĐỢI PROJECT LOAD (2-3 giây)
            print("⏳ Step 2: Waiting for project to load (2-3 seconds)...")
            time.sleep(2.5)
            
            # STEP 3: 📂 MỞ EXPORT DIALOG (Ctrl+E + Verify)
            print("📂 Step 3: Opening Export dialog (Ctrl+E)...")
            if not self.wait_for_export_dialog(max_attempts=10):
                print("❌ Failed to open Export dialog!")
                return {'success': False, 'error': 'Cannot open Export dialog'}
            
            print("✅ Export dialog đã mở!")
            
            # ===== PREPARE WATCHDOG DATA =====
            # Lấy độ dài audio từ project
            audio_duration = self.get_audio_duration_from_project(project_path)
            if audio_duration:
                self.expected_video_duration = audio_duration
                self.current_exporting_project = os.path.basename(project_path)
                print(f"📊 Expected video duration: {audio_duration:.2f}s for project: {self.current_exporting_project}")
                
                # Clear event trước khi export
                self.export_completed_event.clear()
            else:
                print("⚠️ Không lấy được audio duration, bỏ qua auto-verify!")
            
            # STEP 4: ✅ ENTER (Bắt đầu render ngay)
            print("✅ Step 4: Pressing Enter to start rendering...")
            pyautogui.press('enter')
            
            # ===== START WATCHDOG SAU KHI BẤM ENTER =====
            if audio_duration:
                # Lấy export folder từ CapCut Registry settings
                export_folder = self.get_capcut_export_path()
                
                # Tạo folder nếu chưa tồn tại
                os.makedirs(export_folder, exist_ok=True)
                
                # Khởi động watchdog
                self.start_watchdog(export_folder)
                
                # ĐỢI CHO ĐẾN KHI EXPORT XONG (timeout 3600s = 1 tiếng)
                print("⏳ Đợi export hoàn thành...")
                completed = self.export_completed_event.wait(timeout=3600)
                
                if completed:
                    print("✅ Export đã hoàn thành!")
                else:
                    print("❌ Export timeout sau 1 tiếng!")
                    self.stop_watchdog()
                    return {'success': False, 'error': 'Export timeout after 1 hour'}
            else:
                safe_print("⚠️ Watchdog không được khởi động (không có audio duration)")
            
            # Restore mouse position
            pyautogui.moveTo(original_pos.x, original_pos.y)
            
            print("🎉 Export workflow completed!")
            return {
                'success': True, 
                'message': 'Export completed successfully'
            }
            
        except Exception as e:
            print(f"❌ Error in perform_auto_export: {e}")
            import traceback
            traceback.print_exc()
            return {'success': False, 'error': str(e)}
    
    def monitor_export_progress(self, project_name, callback, timeout=900):
        """Monitor export progress"""
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            status = self.check_export_status(project_name)
            callback(status)
            
            if status['status'] in ['done', 'error']:
                return status
            
            time.sleep(3)
        
        return {'status': 'timeout', 'message': 'Export timeout after 15 minutes'}
    
    def batch_export_worker(self, selected_projects):
        """Worker thread for batch export"""
        self.is_exporting = True
        
        capcut_paths = self.find_capcut_paths()
        capcut_exe = self.find_capcut_executable()
        
        if not capcut_paths or not capcut_exe:
            self.update_info("❌ Cannot find CapCut installation!")
            self.is_exporting = False
            self.export_btn.configure(state="normal", text="AUTO EXPORT BATCH (SELECTED PROJECTS)")
            return
        
        total = len(selected_projects)
        completed = 0
        
        try:
            for i, project_name in enumerate(selected_projects):
                if not self.is_exporting:
                    break  # User cancelled
                
                self.update_info(f"📦 [{i+1}/{total}] Processing: {project_name}\n\n⏳ Updating project time...")
                
                # Update project modified time to bring to top
                self.update_project_modified_time(project_name)
                
                # Kill existing CapCut instance
                self.update_info(f"📦 [{i+1}/{total}] Processing: {project_name}\n\n🔪 Closing CapCut...")
                self.kill_capcut_process()
                time.sleep(2)
                
                # Launch CapCut
                self.update_info(f"📦 [{i+1}/{total}] Processing: {project_name}\n\n🚀 Opening CapCut...")
                subprocess.Popen([capcut_exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                time.sleep(4)
                
                # Perform auto export
                project_path = os.path.join(self.projects_path, project_name)
                self.update_info(f"📦 [{i+1}/{total}] Processing: {project_name}\n\n🖱️ Clicking project...")
                
                result = self.perform_auto_export(project_path)
                
                if result['success']:
                    # Update status: RENDERING
                    self.update_project_status(project_name, 'rendering')
                    
                    self.update_info(f"📦 [{i+1}/{total}] Processing: {project_name}\n\n⏳ Waiting for export...")
                    
                    # Monitor export
                    def update_status(status):
                        msg = status.get('message', 'Exporting...')
                        self.update_info(f"📦 [{i+1}/{total}] Processing: {project_name}\n\n📤 {msg}")
                    
                    final_status = self.monitor_export_progress(project_name, update_status)
                    
                    if final_status['status'] == 'done':
                        completed += 1
                        # Update status: RENDERED
                        self.update_project_status(project_name, 'rendered')
                        self.update_info(f"📦 [{i+1}/{total}] ✅ COMPLETED: {project_name}\n\nProgress: {completed}/{total}")
                    else:
                        # Update status: ERROR
                        self.update_project_status(project_name, 'error')
                        self.update_info(f"📦 [{i+1}/{total}] ❌ FAILED: {project_name}\n\n{final_status['message']}")
                else:
                    # Update status: ERROR
                    self.update_project_status(project_name, 'error')
                    self.update_info(f"📦 [{i+1}/{total}] ❌ ERROR: {project_name}\n\n{result.get('error', 'Unknown error')}")
                
                # Prepare next project
                if i < total - 1:
                    next_project = selected_projects[i + 1]
                    self.update_project_modified_time(next_project)
                
                time.sleep(3)
            
            # Clean up
            self.kill_capcut_process()
            
            # Final summary
            summary = f"""
{'='*60}
📊 BATCH EXPORT COMPLETED
{'='*60}

✅ Completed: {completed}
❌ Failed: {total - completed}
📦 Total: {total}

{'='*60}
"""
            self.update_info(summary)
            
            messagebox.showinfo("Hoàn thành", 
                              f"Batch export completed!\n\nCompleted: {completed}/{total}")
        
        except Exception as e:
            error_msg = str(e).encode('utf-8', errors='replace').decode('utf-8')
            self.update_info(f"Batch export error:\n{error_msg}")
            messagebox.showerror("Lỗi", f"Batch export error:\n{error_msg}")
        
        finally:
            self.is_exporting = False
            self.export_btn.configure(state="normal", text="AUTO EXPORT BATCH (SELECTED PROJECTS)")
    
    def start_batch_export(self):
        """Start batch export for selected projects"""
        if self.is_exporting:
            # Cancel
            self.is_exporting = False
            self.export_btn.configure(text="Cancelling...")
            return
        
        # Get selected projects
        selected = [self.projects[i] for i, (cb, var) in enumerate(self.project_checkboxes) 
                   if var.get() == "on"]
        
        if not selected:
            messagebox.showwarning("Cảnh báo", "Please select projects to export!")
            return
        
        if not messagebox.askyesno("Xác nhận", 
                                   f"Start auto export for {len(selected)} selected projects?\n\n"
                                   f"WARNING: This will:\n"
                                   f"- Open and close CapCut automatically\n"
                                   f"- Click and export each project\n"
                                   f"- Take several minutes per project\n\n"
                                   f"Do NOT use your computer during this process!"):
            return
        
        # Update button
        self.export_btn.configure(state="normal", text="CANCEL EXPORT")
        
        # Start worker thread
        self.export_thread = Thread(target=self.batch_export_worker, args=(selected,), daemon=True)
        self.export_thread.start()

if __name__ == "__main__":
    app = CapCutManager()
    app.mainloop()