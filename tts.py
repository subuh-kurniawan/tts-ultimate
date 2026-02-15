import customtkinter as ctk
import requests
import json
import threading
import base64
import wave
import os
import tempfile
import subprocess
import platform
import time
import re
from datetime import datetime
from tkinter import messagebox, filedialog
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageTk
import io
import sys
import shutil

# --- KONFIGURASI TEMA MAC OS TAHOE ---
ctk.set_appearance_mode("light") 
ctk.set_default_color_theme("blue")

# Konstanta Palet Warna Premium (Apple Design System)
COLOR_BG = "#F5F5F7"         # Latar belakang utama (Light Gray)
COLOR_SIDEBAR = "#EBEBEB"    # Sidebar semi-transparan look
COLOR_CARD = "#FFFFFF"       # Kartu editor/hasil
COLOR_ACCENT = "#007AFF"     # Apple Blue
COLOR_TEXT_MAIN = "#1D1D1F"  # San Francisco Text Dark
COLOR_TEXT_SEC = "#86868B"   # Secondary Text
COLOR_DANGER = "#FF3B30"     # Apple Red
COLOR_SUCCESS = "#34C759"    # Apple Green
COLOR_BORDER = "#D2D2D7"     # Border halus

MODEL_NAME = "gemini-2.5-flash-preview-09-2025"

def get_resource_path(relative_path):
    """Mendapatkan path absolut untuk aset, mendukung mode dev dan bundle app PyInstaller."""
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    base_path = os.environ.get('RESOURCEPATH', os.path.abspath("."))
    return os.path.join(base_path, relative_path)

class GeminiTTSNative(ctk.CTk):
    def __init__(self):
        super().__init__()

        # --- PENGATURAN JENDELA UTAMA ---
        self.title("Gemini TTS Studio")
        self.geometry("1000x680")
        self.minsize(960, 600) 
        self.configure(fg_color=COLOR_BG)

        # Efisiensi koneksi
        self.http_session = requests.Session()

        # --- DATA & STATE ---
        self.api_keys = self.load_api_keys()
        self.current_key_index = 0 
        self.key_lock = threading.Lock()
        
        self.voices = [
            "Zephyr", "Puck", "Charon", "Kore", "Fenrir", "Leda", "Orus", "Aoede", 
            "Callirrhoe", "Autonoe", "Enceladus", "Iapetus", "Umbriel", "Algieba", 
            "Despina", "Erinome", "Algenib", "Rasalgethi", "Laomedeia", "Achernar", 
            "Alnilam", "Schedar", "Gacrux", "Pulcherrima", "Achird", "Zubenelgenubi", 
            "Vindemiatrix", "Sadachbia", "Sadaltager", "Sulafat"
        ]
        
        self.templates = [
            {"name": "Netral", "prompt": "Gaya bicara alami, stabil, dan jernih tanpa emosi berlebih."},
            {"name": "Guru Gaul (Gen-Z)", "prompt": "Sangat energetik, menggunakan intonasi santai, akrab, dan menggunakan penekanan pada kata-kata penting."},
            {"name": "Dosen Formal", "prompt": "Wibawa tinggi, tempo bicara teratur, artikulasi sangat jelas, dan memberikan kesan akademisi."},
            {"name": "Guru Lucu & Ceria", "prompt": "Penuh tawa di sela kalimat, nada bicara naik turun secara ekspresif, dan sangat menghibur."},
            {"name": "Storytelling Sejarah", "prompt": "Khidmat, dramatis, penuh penghayatan pada momen penting."},
            {"name": "Dialek Jawa Ngapak", "prompt": "Logat Banyumasan (Ngapak) yang sangat tegas, lugas, dan memiliki ritme vokal unik."},
            {"name": "Anak Jaksel (English Mix)", "prompt": "Gaya bicara anak muda Jakarta Selatan, mencampur bahasa Indonesia dengan istilah Inggris (code-switching)."},
            {"name": "Motivasi Membara", "prompt": "Penuh inspirasi, suara lantang, menggerakkan jiwa, dan sangat bersemangat."},
        ]

        self.selected_voice = "Kore"
        self.selected_style_name = "Netral"
        self.selected_style_prompt = self.templates[0]["prompt"]
        self.vocal_energy = "Normal" 
        self.speech_speed = "Normal" 
        self.processing_mode = "Autentik" 
        self.is_generating = False
        self.should_stop = False 
        self.generated_pcm_parts = {} 
        self.chunks_data = []
        self.sample_rate = 24000
        self.temp_files = [] 
        self.merged_audio_path = None
        self.audio_proc = None 

        # State untuk Modal
        self.api_modal = None
        self.dev_modal = None

        # --- ARSITEKTUR GRID (3 KOLOM MAC OS) ---
        self.grid_columnconfigure(0, weight=0) # Sidebar Kiri (Settings)
        self.grid_columnconfigure(1, weight=1) # Editor (Main)
        self.grid_columnconfigure(2, weight=0) # Sidebar Kanan (Session/Status)
        self.grid_rowconfigure(0, weight=1)

        # 1. Sidebar Kiri (Settings Suara)
        self.sidebar_left = ctk.CTkFrame(self, width=240, corner_radius=0, fg_color=COLOR_SIDEBAR, border_width=0)
        self.sidebar_left.grid(row=0, column=0, sticky="nsew")
        self.sidebar_left.grid_propagate(False)
        self.setup_sidebar_left()

        # 2. Main Container (Editor)
        self.main_container = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        self.main_container.grid(row=0, column=1, sticky="nsew", padx=15)
        self.main_container.grid_rowconfigure(1, weight=1) 
        self.main_container.grid_rowconfigure(4, weight=2) 
        self.main_container.grid_columnconfigure(0, weight=1)
        self.setup_main_ui()

        # 3. Sidebar Kanan (API & Operasional)
        self.sidebar_right = ctk.CTkFrame(self, width=260, corner_radius=0, fg_color=COLOR_SIDEBAR, border_width=0)
        self.sidebar_right.grid(row=0, column=2, sticky="nsew")
        self.sidebar_right.grid_propagate(False)
        self.setup_sidebar_right()

    def setup_sidebar_left(self):
        # Apple-style Header
        self.logo_label = ctk.CTkLabel(self.sidebar_left, text="Studio Narasi", font=ctk.CTkFont(family="Inter", size=18, weight="bold"), text_color=COLOR_TEXT_MAIN)
        self.logo_label.pack(pady=(35, 5), padx=20)
        ctk.CTkLabel(self.sidebar_left, text="Voice Engine v2.5", text_color=COLOR_ACCENT, font=ctk.CTkFont(size=10, weight="bold")).pack(pady=(0, 20))

        self.sb_scroll = ctk.CTkScrollableFrame(self.sidebar_left, fg_color="transparent", border_width=0)
        self.sb_scroll.pack(fill="both", expand=True, padx=10)

        # Karakter
        self.section_lbl(self.sb_scroll, "KARAKTER VOKAL").pack(padx=10, anchor="w", pady=(10, 5))
        self.voice_opt = ctk.CTkOptionMenu(self.sb_scroll, values=self.voices, command=self.change_voice, fg_color=COLOR_ACCENT, button_color=COLOR_ACCENT, corner_radius=10, height=32)
        self.voice_opt.set(self.selected_voice)
        self.voice_opt.pack(fill="x", padx=10, pady=5)

        # Gaya
        self.section_lbl(self.sb_scroll, "GAYA BICARA AI").pack(padx=10, anchor="w", pady=(15, 5))
        self.search_style_entry = ctk.CTkEntry(self.sb_scroll, placeholder_text="🔍 Cari gaya...", height=32, corner_radius=10, border_color=COLOR_BORDER)
        self.search_style_entry.pack(fill="x", padx=10, pady=(0, 5))
        self.search_style_entry.bind("<KeyRelease>", self.filter_styles)

        self.style_names = [t["name"] for t in self.templates]
        self.style_opt = ctk.CTkOptionMenu(self.sb_scroll, values=self.style_names, command=self.change_style, fg_color=COLOR_CARD, button_color="#D1D1D6", text_color=COLOR_TEXT_MAIN, corner_radius=10, height=32)
        self.style_opt.set("Netral")
        self.style_opt.pack(fill="x", padx=10, pady=5)

        # Tempo & Energi
        self.section_lbl(self.sb_scroll, "ARTIKULASI & POWER").pack(padx=10, anchor="w", pady=(15, 5))
        self.nrg_sw = ctk.CTkSegmentedButton(self.sb_scroll, values=["Bisik", "Normal", "Energi"], command=self.set_energy, selected_color=COLOR_ACCENT, unselected_color=COLOR_CARD, text_color=COLOR_TEXT_MAIN, corner_radius=10, height=30)
        self.nrg_sw.set("Normal")
        self.nrg_sw.pack(fill="x", padx=10, pady=5)

        self.speed_slider = ctk.CTkSlider(self.sb_scroll, from_=0, to=4, number_of_steps=4, command=self.update_speed_label, button_color=COLOR_ACCENT, progress_color=COLOR_ACCENT)
        self.speed_slider.set(2)
        self.speed_slider.pack(fill="x", padx=10, pady=(15, 2))
        self.speed_lbl = ctk.CTkLabel(self.sb_scroll, text="Tempo: Normal", font=ctk.CTkFont(size=10), text_color=COLOR_TEXT_SEC)
        self.speed_lbl.pack(pady=(0, 10))

        # Action Bottom Container
        bottom_f = ctk.CTkFrame(self.sidebar_left, fg_color="transparent")
        bottom_f.pack(side="bottom", fill="x", padx=15, pady=25)

        self.merge_btn_ref = self.side_btn(bottom_f, "GABUNGKAN SEMUA", self.merge_process, height=40, fg_color=COLOR_TEXT_MAIN, text_color="white", state="disabled")
        self.merge_btn_ref.pack(fill="x", pady=(0, 10))

        self.dev_btn = self.side_btn(bottom_f, "👤 Pengembang", self.show_developer_modal, height=32, fg_color="transparent", text_color=COLOR_TEXT_SEC, border_width=1, border_color=COLOR_BORDER)
        self.dev_btn.pack(fill="x")

    def setup_main_ui(self):
        # Status Header
        self.hdr = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.hdr.grid(row=0, column=0, sticky="ew", pady=(30, 0))
        
        self.status_lbl = ctk.CTkLabel(self.hdr, text=f"Konfigurasi: {self.processing_mode} • {self.selected_style_name}", font=ctk.CTkFont(size=12, weight="bold"), text_color=COLOR_TEXT_MAIN)
        self.status_lbl.pack(side="left")

        # Frosty Editor Card
        self.edit_frame = ctk.CTkFrame(self.main_container, fg_color=COLOR_CARD, corner_radius=15, border_width=1, border_color=COLOR_BORDER)
        self.edit_frame.grid(row=1, column=0, sticky="nsew", pady=(15, 10))

        # Mac-style Toolbar
        self.toolbar = ctk.CTkFrame(self.edit_frame, fg_color="transparent", height=35)
        self.toolbar.pack(fill="x", padx=15, pady=(12, 5))
        
        ctk.CTkButton(self.toolbar, text="✨ Optimasi AI", width=100, height=28, corner_radius=8, font=ctk.CTkFont(size=10, weight="bold"), fg_color="#F2F2F7", text_color=COLOR_ACCENT, hover_color="#E5E5EA", command=self.refine_text_with_ai).pack(side="left", padx=4)
        
        self.trans_opt = ctk.CTkOptionMenu(self.toolbar, values=["🌐 Terjemah", "Inggris", "Jepang", "Arab", "Jerman"], width=110, height=28, corner_radius=8, font=ctk.CTkFont(size=10), fg_color="#F2F2F7", text_color=COLOR_TEXT_MAIN, button_color="#F2F2F7", command=self.translate_with_ai)
        self.trans_opt.pack(side="left", padx=4)
        
        ctk.CTkButton(self.toolbar, text="🧹 Bersihkan", width=85, height=28, corner_radius=8, font=ctk.CTkFont(size=10), fg_color="#F2F2F7", text_color=COLOR_TEXT_MAIN, hover_color="#E5E5EA", command=self.clean_input_text).pack(side="left", padx=4)

        self.text_input = ctk.CTkTextbox(self.edit_frame, font=ctk.CTkFont(family="Inter", size=15), fg_color="transparent", activate_scrollbars=True, border_width=0)
        self.text_input.pack(fill="both", expand=True, padx=20, pady=(5, 10))
        self.text_input.bind("<KeyRelease>", self.update_char_count)
        
        # Bottom Info Bar
        self.info_row = ctk.CTkFrame(self.edit_frame, fg_color="transparent")
        self.info_row.pack(fill="x", padx=20, pady=(0, 10))
        self.dur_lbl = ctk.CTkLabel(self.info_row, text="Estimasi: 0s", font=ctk.CTkFont(size=10), text_color=COLOR_TEXT_SEC)
        self.dur_lbl.pack(side="left")
        self.cnt_lbl = ctk.CTkLabel(self.info_row, text="0 Karakter", font=ctk.CTkFont(size=10), text_color=COLOR_TEXT_SEC)
        self.cnt_lbl.pack(side="right")

        self.master_box = ctk.CTkFrame(self.main_container, fg_color="#1D1D1F", corner_radius=15)

        # Control Group
        self.proc_bar = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.proc_bar.grid(row=3, column=0, sticky="ew", pady=8)
        
        self.gen_btn = ctk.CTkButton(self.proc_bar, text="MULAI PROSES NARASI", width=190, height=48, corner_radius=12, font=ctk.CTkFont(size=13, weight="bold"), fg_color=COLOR_ACCENT, command=self.start_generation)
        self.gen_btn.pack(side="left")
        
        self.stop_global_btn = ctk.CTkButton(self.proc_bar, text="STOP", width=80, height=48, corner_radius=12, font=ctk.CTkFont(size=13, weight="bold"), fg_color=COLOR_DANGER, hover_color="#D32F2F", command=self.stop_all)
        self.stop_global_btn.pack(side="left", padx=(10, 0))

        # Results Scroller
        self.res_frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.res_frame.grid(row=4, column=0, sticky="nsew", pady=(10, 20))
        self.res_scroll = ctk.CTkScrollableFrame(self.res_frame, fg_color="#EBEBEB", corner_radius=15, border_width=1, border_color=COLOR_BORDER)
        self.res_scroll.pack(fill="both", expand=True)

    def setup_sidebar_right(self):
        # Section: Sesi
        ctk.CTkLabel(self.sidebar_right, text="KONTROL SESI", font=ctk.CTkFont(size=9, weight="bold"), text_color=COLOR_TEXT_SEC).pack(pady=(35, 8), padx=20, anchor="w")
        
        self.side_btn(self.sidebar_right, "+ Sesi Baru", self.new_session, fg_color=COLOR_CARD, text_color=COLOR_TEXT_MAIN, height=40, corner_radius=10).pack(fill="x", padx=15, pady=4)
        
        self.mode_sw = ctk.CTkSegmentedButton(self.sidebar_right, values=["Autentik", "Cerdas"], command=self.change_mode, selected_color=COLOR_ACCENT, unselected_color=COLOR_CARD, text_color=COLOR_TEXT_MAIN, corner_radius=10, height=30)
        self.mode_sw.set(self.processing_mode)
        self.mode_sw.pack(fill="x", padx=15, pady=8)

        # Section: API Modal
        ctk.CTkLabel(self.sidebar_right, text="KONFIGURASI SISTEM", font=ctk.CTkFont(size=9, weight="bold"), text_color=COLOR_TEXT_SEC).pack(pady=(15, 5), padx=20, anchor="w")
        
        self.api_summary_lbl = ctk.CTkLabel(self.sidebar_right, text=f"🔑 {len(self.api_keys)} Kunci Aktif", font=ctk.CTkFont(size=11, weight="bold"), text_color=COLOR_SUCCESS if self.api_keys else COLOR_DANGER)
        self.api_summary_lbl.pack(pady=4, padx=20, anchor="w")
        
        self.open_api_modal_btn = ctk.CTkButton(self.sidebar_right, text="Kelola API Key", fg_color=COLOR_CARD, border_width=1, border_color=COLOR_BORDER, text_color=COLOR_TEXT_MAIN, corner_radius=10, command=self.show_api_modal_ui, height=38)
        self.open_api_modal_btn.pack(fill="x", padx=15, pady=5)

        # Monitor Panel
        ctk.CTkLabel(self.sidebar_right, text="MONITOR PROGRES", font=ctk.CTkFont(size=9, weight="bold"), text_color=COLOR_TEXT_SEC).pack(pady=(20, 5), padx=20, anchor="w")
        self.progress_card = ctk.CTkFrame(self.sidebar_right, fg_color=COLOR_CARD, corner_radius=12, border_width=1, border_color=COLOR_BORDER)
        self.progress_card.pack(fill="x", padx=15, pady=5)
        
        self.prog_info_lbl = ctk.CTkLabel(self.progress_card, text="Sistem Siap", font=ctk.CTkFont(size=11, weight="bold"), text_color=COLOR_TEXT_MAIN)
        self.prog_info_lbl.pack(pady=(12, 2), padx=12, anchor="w")
        
        self.inline_progress_bar = ctk.CTkProgressBar(self.progress_card, height=7, progress_color=COLOR_ACCENT, corner_radius=10)
        self.inline_progress_bar.set(0)
        self.inline_progress_bar.pack(pady=10, padx=12, fill="x")
        
        self.detail_info_lbl = ctk.CTkLabel(self.progress_card, text="Menunggu...", font=ctk.CTkFont(size=10), text_color=COLOR_TEXT_SEC)
        self.detail_info_lbl.pack(pady=(0, 12), padx=12, anchor="w")

        # Developer Style Log Console
        self.log_box = ctk.CTkTextbox(self.sidebar_right, font=ctk.CTkFont(family="Menlo", size=9), fg_color="#1E1E1E", text_color="#A5D6A7", border_width=0, activate_scrollbars=True)
        self.log_box.pack(fill="both", expand=True, padx=0, pady=(15, 0))
        self.log_box.configure(state="disabled")

    # --- MODAL DEVELOPER (PROFIL) ---
    def show_developer_modal(self):
        """Menampilkan Modal Informasi Pengembang bergaya macOS Tahoe."""
        if self.dev_modal is not None and self.dev_modal.winfo_exists():
            self.dev_modal.focus()
            return

        self.dev_modal = ctk.CTkToplevel(self)
        self.dev_modal.title("Informasi Pengembang")
        self.dev_modal.geometry("380x480")
        self.dev_modal.attributes("-topmost", True)
        self.dev_modal.configure(fg_color=COLOR_BG)
        self.dev_modal.resizable(False, False)

        # Center Modal
        self.dev_modal.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() // 2) - (380 // 2)
        y = self.winfo_y() + (self.winfo_height() // 2) - (480 // 2)
        self.dev_modal.geometry(f"+{x}+{y}")

        # Glass Container
        card = ctk.CTkFrame(self.dev_modal, fg_color=COLOR_CARD, corner_radius=20, border_width=1, border_color=COLOR_BORDER)
        card.pack(fill="both", expand=True, padx=30, pady=30)

        # Profile Picture (Placeholder atau File)
        photo_path = get_resource_path("dev_photo.jpeg")
        try:
            if os.path.exists(photo_path):
                img = Image.open(photo_path)
                img = img.resize((100, 100), Image.Resampling.LANCZOS)
                self.dev_img = ImageTk.PhotoImage(img)
                img_lbl = ctk.CTkLabel(card, text="", image=self.dev_img)
            else:
                img_lbl = ctk.CTkLabel(card, text="👤", font=ctk.CTkFont(size=60))
        except:
            img_lbl = ctk.CTkLabel(card, text="👤", font=ctk.CTkFont(size=60))
        
        img_lbl.pack(pady=(30, 10))

        # Nama & Role
        ctk.CTkLabel(card, text="Subuh Kurniawan", font=ctk.CTkFont(size=18, weight="bold"), text_color=COLOR_TEXT_MAIN).pack()
        ctk.CTkLabel(card, text="AI Software Architect", font=ctk.CTkFont(size=12, weight="bold"), text_color=COLOR_ACCENT).pack(pady=(0, 20))

        # Info List
        info_f = ctk.CTkFrame(card, fg_color="transparent")
        info_f.pack(fill="x", padx=20)

        def add_info_row(icon, label, value):
            row = ctk.CTkFrame(info_f, fg_color="transparent")
            row.pack(fill="x", pady=5)
            ctk.CTkLabel(row, text=f"{icon} {label}:", font=ctk.CTkFont(size=10, weight="bold"), text_color=COLOR_TEXT_SEC).pack(side="left")
            ctk.CTkLabel(row, text=value, font=ctk.CTkFont(size=10), text_color=COLOR_TEXT_MAIN).pack(side="right")

        add_info_row("📧", "Email", "kurniawansubuh@gmail.com")
        add_info_row("📱", "WhatsApp", "081366344788")
        add_info_row("📍", "Lokasi", "Indonesia")

        # Action Buttons
        btn_f = ctk.CTkFrame(card, fg_color="transparent")
        btn_f.pack(side="bottom", fill="x", padx=20, pady=25)

        ctk.CTkButton(btn_f, text="Hubungi via WA", height=35, corner_radius=10, fg_color=COLOR_SUCCESS, font=ctk.CTkFont(weight="bold"), 
                     command=lambda: os.startfile("https://wa.me/6281366344788")).pack(fill="x", pady=5)
        
        ctk.CTkButton(btn_f, text="Tutup", height=35, corner_radius=10, fg_color="#F2F2F7", text_color=COLOR_TEXT_MAIN, 
                     command=self.dev_modal.destroy).pack(fill="x")

    # --- MODAL API KEY MANAGEMENT ---
    def show_api_modal_ui(self):
        if self.api_modal is not None and self.api_modal.winfo_exists():
            self.api_modal.focus()
            return

        self.api_modal = ctk.CTkToplevel(self)
        self.api_modal.title("Pengaturan API")
        self.api_modal.geometry("450x520")
        self.api_modal.attributes("-topmost", True)
        self.api_modal.configure(fg_color=COLOR_BG)
        self.api_modal.resizable(False, False)

        # Center Modal
        self.api_modal.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() // 2) - (450 // 2)
        y = self.winfo_y() + (self.winfo_height() // 2) - (520 // 2)
        self.api_modal.geometry(f"+{x}+{y}")

        ctk.CTkLabel(self.api_modal, text="🔑 Manajemen Kunci API", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(25, 15))

        input_f = ctk.CTkFrame(self.api_modal, fg_color="transparent")
        input_f.pack(fill="x", padx=30, pady=5)
        
        self.api_modal_entry = ctk.CTkEntry(input_f, placeholder_text="Tempel API Key di sini...", height=38, corner_radius=10, border_color=COLOR_BORDER)
        self.api_modal_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        
        ctk.CTkButton(input_f, text="Tambah", width=80, height=38, corner_radius=10, fg_color=COLOR_ACCENT, command=self.add_api_key_modal).pack(side="right")

        self.api_modal_list_frame = ctk.CTkScrollableFrame(self.api_modal, fg_color=COLOR_CARD, border_width=1, border_color=COLOR_BORDER, corner_radius=12, height=250)
        self.api_modal_list_frame.pack(fill="both", expand=True, padx=30, pady=(15, 20))

        self.refresh_api_modal_list()

    def refresh_api_modal_list(self):
        if not self.api_modal_list_frame: return
        for widget in self.api_modal_list_frame.winfo_children(): widget.destroy()

        if not self.api_keys:
            ctk.CTkLabel(self.api_modal_list_frame, text="Tidak ada kunci terdaftar.", font=ctk.CTkFont(size=11, slant="italic"), text_color=COLOR_TEXT_SEC).pack(pady=35)
        else:
            for key in self.api_keys:
                row = ctk.CTkFrame(self.api_modal_list_frame, fg_color="#F8F9FA", corner_radius=10)
                row.pack(fill="x", pady=4, padx=5)
                
                masked = f"{key[:12]}...{key[-6:]}" if len(key) > 18 else key
                ctk.CTkLabel(row, text=masked, font=ctk.CTkFont(family="Menlo", size=10), text_color=COLOR_TEXT_MAIN).pack(side="left", padx=12, pady=8)
                
                btn_f = ctk.CTkFrame(row, fg_color="transparent")
                btn_f.pack(side="right", padx=8)
                
                ctk.CTkButton(btn_f, text="✎", width=28, height=28, corner_radius=8, fg_color="transparent", text_color=COLOR_ACCENT, hover_color="#E0F2FE", command=lambda k=key: self.edit_api_key_modal(k)).pack(side="left", padx=2)
                ctk.CTkButton(btn_f, text="✕", width=28, height=28, corner_radius=8, fg_color="transparent", text_color=COLOR_DANGER, hover_color="#FEE2E2", command=lambda k=key: self.delete_api_key_modal(k)).pack(side="left", padx=2)

    def add_api_key_modal(self):
        new_key = self.api_modal_entry.get().strip()
        if not new_key: return
        if new_key not in self.api_keys:
            self.api_keys.append(new_key)
            self.save_api_keys_to_file()
            self.api_modal_entry.delete(0, 'end')
            self.refresh_api_modal_list()
            self.update_sidebar_api_summary()
            self.log("Berhasil menambahkan API Key.")

    def delete_api_key_modal(self, key):
        if key in self.api_keys:
            self.api_keys.remove(key)
            self.save_api_keys_to_file()
            self.refresh_api_modal_list()
            self.update_sidebar_api_summary()
            self.log("API Key dihapus.")

    def edit_api_key_modal(self, key):
        self.api_modal_entry.delete(0, 'end')
        self.api_modal_entry.insert(0, key)
        self.api_keys.remove(key)
        self.refresh_api_modal_list()
        self.update_sidebar_api_summary()

    def update_sidebar_api_summary(self):
        count = len(self.api_keys)
        self.api_summary_lbl.configure(text=f"🔑 {count} Kunci Aktif", text_color=COLOR_SUCCESS if count > 0 else COLOR_DANGER)

    def save_api_keys_to_file(self):
        path = get_resource_path("api_key.txt")
        with open(path, "w") as f: f.write("\n".join(self.api_keys))

    # --- UI HELPERS ---
    def section_lbl(self, parent, text):
        return ctk.CTkLabel(parent, text=text, font=ctk.CTkFont(size=9, weight="bold"), text_color=COLOR_TEXT_SEC)

    def side_btn(self, parent, text, command, **kwargs):
        h = kwargs.pop('height', 38); a = kwargs.pop('anchor', 'w'); r = kwargs.pop('corner_radius', 10)
        return ctk.CTkButton(parent, text=text, height=h, anchor=a, corner_radius=r, command=command, **kwargs)

    def log(self, message):
        ts = datetime.now().strftime("%H:%M:%S")
        self.after(0, lambda: self._write_log(f"[{ts}] {message}\n"))

    def _write_log(self, text):
        """Menulis pesan ke log_box dan memastikan tampilan mengikuti baris terakhir."""
        self.log_box.configure(state="normal")
        self.log_box.insert("end", text)
        self.log_box.see("end")  # Memastikan auto-scroll ke bawah bekerja
        self.log_box.configure(state="disabled")

    def update_prog(self, val, info=None):
        self.after(0, lambda: self._update_prog_ui(val, info))

    def _update_prog_ui(self, val, info):
        self.inline_progress_bar.set(val)
        if info: self.detail_info_lbl.configure(text=info)

    # --- LOGIKA CORE ---
    def filter_styles(self, event=None):
        query = self.search_style_entry.get().lower()
        filtered = [t["name"] for t in self.templates if query in t["name"].lower()]
        self.style_opt.configure(values=filtered if filtered else ["Tidak ditemukan"])

    def load_api_keys(self):
        p = get_resource_path("api_key.txt")
        if not os.path.exists(p): return []
        with open(p, "r") as f: return [k.strip() for k in f.read().splitlines() if k.strip()]

    def rotate_key(self):
        with self.key_lock:
            if not self.api_keys: return None
            key = self.api_keys[self.current_key_index]
            self.current_key_index = (self.current_key_index + 1) % len(self.api_keys)
            return key

    def change_mode(self, m): 
        self.processing_mode = m
        self.status_lbl.configure(text=f"Konfigurasi: {self.processing_mode} • {self.selected_style_name}")

    def change_voice(self, v): self.selected_voice = v
    def change_style(self, s):
        if s == "Tidak ditemukan": return
        self.selected_style_name = s
        try: self.selected_style_prompt = next(t["prompt"] for t in self.templates if t["name"] == s)
        except StopIteration: self.selected_style_prompt = self.templates[0]["prompt"]
        self.status_lbl.configure(text=f"Konfigurasi: {self.processing_mode} • {s}")

    def update_speed_label(self, val):
        modes = ["Sangat Lambat", "Lambat", "Normal", "Cepat", "Sangat Cepat"]
        self.speech_speed = modes[int(val)]
        self.speed_lbl.configure(text=f"Tempo: {self.speech_speed}")

    def clean_input_text(self):
        raw = self.text_input.get("1.0", "end-1c")
        cleaned = re.sub(r'\s+', ' ', raw).strip()
        self.text_input.delete("1.0", "end")
        self.text_input.insert("1.0", cleaned)

    def copy_to_clipboard(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.log("Narasi disalin ke papan klip.")

    def start_generation(self):
        txt = self.text_input.get("1.0", "end-1c").strip()
        if not txt or self.is_generating: return
        if not self.api_keys:
            messagebox.showwarning("API Error", "Daftarkan API Key terlebih dahulu.")
            return
        
        self.is_generating = True; self.should_stop = False
        self.gen_btn.configure(state="disabled", text="SEDANG MEMPROSES...")
        self.merge_btn_ref.configure(state="disabled")
        
        self.log(f"Memulai proses narasi. Karakter: {self.selected_voice}, Mode: {self.processing_mode}")
        self.prog_info_lbl.configure(text="Memulai Engine...", text_color=COLOR_ACCENT)
        self._update_prog_ui(0.1, "Menganalisis naskah...")
        
        for w in self.res_scroll.winfo_children(): w.destroy()
        self.cleanup_temp()
        threading.Thread(target=self._run_safe, args=(txt,), daemon=True).start()

    def _run_safe(self, text):
        try:
            self.log("Menghubungi Gemini AI untuk analisis segmentasi naskah...")
            chunks = self.call_analyze(text)
            if not chunks or self.should_stop: 
                if not chunks: self.log("Gagal menganalisis naskah. Periksa koneksi atau API Key.")
                return
            
            total = len(chunks)
            self.log(f"Naskah berhasil diurai menjadi {total} bagian. Memulai konversi paralel...")
            self.chunks_data = chunks
            self.generated_pcm_parts = {}
            
            workers = min(6, len(self.api_keys))
            self.log(f"Menggunakan {workers} thread pekerja untuk akselerasi...")
            
            with ThreadPoolExecutor(max_workers=workers) as exe:
                futures = [exe.submit(self.parallel_job, i, chunk, total) for i, chunk in enumerate(chunks)]
                for f in futures: f.result()
        except Exception as e: 
            self.log(f"Error Sistem: {str(e)}")
        finally: 
            self.after(0, self.finish_gen)

    def parallel_job(self, idx, chunk, total):
        if self.should_stop: return
        self.log(f"Antrean: Memproses Bagian {idx+1}/{total}...")
        
        pcm = self.call_tts_retry(chunk["text"], chunk["direction"], idx)
        if pcm and not self.should_stop:
            self.generated_pcm_parts[idx] = pcm
            self.after(0, lambda: self.add_part_ui(idx, pcm, chunk["text"]))
            prog = len(self.generated_pcm_parts) / total
            self.update_prog(prog, f"Konversi: {len(self.generated_pcm_parts)}/{total}")
            self.log(f"Sukses: Bagian {idx+1} telah dikonversi ke audio.")

    def call_analyze(self, text):
        key = self.rotate_key()
        if not key: return None
        if self.processing_mode == "Autentik":
            prompt = "PENTING: Bagi teks menjadi bagian logis (maks 1000 karakter). JSON Only: [{'text': '...', 'direction': '...'}]"
        else:
            prompt = f"Bagi teks menjadi bagian logis. Gaya: {self.selected_style_prompt}. JSON Only: [{{'text': '...', 'direction': '...'}}]"
        try:
            res = self.http_session.post(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL_NAME}:generateContent?key={key}", 
                                         json={"contents": [{"parts": [{"text": text}]}], "systemInstruction": {"parts": [{"text": prompt}]}, "generationConfig": {"responseMimeType": "application/json"}}, timeout=30)
            return json.loads(res.json()["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as e: 
            self.log(f"Analisis Gagal: {str(e)}")
            return None

    def call_tts_retry(self, txt, dir_p, idx):
        energy = f"Energi: {self.vocal_energy}."; speed = f"Tempo: {self.speech_speed}."
        for i in range(5): 
            if self.should_stop: return None
            key = self.rotate_key()
            if not key: return None
            
            instr = f"[SISTEM: Karakter {self.selected_voice}. Prosodi: {dir_p}. {speed} {energy}] "
            payload = {"contents": [{"parts": [{"text": instr + txt}]}], "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": self.selected_voice}}}}, "model": "gemini-2.5-flash-preview-tts"}
            
            try:
                res = self.http_session.post(f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent?key={key}", json=payload, timeout=35)
                if res.status_code == 200: 
                    return base64.b64decode(res.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
                
                self.log(f"Retrying: Bagian {idx+1} gagal (Status {res.status_code}). Percobaan {i+1}/5...")
                time.sleep(2**i)
            except Exception as e: 
                self.log(f"Koneksi Timeout: Bagian {idx+1}, mencoba ulang...")
                time.sleep(1)
        return None

    def finish_gen(self):
        self.is_generating = False
        self.gen_btn.configure(state="normal", text="MULAI PROSES NARASI")
        if self.should_stop:
            self.log("⏹️ Proses narasi dihentikan paksa oleh pengguna.")
            self.prog_info_lbl.configure(text="Dibatalkan", text_color=COLOR_DANGER)
        elif len(self.generated_pcm_parts) == len(self.chunks_data) and len(self.chunks_data) > 0:
            self.log("✅ Seluruh bagian narasi berhasil dikonversi dengan sempurna.")
            self.merge_btn_ref.configure(state="normal")
            self.prog_info_lbl.configure(text="Berhasil!", text_color=COLOR_SUCCESS)
            self._update_prog_ui(1.0, "Narasi siap digabungkan.")
        else:
            self.log("⚠️ Proses selesai dengan beberapa bagian yang gagal dikonversi.")
            self.prog_info_lbl.configure(text="Gagal", text_color=COLOR_DANGER)

    def add_part_ui(self, idx, pcm, txt):
        item = ctk.CTkFrame(self.res_scroll, fg_color=COLOR_CARD, corner_radius=15, border_width=1, border_color=COLOR_BORDER)
        item.pack(fill="x", padx=12, pady=6)
        head_f = ctk.CTkFrame(item, fg_color="transparent"); head_f.pack(fill="x", padx=18, pady=(15, 8))
        ctk.CTkLabel(head_f, text=f"BAGIAN {idx+1:02}", font=ctk.CTkFont(size=11, weight="bold"), text_color=COLOR_ACCENT).pack(side="left")
        btn_c = ctk.CTkFrame(head_f, fg_color="transparent"); btn_c.pack(side="right")
        ctk.CTkButton(btn_c, text="▶", width=38, height=34, corner_radius=10, fg_color="#F2F2F7", text_color=COLOR_ACCENT, command=lambda: self.play_pcm(pcm)).pack(side="left", padx=3)
        ctk.CTkButton(btn_c, text="📋", width=38, height=34, corner_radius=10, fg_color="#F2F2F7", text_color="#5856D6", command=lambda: self.copy_to_clipboard(txt)).pack(side="left", padx=3)
        ctk.CTkButton(btn_c, text="💾", width=38, height=34, corner_radius=10, fg_color="#F2F2F7", text_color=COLOR_SUCCESS, command=lambda: self.save_part(pcm, idx)).pack(side="left", padx=3)
        display_txt = txt if self.processing_mode == "Cerdas" else (txt[:150] + "..." if len(txt) > 150 else txt)
        ctk.CTkLabel(item, text=display_txt, font=ctk.CTkFont(size=12), text_color=COLOR_TEXT_MAIN, justify="left", wraplength=620).pack(fill="x", padx=18, pady=(0, 15), anchor="w")

    def stop_all(self):
        self.should_stop = True; self.stop_audio()
        if self.is_generating: self.log("Membatalkan proses...")

    def play_pcm(self, pcm):
        self.stop_audio()
        self.log("Memutar audio bagian...")
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
        try:
            with wave.open(tmp.name, 'wb') as wf:
                wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(self.sample_rate); wf.writeframes(pcm)
            tmp.close(); self.temp_files.append(tmp.name)
            if platform.system() == "Darwin": self.audio_proc = subprocess.Popen(["afplay", tmp.name])
            else:
                si = subprocess.STARTUPINFO(); si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                self.audio_proc = subprocess.Popen(["powershell", "-c", f"(New-Object Media.SoundPlayer '{tmp.name}').PlaySync()"], startupinfo=si, creationflags=subprocess.CREATE_NO_WINDOW)
        except Exception as e: 
            self.log(f"Gagal memutar audio: {str(e)}")

    def stop_audio(self):
        if self.audio_proc:
            try: self.audio_proc.terminate()
            except: pass
            self.audio_proc = None

    def merge_process(self):
        self.log("Memulai proses penggabungan seluruh bagian audio...")
        sorted_keys = sorted(self.generated_pcm_parts.keys())
        all_pcm = b"".join([self.generated_pcm_parts[k] for k in sorted_keys])
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
        try:
            with wave.open(tmp.name, 'wb') as wf:
                wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(self.sample_rate); wf.writeframes(all_pcm)
            tmp.close(); self.merged_audio_path = tmp.name; self.temp_files.append(tmp.name)
            
            self.log(f"Gabungan selesai. Ukuran data: {len(all_pcm)//1024} KB.")
            self.master_box.grid(row=2, column=0, sticky="ew", pady=(0, 15))
            for w in self.master_box.winfo_children(): w.destroy()
            ctk.CTkLabel(self.master_box, text="NARASI FINAL SIAP", font=ctk.CTkFont(size=13, weight="bold"), text_color="white").pack(pady=(15, 5))
            btn_row = ctk.CTkFrame(self.master_box, fg_color="transparent"); btn_row.pack(fill="x", padx=25, pady=(0, 20))
            ctk.CTkButton(btn_row, text="▶ Putar Hasil", fg_color=COLOR_ACCENT, height=45, corner_radius=12, font=ctk.CTkFont(weight="bold"), command=lambda: self.play_pcm(all_pcm)).pack(side="left", padx=5, expand=True)
            ctk.CTkButton(btn_row, text="💾 Simpan File .WAV", fg_color=COLOR_SUCCESS, height=45, corner_radius=12, font=ctk.CTkFont(weight="bold"), command=self.save_final_process).pack(side="left", padx=5, expand=True)
        except Exception as e: 
            self.log(f"Gagal menggabung audio: {str(e)}")

    def save_final_process(self):
        if not self.merged_audio_path: return
        dest = filedialog.asksaveasfilename(defaultextension=".wav", initialfile="Narasi_Studio_Final.wav")
        if dest:
            try: 
                shutil.copy(self.merged_audio_path, dest)
                self.log(f"File narasi final disimpan ke: {dest}")
            except Exception as e: 
                self.log(f"Gagal mengekspor file: {str(e)}")

    def save_part(self, pcm, idx):
        path = filedialog.asksaveasfilename(defaultextension=".wav", initialfile=f"Part_{idx+1}.wav")
        if path:
            try:
                with wave.open(path, 'wb') as wf:
                    wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(self.sample_rate); wf.writeframes(pcm)
                self.log(f"Bagian {idx+1} disimpan ke: {path}")
            except Exception as e:
                self.log(f"Gagal menyimpan bagian: {str(e)}")

    def refine_text_with_ai(self):
        txt = self.text_input.get("1.0", "end-1c").strip()
        if not txt or not self.api_keys: return
        self.log("AI sedang mengoptimasi naskah Anda...")
        threading.Thread(target=self._ai_job, args=("Perbaiki naskah agar enak didengar narasi. Tanda baca tepat.", txt), daemon=True).start()

    def translate_with_ai(self, lang):
        if lang == "🌐 Terjemah": return
        txt = self.text_input.get("1.0", "end-1c").strip()
        if not txt or not self.api_keys: return
        self.log(f"AI sedang menerjemahkan naskah ke {lang}...")
        threading.Thread(target=self._ai_job, args=(f"Terjemah ke {lang}.", txt), daemon=True).start()

    def _ai_job(self, prompt, txt):
        key = self.rotate_key()
        try:
            res = self.http_session.post(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL_NAME}:generateContent?key={key}", json={"contents": [{"parts": [{"text": f"{prompt}\n\n{txt}"}]}]}, timeout=25)
            new_txt = res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            self.after(0, lambda: self._apply_ai_text(new_txt))
            self.log("Optimasi/Terjemah naskah selesai.")
        except Exception as e: 
            self.log(f"Gagal memproses AI: {str(e)}")

    def _apply_ai_text(self, text):
        self.text_input.delete("1.0", "end"); self.text_input.insert("1.0", text); self.update_char_count()

    def update_char_count(self, e=None):
        text = self.text_input.get('1.0', 'end-1c'); count = len(text); self.cnt_lbl.configure(text=f"{count} Karakter")
        words = len(text.split()); seconds = int((words / 150) * 60); self.dur_lbl.configure(text=f"Estimasi: {seconds}s")

    def new_session(self):
        self.text_input.delete("1.0", "end"); self.cleanup_temp(); self.generated_pcm_parts = {}
        for w in self.res_scroll.winfo_children(): w.destroy()
        self.master_box.grid_forget(); self.merge_btn_ref.configure(state="disabled")
        self.log("Sesi baru dimulai. Editor dikosongkan.")

    def set_energy(self, v): self.vocal_energy = v
    def cleanup_temp(self):
        self.stop_audio()
        for f in self.temp_files:
            try: 
                if os.path.exists(f): os.remove(f)
            except: pass
        self.temp_files = []

    def on_closing(self): self.cleanup_temp(); self.destroy()

if __name__ == "__main__":
    app = GeminiTTSNative()
    app.protocol("WM_DELETE_WINDOW", app.on_closing)
    app.mainloop()
