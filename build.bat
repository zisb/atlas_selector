@echo off
echo Building UV_Atlas_Selector.exe...
pyinstaller --onefile --windowed --name "UV_Atlas_Selector" atlas_selector.py
echo Cleaning up...
rmdir /s /q build
del UV_Atlas_Selector.spec
echo Done! Exe is in dist\UV_Atlas_Selector.exe
pause
