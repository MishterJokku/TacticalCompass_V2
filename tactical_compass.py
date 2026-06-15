import numpy as np
import pyaudiowpatch as pyaudio
import pygame
import win32api
import win32con
import win32gui
import math
import sys
import threading
import random
import tkinter as tk
from tkinter import ttk, filedialog
import json
import os

# --- GLOBAL AUDIO-VISUAL SYSTEM CONFIGS ---
CLEAN_BACKGROUND_KEY = (0, 0, 0)
STEREO_BALANCE_THRESHOLD = 0.20  

# Color Mapping Matrix for Standard Mode
COLOR_PRESETS = {
    "Red (Default)": (245, 30, 30),
    "Neon Green": (57, 255, 20),
    "Electric Blue": (0, 191, 255),
    "Cyan": (0, 255, 255),
    "Yellow": (255, 255, 0),
    "Magenta / Pink": (255, 0, 255),
    "White": (255, 255, 255)
}

# --- PRESET TUNING MATRIX ---
GAME_PROFILES = {
    # foot_min, foot_max, big_min, big_max, attack, decay, gate
    "Call of Duty: Warzone": [100, 650, 650, 2200, 85, 4, 0.045],
    "Default / Reset": [130, 700, 700, 2200, 70, 5, 0.055],
    "Apex Legends": [120, 700, 700, 2000, 75, 5, 0.050],
    "Valorant / CS": [200, 650, 650, 1500, 90, 3, 0.035]
}

# Threading & UI Control Signals
overlay_running = False
pygame_thread = None

def make_window_click_through(hwnd, rect):
    x, y, right, bottom = rect
    # Ensure transparency flags are correctly set
    styles = (win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT | 
              win32con.WS_EX_TOPMOST | win32con.WS_EX_TOOLWINDOW)
    
    win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, styles)
    win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, win32con.WS_VISIBLE | win32con.WS_POPUP)
    
    # Use color-key transparency only. Alpha blending removed because it caused overlay issues.
    win32gui.SetLayeredWindowAttributes(
        hwnd,
        win32api.RGB(0, 0, 0),
        0,
        win32con.LWA_COLORKEY
    )
    
    win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, x, y, right - x, bottom - y, 
                          win32con.SWP_SHOWWINDOW)
def draw_tapered_arc(surface, cx, cy, radius, intensity, span_angle, max_thickness, color_rgb, side='left', ripple_stroke=False):
    if intensity <= 0.01:
        return
    half_span = math.radians(span_angle / 2.0)
    steps = 45  
    base_angle = math.pi if side == 'left' else 0.0
    
    arc_surface = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    opacity_mult = 1.0
    alpha_value = int(min(230, max(0, (35 + (175 * intensity)) * opacity_mult)))
    
    if ripple_stroke:
        # --- CLEAN HIGH-PERFORMANCE TAPERED RIPPLE ENGINE ---
        points = []
        time_mod = pygame.time.get_ticks() * 0.06  
        
        for i in range(steps + 1):
            t = -half_span + (i / steps) * (half_span * 2)
            angle = base_angle + t
            
            # Calculate cosine tapering factor based on position relative to the edge
            t_pct = abs(t / half_span)
            taper = math.cos(t_pct * (math.pi / 2))
            
            # Generate audio sine wave oscillation
            r_offset = 0
            if intensity > 0.1:
                r_offset = (math.sin(i * 1.6 + time_mod) * 4.0 + random.uniform(-0.5, 0.5)) * intensity * taper
                
            x = int(cx + (radius + r_offset) * math.cos(angle))
            y = int(cy + (radius + r_offset) * math.sin(angle))
            points.append(((x, y), taper))
            
        if len(points) > 1:
            # Render lines segment by segment to dynamically inject width and alpha tapering on the edges
            for k in range(len(points) - 1):
                pt1, taper1 = points[k]
                pt2, taper2 = points[k+1]
                avg_taper = (taper1 + taper2) / 2.0
                
                # Double Taper Effect: Smoothly scales thickness AND alpha to 0 at the tips
                seg_thickness = max(1, int(max_thickness * avg_taper))
                seg_alpha = int(alpha_value * avg_taper)
                
                if seg_alpha > 1:
                    pygame.draw.line(arc_surface, (*color_rgb, seg_alpha), pt1, pt2, seg_thickness)
            surface.blit(arc_surface, (0, 0))
            
    else:
        # --- STANDARD SMOOTH SOLID TAPERED SHAPE (BIG SOUNDS) ---
        points = []
        current_max_thickness = max(2, int(max_thickness * intensity))
        
        for i in range(steps + 1):
            t = -half_span + (i / steps) * (half_span * 2)
            angle = base_angle + t
            x = cx + radius * math.cos(angle)
            y = cy + radius * math.sin(angle)
            points.append((x, y))
            
        for i in range(steps, -1, -1):
            t = -half_span + (i / steps) * (half_span * 2)
            angle = base_angle + t
            t_pct = (t / half_span) * (math.pi / 2)
            current_thickness = current_max_thickness * math.cos(t_pct)
            x = cx + (radius - current_thickness) * math.cos(angle)
            y = cy + (radius - current_thickness) * math.sin(angle)
            points.append((x, y))
            
        pygame.draw.polygon(arc_surface, (*color_rgb, alpha_value), points)
        surface.blit(arc_surface, (0, 0))

# --- DISPLAY-ADAPTIVE RUNNER ENGINE ---
def run_overlay(monitor_idx, device_idx, foot_min_v, foot_max_v, gun_min_v, gun_max_v, attack_v, decay_v, gate_v, radius_v, green_offset_v, red_offset_v, thickness_v, green_thickness_v, span_angle_v, color_v, mode_v, persistence_v, foot_sensitivity_v, gun_sensitivity_v, closest_focus_v):
    global overlay_running, STEREO_BALANCE_THRESHOLD  
    
    pygame.init()
    monitors = win32api.EnumDisplayMonitors()
    monitor_rect = monitors[monitor_idx][2]
    width = monitor_rect[2] - monitor_rect[0]
    height = monitor_rect[3] - monitor_rect[1]
    
    screen = pygame.display.set_mode((width, height), pygame.NOFRAME)
    hwnd = pygame.display.get_wm_info()["window"]
    make_window_click_through(hwnd, monitor_rect)

    p = pyaudio.PyAudio()
    dev_info = p.get_device_info_by_index(device_idx)
    channels = dev_info["maxInputChannels"]
    rate = int(dev_info.get("defaultSampleRate", 48000))
    CHUNK = 1024

    try:
        stream = p.open(
            format=pyaudio.paFloat32, channels=channels, rate=rate,
            input=True, input_device_index=device_idx, frames_per_buffer=CHUNK
        )
    except Exception:
        pygame.quit()
        overlay_running = False
        return

    clock = pygame.time.Clock()
    
    s_left_low = s_right_low = 0.0
    s_left_high = s_right_high = 0.0
    p_left_low = p_right_low = 0.0
    p_left_high = p_right_high = 0.0

    while overlay_running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                overlay_running = False

        screen.fill(CLEAN_BACKGROUND_KEY)
        center_x, center_y = width // 2, height // 2

        fft_freqs = np.fft.rfftfreq(CHUNK, d=1.0/rate)
        
        low_band_mask = (fft_freqs >= foot_min_v.get()) & (fft_freqs <= foot_max_v.get())
        high_band_mask = (fft_freqs >= gun_min_v.get()) & (fft_freqs <= gun_max_v.get())

        try:
            data = stream.read(CHUNK, exception_on_overflow=False)
            audio_data = np.frombuffer(data, dtype=np.float32)
            audio_matrix = audio_data.reshape(-1, channels)
        except Exception:
            audio_matrix = np.zeros((CHUNK, channels))

        low_strengths = np.zeros(channels)
        high_strengths = np.zeros(channels)
        
        if audio_matrix.size > 0:
            for ch in range(min(channels, audio_matrix.shape[1])):
                ch_fft = np.abs(np.fft.rfft(audio_matrix[:, ch]))
                
                low_freqs = ch_fft[low_band_mask]
                if low_freqs.size > 0: low_strengths[ch] = np.mean(low_freqs)
                    
                high_freqs = ch_fft[high_band_mask]
                if high_freqs.size > 0: high_strengths[ch] = np.mean(high_freqs)

        if channels >= 6:
            v_l_low = max(low_strengths[0], low_strengths[4])
            v_r_low = max(low_strengths[1], low_strengths[5])
            v_l_high = max(high_strengths[0], high_strengths[4])
            v_r_high = max(high_strengths[1], high_strengths[5])
        else:
            v_l_low, v_r_low = low_strengths[0], low_strengths[1]
            v_l_high, v_r_high = high_strengths[0], high_strengths[1]

        def process_side(vl, vr):
            tot = vl + vr
            delta = abs(vl - vr) / (tot + 1e-5)
            tl = tr = 0.0
            if max(vl, vr) > gate_v.get() and delta > STEREO_BALANCE_THRESHOLD:
                if vl > vr: tl = min(vl / 0.18, 1.0)
                else: tr = min(vr / 0.18, 1.0)
            return tl, tr

        v_l_low *= foot_sensitivity_v.get()
        v_r_low *= foot_sensitivity_v.get()
        v_l_high *= gun_sensitivity_v.get()
        v_r_high *= gun_sensitivity_v.get()

        t_l_low, t_r_low = process_side(v_l_low, v_r_low)
        t_l_high, t_r_high = process_side(v_l_high, v_r_high)

        c_attack = attack_v.get() / 100.0
        c_decay = decay_v.get() / 100.0

        s_left_low += (t_l_low - s_left_low) * (c_attack if t_l_low > s_left_low else c_decay)
        s_right_low += (t_r_low - s_right_low) * (c_attack if t_r_low > s_right_low else c_decay)
        s_left_high += (t_l_high - s_left_high) * (c_attack if t_l_high > s_left_high else c_decay)
        s_right_high += (t_r_high - s_right_high) * (c_attack if t_r_high > s_right_high else c_decay)

        p_decay_rate = (1.0 - (persistence_v.get() / 100.0)) * 0.12
        p_left_low = max(0.0, p_left_low - p_decay_rate)
        p_right_low = max(0.0, p_right_low - p_decay_rate)
        p_left_high = max(0.0, p_left_high - p_decay_rate)
        p_right_high = max(0.0, p_right_high - p_decay_rate)

        if t_l_low > p_left_low and t_l_low > 0.4: p_left_low = t_l_low
        if t_r_low > p_right_low and t_r_low > 0.4: p_right_low = t_r_low
        if t_l_high > p_left_high and t_l_high > 0.4: p_left_high = t_l_high
        if t_r_high > p_right_high and t_r_high > 0.4: p_right_high = t_r_high

        final_l_low = max(s_left_low, p_left_low)
        final_r_low = max(s_right_low, p_right_low)
        final_l_high = max(s_left_high, p_left_high)
        final_r_high = max(s_right_high, p_right_high)

        signals = [final_l_low, final_r_low, final_l_high, final_r_high]
        peak_signal = max(signals)
        focus_strength = closest_focus_v.get() / 100.0
        if peak_signal > 0.01 and focus_strength > 0:
            cutoff = peak_signal * (0.20 + (0.75 * focus_strength))
            final_l_low = 0.0 if final_l_low < cutoff else final_l_low
            final_r_low = 0.0 if final_r_low < cutoff else final_r_low
            final_l_high = 0.0 if final_l_high < cutoff else final_l_high
            final_r_high = 0.0 if final_r_high < cutoff else final_r_high

        r_val = radius_v.get()
        green_radius = r_val + green_offset_v.get()
        red_radius = r_val + red_offset_v.get()
        t_val = thickness_v.get()
        gt_val = green_thickness_v.get()
        s_ang = span_angle_v.get()
        custom_base_color = COLOR_PRESETS.get(color_v.get(), (245, 30, 30))
        if mode_v.get() != "Standard Combined Band":
            draw_tapered_arc(screen, center_x, center_y, green_radius, final_l_low, s_ang, gt_val, (57, 255, 20), 'left', ripple_stroke=True)
            draw_tapered_arc(screen, center_x, center_y, green_radius, final_r_low, s_ang, gt_val, (57, 255, 20), 'right', ripple_stroke=True)
            draw_tapered_arc(screen, center_x, center_y, red_radius, final_l_high, s_ang, t_val, (245, 30, 30), 'left', ripple_stroke=False)
            draw_tapered_arc(screen, center_x, center_y, red_radius, final_r_high, s_ang, t_val, (245, 30, 30), 'right', ripple_stroke=False)
        else:
            combined_l = max(final_l_low, final_l_high)
            combined_r = max(final_r_low, final_r_high)
            draw_tapered_arc(screen, center_x, center_y, r_val, combined_l, s_ang, t_val, custom_base_color, 'left', ripple_stroke=False)
            draw_tapered_arc(screen, center_x, center_y, r_val, combined_r, s_ang, t_val, custom_base_color, 'right', ripple_stroke=False)

        pygame.display.update()
        clock.tick(144)

    stream.stop_stream()
    stream.close()
    p.terminate()
    pygame.quit()

# --- DYNAMIC CONTROLLERS ---
def launch_or_apply():
    global overlay_running, pygame_thread
    if not overlay_running:
        overlay_running = True
        pygame_thread = threading.Thread(
            target=run_overlay, 
            args=(monitor_box.current(), device_indices[device_box.current()], 
                  foot_min_val, foot_max_val, gun_min_val, gun_max_val,
                  attack_val, decay_val, gate_val,
                  radius_val, green_offset_val, red_offset_val, thickness_val, green_thickness_val, span_angle_val, color_var, mode_var, persistence_val,
                  foot_sensitivity_val, gun_sensitivity_val, closest_focus_val),
            daemon=True
        )
        pygame_thread.start()
        status_lbl.config(text="OVERLAY LIVE & CAPTURING", fg="#2f855a")
        action_btn.config(text="APPLY RE-ADJUSTMENTS LIVE", bg="#2b6cb0")

def apply_preset(event):
    if profile_box.get() in GAME_PROFILES:
        vals = GAME_PROFILES[profile_box.get()]
        if len(vals) >= 7:
            foot_min_val.set(vals[0])
            foot_max_val.set(vals[1])
            gun_min_val.set(vals[2])
            gun_max_val.set(vals[3])
            attack_val.set(vals[4])
            decay_val.set(vals[5])
            gate_val.set(vals[6])
        else:
            min_f = vals[0]
            max_f = vals[1]
            mid_p = min_f + (max_f - min_f) // 3
            foot_min_val.set(min_f)
            foot_max_val.set(mid_p)
            gun_min_val.set(mid_p)
            gun_max_val.set(max_f)
            attack_val.set(vals[2])
            decay_val.set(vals[3])
            gate_val.set(vals[4])


def save_settings():
    settings = {
        "foot_min": foot_min_val.get(),
        "foot_max": foot_max_val.get(),
        "gun_min": gun_min_val.get(),
        "gun_max": gun_max_val.get(),
        "foot_sensitivity": foot_sensitivity_val.get(),
        "gun_sensitivity": gun_sensitivity_val.get(),
        "closest_focus": closest_focus_val.get(),
        "radius": radius_val.get(),
        "green_offset": green_offset_val.get(),
        "red_offset": red_offset_val.get(),
        "thickness": thickness_val.get(),
        "green_thickness": green_thickness_val.get(),
        "span_angle": span_angle_val.get(),
        "persistence": persistence_val.get(),
        "gate": gate_val.get(),
        "attack": attack_val.get(),
        "decay": decay_val.get(),
        "color": color_var.get(),
        "mode": mode_var.get()
    }

    filename = filedialog.asksaveasfilename(
        defaultextension=".json",
        filetypes=[("JSON Files", "*.json")]
    )
    if filename:
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=4)


def load_settings():
    filename = filedialog.askopenfilename(
        filetypes=[("JSON Files", "*.json")]
    )
    if not filename:
        return

    with open(filename, "r", encoding="utf-8") as f:
        settings = json.load(f)

    foot_min_val.set(settings.get("foot_min", foot_min_val.get()))
    foot_max_val.set(settings.get("foot_max", foot_max_val.get()))
    gun_min_val.set(settings.get("gun_min", gun_min_val.get()))
    gun_max_val.set(settings.get("gun_max", gun_max_val.get()))
    foot_sensitivity_val.set(settings.get("foot_sensitivity", foot_sensitivity_val.get()))
    gun_sensitivity_val.set(settings.get("gun_sensitivity", gun_sensitivity_val.get()))
    closest_focus_val.set(settings.get("closest_focus", closest_focus_val.get()))
    radius_val.set(settings.get("radius", radius_val.get()))
    green_offset_val.set(settings.get("green_offset", green_offset_val.get()))
    red_offset_val.set(settings.get("red_offset", red_offset_val.get()))
    thickness_val.set(settings.get("thickness", thickness_val.get()))
    green_thickness_val.set(settings.get("green_thickness", green_thickness_val.get()))
    span_angle_val.set(settings.get("span_angle", span_angle_val.get()))
    persistence_val.set(settings.get("persistence", persistence_val.get()))
    gate_val.set(settings.get("gate", gate_val.get()))
    attack_val.set(settings.get("attack", attack_val.get()))
    decay_val.set(settings.get("decay", decay_val.get()))
    color_var.set(settings.get("color", color_var.get()))
    mode_var.set(settings.get("mode", mode_var.get()))



DEFAULT_SETTINGS_FILE = "last_settings.json"

def auto_save_settings():
    settings = {
        "foot_min": foot_min_val.get(),
        "foot_max": foot_max_val.get(),
        "gun_min": gun_min_val.get(),
        "gun_max": gun_max_val.get(),
        "foot_sensitivity": foot_sensitivity_val.get(),
        "gun_sensitivity": gun_sensitivity_val.get(),
        "closest_focus": closest_focus_val.get(),
        "radius": radius_val.get(),
        "green_offset": green_offset_val.get(),
        "red_offset": red_offset_val.get(),
        "thickness": thickness_val.get(),
        "green_thickness": green_thickness_val.get(),
        "span_angle": span_angle_val.get(),
        "persistence": persistence_val.get(),
        "gate": gate_val.get(),
        "attack": attack_val.get(),
        "decay": decay_val.get(),
        "color": color_var.get(),
        "mode": mode_var.get()
    }
    try:
        with open(DEFAULT_SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=4)
    except Exception:
        pass

def auto_load_settings():
    try:
        if not os.path.exists(DEFAULT_SETTINGS_FILE):
            return
        with open(DEFAULT_SETTINGS_FILE, "r", encoding="utf-8") as f:
            settings = json.load(f)

        foot_min_val.set(settings.get("foot_min", foot_min_val.get()))
        foot_max_val.set(settings.get("foot_max", foot_max_val.get()))
        gun_min_val.set(settings.get("gun_min", gun_min_val.get()))
        gun_max_val.set(settings.get("gun_max", gun_max_val.get()))
        foot_sensitivity_val.set(settings.get("foot_sensitivity", foot_sensitivity_val.get()))
        gun_sensitivity_val.set(settings.get("gun_sensitivity", gun_sensitivity_val.get()))
        closest_focus_val.set(settings.get("closest_focus", closest_focus_val.get()))
        radius_val.set(settings.get("radius", radius_val.get()))
        green_offset_val.set(settings.get("green_offset", green_offset_val.get()))
        red_offset_val.set(settings.get("red_offset", red_offset_val.get()))
        thickness_val.set(settings.get("thickness", thickness_val.get()))
        green_thickness_val.set(settings.get("green_thickness", green_thickness_val.get()))
        span_angle_val.set(settings.get("span_angle", span_angle_val.get()))
        persistence_val.set(settings.get("persistence", persistence_val.get()))
        gate_val.set(settings.get("gate", gate_val.get()))
        attack_val.set(settings.get("attack", attack_val.get()))
        decay_val.set(settings.get("decay", decay_val.get()))
        color_var.set(settings.get("color", color_var.get()))
        mode_var.set(settings.get("mode", mode_var.get()))
    except Exception:
        pass


def clear_exit():
    global overlay_running
    overlay_running = False
    auto_save_settings()
    root.destroy()
    sys.exit(0)

# --- GUI ROOT INTERFACE ---
root = tk.Tk()
root.title("Tactical Compass Framework Pro")
root.geometry("560x680")  # Constrained display frame height to comfortably fit any monitor

# Main Layout Window Scroller Wrapping Engine
main_container = tk.Frame(root)
main_container.pack(fill="both", expand=True)

canvas = tk.Canvas(main_container, highlightthickness=0)
scrollbar = ttk.Scrollbar(main_container, orient="vertical", command=canvas.yview)
scrollable_frame = tk.Frame(canvas)

canvas_frame_id = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")

def on_frame_configure(event):
    canvas.configure(scrollregion=canvas.bbox("all"))

def on_canvas_configure(event):
    canvas.itemconfig(canvas_frame_id, width=event.width)

scrollable_frame.bind("<Configure>", on_frame_configure)
canvas.bind("<Configure>", on_canvas_configure)
canvas.configure(yscrollcommand=scrollbar.set)

scrollbar.pack(side="right", fill="y")
canvas.pack(side="left", fill="both", expand=True)

# Native Mousewheel Support
def _on_mousewheel(event):
    canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
canvas.bind_all("<MouseWheel>", _on_mousewheel)



# --- PANEL CONTENT INTERFACES (Packed straight into scrollable_frame) ---
tk.Label(scrollable_frame, text="TACTICAL COMPASS OVERLAY", font=("Arial", 14, "bold"), fg="#e12525").pack(pady=(12, 1))
tk.Label(scrollable_frame, text="Developed by: GAMER_PILLA (YouTube)", font=("Arial", 9, "bold"), fg="#555555").pack(pady=(0, 1))
tk.Label(scrollable_frame, text='"One deaf to another: happy gaming."', font=("Arial", 10, "italic"), fg="#2b6cb0").pack(pady=(0, 8))

status_lbl = tk.Label(scrollable_frame, text="Status: Ready to deploy", font=("Arial", 9, "italic"), fg="gray")
status_lbl.pack()

# Hardware Setup Frames
monitors = win32api.EnumDisplayMonitors()
monitor_opts = [f"Display Monitor {i+1} ({m[2][2]-m[2][0]}x{m[2][3]-m[2][1]})" for i, m in enumerate(monitors)]
tk.Label(scrollable_frame, text="Target Display Monitor Selection:", font=("Arial", 9, "bold")).pack(anchor='w', padx=40, pady=(8,0))
monitor_box = ttk.Combobox(scrollable_frame, values=monitor_opts, state="readonly")
monitor_box.pack(fill="x", padx=40)
monitor_box.current(0)

p = pyaudio.PyAudio()
device_options, device_indices = [], []
for i in range(p.get_device_count()):
    dev_info = p.get_device_info_by_index(i)
    if dev_info.get("isLoopback") or dev_info.get("maxInputChannels") >= 2:
        if "Input" not in dev_info["name"] and dev_info["maxInputChannels"] > 0:
            device_options.append(f"{dev_info['name']} ({dev_info['maxInputChannels']} Channels)")
            device_indices.append(i)
p.terminate()

tk.Label(scrollable_frame, text="Select Game Audio Source / Loopback Headset:", font=("Arial", 9, "bold")).pack(anchor='w', padx=40, pady=(5,0))
device_box = ttk.Combobox(scrollable_frame, values=device_options, state="readonly")
device_box.pack(fill="x", padx=40)
if device_options: device_box.current(0)

# --- FREQUENCY BAND SEPARATION MANAGEMENT PANEL ---
freq_lf = tk.LabelFrame(scrollable_frame, text=" Independent Frequency Filter Adjustments ", font=("Arial", 9, "bold"), fg="#2b6cb0", padx=15, pady=5)
freq_lf.pack(fill="x", padx=40, pady=6)

foot_min_val = tk.IntVar(value=100); foot_max_val = tk.IntVar(value=650)
gun_min_val = tk.IntVar(value=650); gun_max_val = tk.IntVar(value=2200)
radius_val = tk.IntVar(value=165)
green_offset_val = tk.IntVar(value=0)
red_offset_val = tk.IntVar(value=28)
thickness_val = tk.IntVar(value=10); green_thickness_val = tk.IntVar(value=5)
span_angle_val = tk.IntVar(value=90); persistence_val = tk.IntVar(value=65)
gate_val = tk.DoubleVar(value=0.045); attack_val = tk.IntVar(value=85); decay_val = tk.IntVar(value=4)
color_var = tk.StringVar(value="Red (Default)"); mode_var = tk.StringVar(value="Split Band (Footsteps vs Big Sounds)")
foot_sensitivity_val = tk.DoubleVar(value=2.0)
gun_sensitivity_val = tk.DoubleVar(value=1.0)
closest_focus_val = tk.IntVar(value=75)

tk.Label(freq_lf, text="Footstep Frequency Min (Hz)").pack(anchor="w")
tk.Scale(freq_lf, from_=20, to=1200, orient="horizontal", variable=foot_min_val).pack(fill="x")

tk.Label(freq_lf, text="Footstep Frequency Max (Hz)").pack(anchor="w")
tk.Scale(freq_lf, from_=20, to=2500, orient="horizontal", variable=foot_max_val).pack(fill="x")

tk.Label(freq_lf, text="Big Sound Frequency Min (Hz)").pack(anchor="w")
tk.Scale(freq_lf, from_=20, to=3000, orient="horizontal", variable=gun_min_val).pack(fill="x")

tk.Label(freq_lf, text="Big Sound Frequency Max (Hz)").pack(anchor="w")
tk.Scale(freq_lf, from_=20, to=5000, orient="horizontal", variable=gun_max_val).pack(fill="x")

tk.Label(freq_lf, text="Footstep Sensitivity").pack(anchor="w")
tk.Scale(freq_lf, from_=0.1, to=5.0, resolution=0.1, orient="horizontal", variable=foot_sensitivity_val).pack(fill="x")

tk.Label(freq_lf, text="Big Sound Sensitivity").pack(anchor="w")
tk.Scale(freq_lf, from_=0.1, to=5.0, resolution=0.1, orient="horizontal", variable=gun_sensitivity_val).pack(fill="x")

tk.Label(freq_lf, text="Closest Sound Priority (Higher = less crowd clutter)").pack(anchor="w")
tk.Scale(freq_lf, from_=0, to=100, orient="horizontal", variable=closest_focus_val).pack(fill="x")

# Mode Selection Frame
ssd_lf = tk.LabelFrame(scrollable_frame, text=" Advanced Mode Selection & Memory ", font=("Arial", 9, "bold"), padx=15, pady=5)
ssd_lf.pack(fill="x", padx=40, pady=6)

mode_var = tk.StringVar(value="Split Band (Footsteps vs Big Sounds)")
ttk.Combobox(ssd_lf, textvariable=mode_var, values=["Standard Combined Band", "Split Band (Footsteps vs Big Sounds)"], state="readonly").pack(fill="x", pady=(2,5))

legend_frame = tk.Frame(ssd_lf, bg="#f7fafc", bd=1, relief="solid")
legend_frame.pack(fill="x", pady=4, padx=2)
tk.Label(legend_frame, text="GREEN = Footsteps / low-frequency movement", font=("Arial", 8, "bold"), fg="#2f855a", bg="#f7fafc", anchor="w").pack(fill="x", padx=5, pady=2)
tk.Label(legend_frame, text="RED = Big sounds", font=("Arial", 8, "bold"), fg="#c53030", bg="#f7fafc", anchor="w").pack(fill="x", padx=5, pady=2)

persistence_val = tk.IntVar(value=75)
tk.Label(ssd_lf, text="Spike Hit Persistence Memory (Ghost Alert Trail Duration):").pack(anchor='w', pady=(5,0))
tk.Scale(ssd_lf, from_=0, to=95, orient="horizontal", variable=persistence_val).pack(fill="x")

# Spatial Sizing Frame
t_lf = tk.LabelFrame(scrollable_frame, text=" Spatial Positioning & Thickness Customization ", font=("Arial", 9, "bold"), padx=15, pady=5)
t_lf.pack(fill="x", padx=40, pady=5)

radius_val = tk.IntVar(value=165)
tk.Label(t_lf, text="Arc Distance from Crosshair (more space = less obstruction):", font=("Arial", 8, "bold")).pack(anchor="w")
tk.Scale(t_lf, from_=80, to=450, orient="horizontal", variable=radius_val).pack(fill="x", pady=(0,2))

tk.Label(t_lf, text="Green Arc Offset (Footsteps):", font=("Arial", 8, "bold")).pack(anchor="w")
tk.Scale(t_lf, from_=-50, to=50, orient="horizontal", variable=green_offset_val).pack(fill="x", pady=(0,2))

tk.Label(t_lf, text="Red Arc Offset (Big Sounds):", font=("Arial", 8, "bold")).pack(anchor="w")
tk.Scale(t_lf, from_=-50, to=50, orient="horizontal", variable=red_offset_val).pack(fill="x", pady=(0,2))

thickness_val = tk.IntVar(value=10)
tk.Label(t_lf, text="Red Arc Thickness (Big Sound Shape Width):", font=("Arial", 8, "bold")).pack(anchor="w")
tk.Scale(t_lf, from_=4, to=35, orient="horizontal", variable=thickness_val).pack(fill="x", pady=(0,2))

green_thickness_val = tk.IntVar(value=5)
tk.Label(t_lf, text="Green Arc Stroke Thickness (Footstep Ripple Line Max Width):", font=("Arial", 8, "bold")).pack(anchor="w")
tk.Scale(t_lf, from_=2, to=20, orient="horizontal", variable=green_thickness_val).pack(fill="x", pady=(0,2))

span_angle_val = tk.IntVar(value=90)
tk.Label(t_lf, text="Span Spread Angle Degrees (Horizontal Field Arc Width):", font=("Arial", 8, "bold")).pack(anchor="w")
tk.Scale(t_lf, from_=45, to=180, orient="horizontal", variable=span_angle_val).pack(fill="x", pady=(0,2))



gate_val = tk.DoubleVar(value=0.045)
tk.Label(t_lf, text="Audio Filtering Gate Threshold Sensitivity (Lower = Catches Soft Sounds):").pack(anchor='w')
tk.Scale(t_lf, from_=0.01, to=0.15, resolution=0.005, orient="horizontal", variable=gate_val).pack(fill="x")

# Modifiers
mod_frame = tk.Frame(scrollable_frame)
mod_frame.pack(fill="x", padx=40, pady=5)

tk.Label(mod_frame, text="Standard Arc Color:").pack(side="left")
color_var = tk.StringVar(value="Red (Default)")
color_box = ttk.Combobox(mod_frame, textvariable=color_var, values=list(COLOR_PRESETS.keys()), state="readonly", width=14)
color_box.pack(side="left", padx=(4, 15))

tk.Label(mod_frame, text="Presets:").pack(side="left")
profile_box = ttk.Combobox(mod_frame, values=list(GAME_PROFILES.keys()), state="readonly", width=18)
profile_box.pack(side="left", fill="x", expand=True, padx=(4,0))
profile_box.current(0)
profile_box.bind("<<ComboboxSelected>>", apply_preset)


settings_frame = tk.Frame(scrollable_frame)
settings_frame.pack(fill="x", padx=40, pady=(2,6))

tk.Button(settings_frame, text="Export Settings", command=save_settings).pack(side="left", padx=(0,5))
tk.Button(settings_frame, text="Import Settings", command=load_settings).pack(side="left")

# Deep Engine Attack/Decay Constants
attack_val = tk.IntVar(value=85)
decay_val = tk.IntVar(value=4)

# Execution Triggers
action_btn = tk.Button(scrollable_frame, text="LAUNCH TACTICAL COMPASS", font=("Arial", 11, "bold"), bg="#e12525", fg="white", padx=15, pady=4, command=launch_or_apply)
action_btn.pack(pady=(10, 2))

exit_btn = tk.Button(scrollable_frame, text="CLOSE VISUALIZER COMPLETELY", font=("Arial", 9, "bold"), bg="#4a5568", fg="white", padx=10, pady=4, command=clear_exit)
exit_btn.pack(pady=2)

# Required Environment Notifications
setup_lbl = tk.Label(scrollable_frame, text="⚙️ REQUIRED: Game video configuration must be set to 'BORDERLESS' or 'WINDOWED' mode.", font=("Arial", 8, "bold"), fg="#2b6cb0", wraplength=440)
setup_lbl.pack(pady=(4, 1))

warning_lbl = tk.Label(scrollable_frame, text="⚠️ WARNING: Interactive graphic hook layers carry anti-cheat verification risks. Use responsibly.", font=("Arial", 8, "bold"), fg="#d32f2f", wraplength=440)
warning_lbl.pack(pady=(1, 15))

root.protocol("WM_DELETE_WINDOW", clear_exit)
auto_load_settings()
root.mainloop()
