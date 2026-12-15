"""
audio_diagnostic.py
-------------------
Run with:  python3 audio_diagnostic.py

Shows all available audio devices and their supported sample rates.
Useful for configuring voice_command_node.py correctly.
"""

import pyaudio

RATES_TO_TEST = [8000, 16000, 22050, 32000, 44100, 48000, 96000]


def main():
    pa = pyaudio.PyAudio()

    print("\n" + "="*60)
    print("AVAILABLE AUDIO DEVICES")
    print("="*60)

    input_devices = []

    for i in range(pa.get_device_count()):
        info = pa.get_device_info_by_index(i)
        if info['maxInputChannels'] > 0:
            input_devices.append((i, info))
            print(f"\n[{i}] {info['name']}")
            print(f"    Input channels:  {info['maxInputChannels']}")
            print(f"    Default rate:    {int(info['defaultSampleRate'])} Hz")

            supported = []
            for rate in RATES_TO_TEST:
                try:
                    ok = pa.is_format_supported(
                        rate,
                        input_device=i,
                        input_channels=1,
                        input_format=pyaudio.paInt16,
                    )
                    if ok:
                        supported.append(rate)
                except Exception:
                    pass
            print(f"    Supported rates: {supported}")

    pa.terminate()

    print("\n" + "="*60)
    if input_devices:
        best_idx, best_info = input_devices[0]
        print(f"SUGGESTION: use device_index={best_idx}")
        print(f"  sample_rate={int(best_info['defaultSampleRate'])}")
        print(f"\nUpdate the node's ROS parameters:")
        print(f"  parameters=[{{")
        print(f"      'device_index': {best_idx},")
        print(f"      'sample_rate':  {int(best_info['defaultSampleRate'])},")
        print(f"  }}]")
    print("="*60 + "\n")


if __name__ == '__main__':
    main()
