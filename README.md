# UV Atlas Selector

A simple tool for creating UV coordinate atlases for plant textures in Arma Reforger.

![Python](https://img.shields.io/badge/Python-3.9+-blue)
![Platform](https://img.shields.io/badge/Platform-Windows-lightgrey)

## What it does

This tool lets you visually select regions on a texture atlas and outputs the UV coordinates in Arma Reforger's `DistributionAtlasUVs` format.

- Load texture atlas images (PNG, TGA, JPG, etc.)
- Click and drag to create rectangular selections
- Pixel snapping for precise selection boundaries
- Full selection management (select, resize, move, delete)
- Zoom (Ctrl + scroll) and pan (middle mouse) for detailed work
- Outputs coordinates ready to paste into your config:

```
DistributionAtlasUVs {
  0 0.25 0 1
  0.25 0.5 0 1
}
```

### UV Coordinate System

- Origin (0, 0) is bottom-left of texture
- (1, 1) is top-right
- Format: `startU endU startV endV`

## Download

Pre-built executables are available on the [Releases](../../releases) page.

## Building it yourself

Don't trust random executables? Fair enough. Here's how to build it yourself:

### Requirements

- Python 3.9+
- pip

### Steps

1. Clone or download this repository

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   pip install pyinstaller
   ```

3. Build the exe:
   ```bash
   pyinstaller --onefile --windowed --name "UV_Atlas_Selector" atlas_selector.py
   ```

   Or just run `build.bat`

4. Find your exe in the `dist/` folder

### Running from source

If you just want to run it without building an exe:

```bash
pip install -r requirements.txt
python atlas_selector.py
```

## Controls

| Action | Control |
|--------|---------|
| Create selection | Click and drag |
| Select existing | Click on selection |
| Move selection | Drag selected rectangle |
| Resize selection | Drag corner handles |
| Delete selection | Select + Delete/Backspace |
| Zoom | Ctrl + scroll wheel |
| Pan | Middle mouse drag |
| Copy output | Click "Copy to Clipboard" |

## Disclaimer

This project was built with [Claude Code](https://claude.com/claude-code), Anthropic's AI coding assistant.

## License

MIT
