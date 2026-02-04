#!/bin/bash

echo ">>> Setting up Environment for macOS Build..."

# 1. Create Mac-specific requirements (exclude pywin32)
echo "watchdog" > requirements_mac.txt
echo "pyinstaller" >> requirements_mac.txt
# Add other dependencies if needed (e.g., requests, pillow if used later)

# 2. Install Dependencies
echo ">>> Installing Dependencies..."
pip install -r requirements_mac.txt

# 3. Clean previous builds
rm -rf build dist

# 4. Build with PyInstaller
# --windowed: Create .app bundle (no console)
# --noconfirm: Overwrite existing
# --clean: Clean cache
echo ">>> Building Application..."
pyinstaller --noconfirm --clean --windowed --name "AME_Smart_Relay" \
    --hidden-import "watchdog.observers" \
    --hidden-import "watchdog.events" \
    --hidden-import "tkinter" \
    --add-data "ame_utils.py:." \
    --add-data "config_relay.json:." \
    auto_encode_relay.py

echo ">>> Build Complete!"
echo "You can find the executable in the 'dist' folder: dist/AME_Smart_Relay.app"
