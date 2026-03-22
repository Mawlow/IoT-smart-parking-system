"""
PCA9685 16-Channel PWM Servo Driver for MicroPython.
Controls all servo motors via I2C, freeing up ESP32 GPIO pins.
Upload this file to the ESP32 alongside boot.py and main.py.
"""

import machine
import time
import ustruct


class PCA9685:
    _MODE1 = 0x00
    _PRESCALE = 0xFE
    _LED0_ON_L = 0x06

    def __init__(self, i2c, address=0x40):
        self.i2c = i2c
        self.address = address
        self._reset()

    def _reset(self):
        self._write(self._MODE1, 0x00)
        time.sleep_ms(5)

    def _write(self, reg, value):
        self.i2c.writeto_mem(self.address, reg, bytes([value]))

    def _read(self, reg):
        return self.i2c.readfrom_mem(self.address, reg, 1)[0]

    def set_frequency(self, freq):
        """Set PWM frequency in Hz (typically 50 for servos)."""
        prescale = int(25000000.0 / (4096 * freq) - 1 + 0.5)
        old_mode = self._read(self._MODE1)
        self._write(self._MODE1, (old_mode & 0x7F) | 0x10)  # sleep
        self._write(self._PRESCALE, prescale)
        self._write(self._MODE1, old_mode)
        time.sleep_ms(5)
        self._write(self._MODE1, old_mode | 0xA0)  # restart + auto-increment

    def set_pwm(self, channel, on, off):
        """Set PWM for a specific channel (0-15)."""
        reg = self._LED0_ON_L + 4 * channel
        data = ustruct.pack("<HH", on, off)
        self.i2c.writeto_mem(self.address, reg, data)

    def set_duty(self, channel, duty):
        """Set duty cycle (0-4095) for a channel."""
        self.set_pwm(channel, 0, duty)


class ServoController:
    """High-level servo control via PCA9685."""

    def __init__(self, i2c, address=0x40):
        self.pca = PCA9685(i2c, address)
        self.pca.set_frequency(50)

    def _angle_to_duty(self, angle):
        """Convert angle (0-180) to PCA9685 duty value."""
        pulse_min = 150   # ~0.5ms at 50Hz
        pulse_max = 600   # ~2.5ms at 50Hz
        return int(pulse_min + (angle / 180) * (pulse_max - pulse_min))

    def set_angle(self, channel, angle):
        """Set servo on a given channel to the specified angle (0-180)."""
        duty = self._angle_to_duty(angle)
        self.pca.set_duty(channel, duty)

    def open_barrier(self, channel):
        """Open a barrier (90 degrees)."""
        self.set_angle(channel, 90)

    def close_barrier(self, channel):
        """Close a barrier (0 degrees)."""
        self.set_angle(channel, 0)

    def ready_barrier(self, channel):
        """Partially open to indicate reserved (45 degrees)."""
        self.set_angle(channel, 45)
