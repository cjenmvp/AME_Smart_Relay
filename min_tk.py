import tkinter as tk
print("Test Start")
root = tk.Tk()
root.title("TEST")
print("Before Mainloop")
# root.after(5000, root.destroy) # Auto close after 5s for test
root.mainloop()
print("After Mainloop")
