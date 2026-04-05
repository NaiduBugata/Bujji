#!/usr/bin/env python3
"""Test audio backend configuration."""
import sys
print("[START] Testing audio configuration...")
print(f"[PYTHON] {sys.executable}")

try:
    import pygame
    print("[PYGAME] Available: True")
    print(f"[PYGAME] Version: {pygame.version.ver}")
except ImportError:
    print("[PYGAME] Available: False")

try:
    import simpleaudio
    print("[SIMPLEAUDIO] Available: True")
except ImportError:
    print("[SIMPLEAUDIO] Available: False (Expected - using pygame.mixer instead)")

print("\n[IMPORT] Loading speech_service...")
import speech_service
print(f"[HAS_PYGAME]: {speech_service.HAS_PYGAME}")
print(f"[HAS_SIMPLEAUDIO]: {speech_service.HAS_SIMPLEAUDIO}")

if speech_service.HAS_PYGAME:
    print("\n[PYGAME MIXER] Configuration:")
    print(f"  - pygame.mixer initialized: {pygame.mixer.get_init()}")
    if not pygame.mixer.get_init():
        pygame.mixer.init()
        print(f"  - pygame.mixer initialized (manual): {pygame.mixer.get_init()}")
    print("[SUCCESS] Audio backend is ready")
else:
    print("[ERROR] pygame not available - system cannot play audio")
    sys.exit(1)
