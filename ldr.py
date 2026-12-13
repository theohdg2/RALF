"""Conversion du signal LDR du Pico en pourcentage de luminosité."""


def brightness_percent(adc_value):
    """Convertit la lecture AnalogIn sur 16 bits en luminosité de 0 à 100 %."""
    raw_12bit = adc_value >> 4
    return (4095 - raw_12bit) * 100 / 4095
