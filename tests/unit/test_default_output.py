"""Finding the Mac's default output in PortAudio's device list."""

import pytest

from noisy_studio.listener.default_output import output_device_index

DEVICES = [
    {"index": 0, "name": "PD193Q E", "max_output_channels": 2},
    {"index": 6, "name": "Jabra Link 380", "max_output_channels": 0},  # its microphone half
    {"index": 7, "name": "Jabra Link 380", "max_output_channels": 2},
    {"index": 11, "name": "Microsoft Teams Audio", "max_output_channels": 2},
]


@pytest.mark.parametrize(("name", "index"), [
    ("Jabra Link 380", 7),
    ("Microsoft Teams Audio", 11),
    ("AirPods Pro", None),  # connected after PortAudio listed the devices
])
def test_the_default_output_is_found_by_name_among_output_devices(name, index):
    assert output_device_index(name, DEVICES) == index
