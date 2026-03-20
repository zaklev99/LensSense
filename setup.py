"""py2app setup for LensSense."""

from setuptools import setup

APP = ["app/main.py"]
DATA_FILES = []

OPTIONS = {
    "py2app": {
        "argv_emulation": False,
        "iconfile": "icon.icns",
        "plist": {
            "CFBundleName": "LensSense",
            "CFBundleDisplayName": "LensSense",
            "CFBundleIdentifier": "com.lenssense.app",
            "CFBundleVersion": "0.7.0",
            "CFBundleShortVersionString": "0.7",
            "LSMinimumSystemVersion": "13.0",
            "LSUIElement": True,
            "NSRequiresAquaSystemAppearance": False,
            "NSScreenCaptureUsageDescription": (
                "LensSense needs Screen Recording permission to capture "
                "your screen for OCR text recognition."
            ),
        },
        "packages": [
            "requests",
            "certifi",
            "charset_normalizer",
            "idna",
            "urllib3",
        ],
        "frameworks": [],
        "includes": [
            "objc",
            "AppKit",
            "Foundation",
            "Quartz",
            "Vision",
            "ApplicationServices",
            "PyObjCTools",
            "PyObjCTools.AppHelper",
        ],
    }
}

setup(
    name="LensSense",
    app=APP,
    data_files=DATA_FILES,
    options=OPTIONS,
    setup_requires=["py2app"],
)
