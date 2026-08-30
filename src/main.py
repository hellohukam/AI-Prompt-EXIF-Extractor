import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
import queue
import os
from pathlib import Path
from PIL import Image
import json
import sys

if getattr(sys, 'frozen', False):
    ROOT_DIR = Path(sys.executable).parent
else:
    ROOT_DIR = Path(__file__).resolve().parent.parent

class AIExtractorApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("AI Prompt EXIF Extractor Pro")
        self.geometry("600x450")
        self.configure(bg="#2c3e50")

        self.ui_queue = queue.Queue()
        self.cancel_event = threading.Event()
        self.running = False

        self._setup_ui()
        self._pump_ui_queue()

    def _setup_ui(self):
        main_frame = tk.Frame(self, bg="#2c3e50", padx=20, pady=20)
        main_frame.pack(fill="both", expand=True)

        lbl_title = tk.Label(main_frame, text="AI Prompt EXIF Extractor", font=("Segoe UI", 16, "bold"), bg="#2c3e50", fg="white")
        lbl_title.pack(pady=(0, 20))

        # Target Folder
        frame_in = tk.Frame(main_frame, bg="#2c3e50")
        frame_in.pack(fill="x", pady=10)
        tk.Label(frame_in, text="Images Directory:", bg="#2c3e50", fg="white", font=("Segoe UI", 10)).pack(side="left")
        self.str_in = tk.StringVar(value="")
        tk.Entry(frame_in, textvariable=self.str_in, font=("Segoe UI", 10), state="readonly", width=38).pack(side="left", padx=10)
        tk.Button(frame_in, text="Browse", command=self.browse_in).pack(side="left")

        # Controls
        frame_ctrl = tk.Frame(main_frame, bg="#2c3e50")
        frame_ctrl.pack(fill="x", pady=15)

        self.btn_start = tk.Button(frame_ctrl, text="🔍 EXTRACT PROMPTS", font=("Segoe UI", 11, "bold"), bg="#1abc9c", fg="white", command=self.start_extract)
        self.btn_start.pack(side="left", fill="x", expand=True, padx=(0, 5))

        self.btn_cancel = tk.Button(frame_ctrl, text="■ STOP", font=("Segoe UI", 11, "bold"), bg="#c0392b", fg="white", state="disabled", command=self.stop_extract)
        self.btn_cancel.pack(side="left", fill="x", expand=True, padx=(5, 0))

        # Progress and Log
        self.progress = ttk.Progressbar(main_frame, orient="horizontal", mode="determinate")
        self.progress.pack(fill="x", pady=(10, 5))

        self.log_box = tk.Text(main_frame, height=8, font=("Consolas", 9), bg="#1e272e", fg="#d2dae2")
        self.log_box.pack(fill="both", expand=True)

    def browse_in(self):
        folder = filedialog.askdirectory()
        if folder:
            self.str_in.set(folder)

    def log(self, message):
        self.ui_queue.put(("log", message))

    def _pump_ui_queue(self):
        try:
            while True:
                msg_type, data = self.ui_queue.get_nowait()
                if msg_type == "log":
                    self.log_box.insert(tk.END, data + "\n")
                    self.log_box.see(tk.END)
                elif msg_type == "progress":
                    self.progress["value"] = data
                elif msg_type == "progress_max":
                    self.progress["maximum"] = data
                elif msg_type == "finish":
                    self.btn_start.config(state="normal", text="🔍 EXTRACT PROMPTS", bg="#1abc9c")
                    self.btn_cancel.config(state="disabled")
                    self.running = False
        except queue.Empty:
            pass
        finally:
            self.after(100, self._pump_ui_queue)

    def start_extract(self):
        target_dir = self.str_in.get()
        if not target_dir or not os.path.isdir(target_dir):
            messagebox.showwarning("Warning", "Please select a valid directory.")
            return

        self.running = True
        self.cancel_event.clear()
        self.btn_start.config(state="disabled", text="Extracting...", bg="#7f8c8d")
        self.btn_cancel.config(state="normal")
        self.log_box.delete("1.0", tk.END)
        self.progress["value"] = 0

        threading.Thread(target=self._extract_thread, args=(Path(target_dir),), daemon=True).start()

    def stop_extract(self):
        if self.running:
            self.cancel_event.set()
            self.log("[!] Stop requested...")
            self.btn_cancel.config(state="disabled", text="Stopping...")

    def _extract_thread(self, target_dir):
        try:
            valid_exts = {".jpg", ".jpeg", ".png", ".webp"}
            files = []
            for p in target_dir.rglob("*"):
                if p.is_file() and p.suffix.lower() in valid_exts:
                    files.append(p)
            
            if not files:
                self.log("[-] No valid images found in directory.")
                return

            self.ui_queue.put(("progress_max", len(files)))
            self.log(f"[*] Found {len(files)} images. Inspecting EXIF/PNG chunks...")

            success_count = 0
            out_txt = target_dir / "AI_Prompts_Extracted.txt"
            
            with open(out_txt, "w", encoding="utf-8") as fw:
                for idx, f in enumerate(files, 1):
                    if self.cancel_event.is_set():
                        self.log("[!] Aborted.")
                        break
                    
                    try:
                        extracted_info = ""
                        with Image.open(f) as img:
                            info = img.info
                            
                            # Standard PNG text chunks (A1111 / NovelAI)
                            if 'parameters' in info:
                                extracted_info += f"SD Parameters:\n{info['parameters']}\n"
                            
                            # ComfyUI workflows
                            if 'prompt' in info:
                                extracted_info += f"ComfyUI Prompt:\n{info['prompt']}\n"
                            if 'workflow' in info:
                                extracted_info += "ComfyUI Workflow: <Hidden JSON included>\n"

                            # EXIF UserComment (Midjourney / DALL-E sometimes)
                            exif = img.getexif()
                            if exif and 37510 in exif: # UserComment
                                user_comment = exif[37510]
                                if isinstance(user_comment, bytes):
                                    user_comment = user_comment.decode('utf-8', errors='ignore')
                                extracted_info += f"EXIF UserComment:\n{user_comment}\n"
                        
                        if extracted_info:
                            fw.write(f"--- {f.name} ---\n")
                            fw.write(extracted_info)
                            fw.write("\n")
                            success_count += 1
                            
                    except Exception as e:
                        self.log(f"[-] Failed {f.name}: {e}")

                    if idx % 5 == 0:
                        self.ui_queue.put(("progress", idx))

            self.ui_queue.put(("progress", len(files)))
            self.log(f"\n[+] Extracted metadata from {success_count}/{len(files)} images!")
            self.log(f"[+] Saved to: {out_txt}")
        except Exception as e:
            self.log(f"[-] Pipeline stopped: {e}")
        finally:
            self.ui_queue.put(("finish", None))
            self.log("[*] Task Completed.")

if __name__ == "__main__":
    app = AIExtractorApp()
    app.mainloop()
