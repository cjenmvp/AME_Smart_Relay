import tkinter as tk
print("Tk imported")
try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
    print("Watchdog imported")
except ImportError as e:
    print(f"Watchdog import failed: {e}")

root = tk.Tk()
print("Root created")
root.mainloop()
print("Mainloop done")
