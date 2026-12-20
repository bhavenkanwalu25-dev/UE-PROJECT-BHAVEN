"""BHAVEN TALLY CONTROL - runs on the main PC.

Starts the ATEM reader and the LAN server, opens the live board in your browser,
and shows a small window so you can see it is alive. Close the window to stop.
"""
import logging
import tkinter as tk
import webbrowser
from tkinter import messagebox

from config_manager import ConfigManager, setup_logging
from network_manager import TallyServer

log = logging.getLogger("control")
CHERRY, LAGOON, GUM, MIST, BLUSH, INK = "#F0213F", "#12C4D6", "#FF6FAE", "#EBFBFD", "#FFEAF3", "#5A6A8C"


def main():
    setup_logging("control")
    cfg = ConfigManager()
    server = TallyServer(cfg)
    server.start_atem()
    ok = server.start()
    port = cfg.get()["server"]["port"]
    local = f"http://127.0.0.1:{port}"

    root = tk.Tk()
    root.title("Bhaven Tally Control")
    root.geometry("470x360")
    root.resizable(False, False)
    root.configure(bg="white")

    stripe = tk.Canvas(root, height=10, bd=0, highlightthickness=0, bg="white")
    stripe.pack(fill="x")
    for i, col in enumerate((CHERRY, GUM, LAGOON)):
        stripe.create_rectangle(i * 160, 0, (i + 1) * 160 + 2, 10, fill=col, outline=col)
    tk.Label(root, text="BHAVEN OBS TALLY", font=("Bahnschrift", 22, "bold"), fg=CHERRY, bg="white").pack(pady=(14, 0))
    tk.Label(root, text="Keep this window open while the show is running.", fg=INK, bg="white").pack()

    box = tk.Frame(root, bg=MIST, padx=14, pady=10)
    box.pack(fill="x", padx=22, pady=14)
    lines = {k: tk.Label(box, anchor="w", justify="left", wraplength=400, fg=INK, bg=MIST, font=("Segoe UI", 10))
             for k in ("atem", "server", "obs")}
    for lab in lines.values():
        lab.pack(fill="x", pady=2)

    def refresh():
        s = server.status()
        a, sv = s["atem"], s["server"]
        source = s.get("source", "atem")
        tag = " (SIMULATOR, pretend data)" if source == "simulator" else ""
        label = "vMix" if source == "vmix" else "ATEM"
        lines["atem"].config(text=(label + ": connected. Program " + a["program_label"] + ", Preview " + a["preview_label"] + tag)
                             if a["online"] else label + ": not connected. " + (a["error"] or ""))
        lines["server"].config(text=(f"Server: open. Observers connect to {sv['ip']} port {sv['port']}"
                                     if sv["running"] else "Server: closed. " + sv["error"]))
        lines["obs"].config(text=f"Observers: {s['connected_count']} of 6 tuned in")
        root.after(1000, refresh)

    def open_board():
        webbrowser.open(local)

    def open_settings():
        webbrowser.open(local + "/settings")

    def quit_app():
        if messagebox.askyesno("Close controller?", "Closing this stops tallies on all six observer PCs. Close anyway?"):
            server.shutdown()
            root.destroy()

    def button(text, cmd, bg, fg="white"):
        b = tk.Button(root, text=text, command=cmd, bg=bg, fg=fg, relief="flat", bd=0, padx=18, pady=7,
                      font=("Bahnschrift", 12, "bold"), activebackground=bg, cursor="hand2")
        b.pack(pady=3, fill="x", padx=60)

    button("Open the live board", open_board, CHERRY)
    button("Wire it up (settings)", open_settings, LAGOON)
    button("Close controller", quit_app, BLUSH, GUM)
    root.protocol("WM_DELETE_WINDOW", quit_app)
    refresh()
    if ok:
        root.after(900, open_board)
    root.mainloop()


if __name__ == "__main__":
    main()
