from setuptools import find_packages, setup

package_name = 'voice_command_interpreter'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/launch', ['launch/voice_interpreter.launch.py']), # Aggiungi questo per il launch file
        ('share/' + package_name + '/resource', ['setup.py']),
        
    ],
    install_requires=['setuptools', 'openai-whisper', 'pyaudio', 'numpy', 'scipy'], # Aggiungi queste dipendenze
    zip_safe=True,
    maintainer='your_name',
    maintainer_email='your_email@example.com',
    description='TODO: Package description',
    license='TODO: License declaration',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'nl_savepose_parser = voice_command_interpreter.nl_savepose_parser:main',
            'nl_voice_to_savepose = voice_command_interpreter.nl_voice_to_savepose:main',
            'nl_text_to_savepose_vosk = voice_command_interpreter.nl_text_to_savepose_vosk:main',   
        ],
    },
)