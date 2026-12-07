#!/usr/bin/env python3
"""RetroFlag GPi Case 2W safe shutdown (power switch on GPIO 26)."""
import os
import time

import RPi.GPIO as GPIO

POWER_PIN = 26
POWEREN_PIN = 27


def init() -> None:
    GPIO.setmode(GPIO.BCM)
    GPIO.setup(POWER_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)
    GPIO.setup(POWEREN_PIN, GPIO.OUT)
    GPIO.output(POWEREN_PIN, GPIO.HIGH)
    GPIO.setwarnings(False)


def main() -> None:
    init()
    while True:
        GPIO.wait_for_edge(POWER_PIN, GPIO.FALLING)
        os.system("shutdown -h now")
        time.sleep(1)


if __name__ == "__main__":
    main()