# LensSense — macOS On-Screen OCR

Fast on-screen OCR with overlay selection for macOS. Capture your screen, recognize text, and translate — all from a global hotkey.

## Quick Start

### 1. Set up environment

```bash
cd /Users/levm/Documents/Pro/LensSense
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Run in development mode

```bash
python3 -m app.main
```

### 3. Build .app bundle

```bash
# Alias build (for development — fast, uses symlinks)
python3 setup.py py2app -A

# Full standalone build (for distribution)
python3 setup.py py2app
```

The `.app` will be in `dist/LensSense.app`.

### 4. Grant permissions

1. **Screen Recording**: System Settings → Privacy & Security → Screen Recording → Enable your terminal or LensSense.app
2. **Accessibility** (for global hotkey): System Settings → Privacy & Security → Accessibility → Enable your terminal or LensSense.app

### 5. Usage

- **🔍 Menu bar icon** → Click for menu options
- **Option + Space** → Capture screen and show OCR overlay
- **Click text blocks** → Select recognized text
- **Copy All** → Copy all recognized text to clipboard
- **Translate** → Translate selected text to Russian (requires API key)
- **ESC** → Close overlay

### 6. Translation setup (optional)

Edit `config.json` and add your Microsoft Translator API key:

```json
{
    "microsoft_translator_api_key": "YOUR_KEY_HERE",
    "microsoft_translator_region": "your-region"
}
```

## Troubleshooting

| Issue | Fix |
|-------|-----|
| Black/empty screenshot | Grant Screen Recording permission, restart app |
| Hotkey doesn't work | Grant Accessibility permission, restart app |
| Translate button disabled | Add Microsoft Translator API key to config.json |
| Permission prompt doesn't appear | Remove app from Privacy lists, re-add |

## Requirements

- macOS 13+
- Python 3.11+
