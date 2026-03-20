# LensSense 🔍

A blazingly fast, native macOS desktop application that brings **Screen OCR** and **Instant Translation** to any application, game, or video you are running.

Simply press a global hotkey, select any text on your screen, and get an instant translation right in an interactive floating overlay!

## ✨ Features
* **Native & Fast:** Built natively for macOS using `Quartz` and `AppKit` for a seamless experience.
* **Global Hotkey & Menu Bar:** Summon the tool from anywhere with a configurable global hotkey (default: `Option + Space`) or from the macOS Menu Bar.
* **On-Device OCR:** Uses Apple's Vision framework (`VNRecognizeTextRequest`) to perform blazing-fast, private, and offline Optical Character Recognition.
* **Instant Translation:** Seamlessly translates the recognized text using the DeepL API directly in an elegant, interactive overlay.
* **True Fullscreen Support:** Works flawlessly over native full-screen applications, including Keynote presentations, YouTube videos, and macOS games, thanks to advanced `NSWindowCollectionBehavior`.
* **Multi-Monitor Aware:** Smartly detects the active monitor based on your cursor location.
* **Built-in Word Counter:** Keeps track of your translated words (Month-to-Date & All-Time) directly in the menu bar.

## 🚀 Installation & Setup

### Prerequisites
* macOS 13.0 or higher
* Python 3.10+
* A deepL API key (Free or Pro)

### 1. Clone the repository
```bash
git clone https://github.com/zaklev99/LensSense.git
cd LensSense
```

### 2. Setup the Virtual Environment
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Add your DeepL API Key
LensSense uses a local `config.json` to store your settings.
Open the `config.json` file in the root directory and securely add your DeepL API key:
```json
{
    "deepl_api_key": "YOUR_DEEPL_API_KEY_HERE",
    "hotkey_capture": {
        "keycode": 49,
        "modifiers": 2048
    }
}
```

### 4. Build the Standalone macOS App
To compile LensSense into a native, standalone `.app` bundle, use `py2app`:

```bash
python setup.py py2app
```

Once the build finishes, your executable will be located at `dist/LensSense.app`.

### 5. Permissions (Crucial Step!)
Because LensSense needs to capture your screen and listen to global hotkeys, you **must** grant it system permissions on its first launch:
1. Double-click `dist/LensSense.app` to launch it.
2. The app will prompt you for permissions. Check **System Settings → Privacy & Security**.
3. Enable `LensSense.app` under both **Screen Recording** and **Accessibility**.
4. Restart the application. 

You're done! 🎯

## 🛠 Tech Stack
* **Python** (Core logic)
* **PyObjC** (macOS Native APIs)
* **Vision Framework** (OCR)
* **CoreGraphics / Quartz** (Screen Capture & Window Management)
* **DeepL API** (Translation)

## 📝 License
This project is open-source and available under the terms of the [MIT License](LICENSE).
