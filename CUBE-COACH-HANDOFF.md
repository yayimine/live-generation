# Rebuild Cube Coach on another device

1. Copy the project folder containing `Assets/` with its `.meta` files,
   `Packages/`, `ProjectSettings/`, and the `LocalCoach/` sources and examples.
   Git only transfers committed files. Keep local runs, labels, weights and
   adapters separate from source control.
2. Install Unity 6000.3.16f1 with build support for the target platform. Open
   `Assets/Scenes/CubeCoach.unity` and run it. The Unity Console prints the replay
   directory. Transfer this directory and `LocalCoach/data/` if you want to keep
   your prior Unity and Studio runs.
3. Install Python 3.12 and create a fresh virtual environment. Copy or reinstall
   Inkling’s GGUF weights, vision projector and the destination platform’s
   llama.cpp runtime using the [Inkling guide](LocalCoach/INKLING-JUDGE.md).
4. On macOS, keep **Cube Coach Studio.app** beside `LocalCoach/`, or build it
   with `.venv/bin/python build_studio.py` from `LocalCoach` with PyInstaller
   installed in that environment. On Windows, use Unity and PowerShell.
   See the [Windows guide](WINDOWS-TRAINING.md).

## Bundle Inkling into a macOS Unity player

Use a relocatable Apple Silicon standalone Python 3.12 installation, such as
one installed with `uv python install 3.12`. Pass the directory that contains
`bin/python3.12` and `lib/python3.12`, rather than a virtual environment.

From the game project root:

```sh
python3 LocalCoach/prepare_macos_bundle.py --python-home /path/to/standalone/python
```

In Unity Build Profiles select **macOS** and **Apple Silicon**, then build
normally. The build hook copies `LocalCoach/macos-runtime` into the player app
and signs it for local testing. The runtime includes its own Python, Inkling
weights, vision projector, and llama.cpp. The player starts the coach on launch.
Keep enough free disk space for the staged model and output app. Developer ID
signing and notarization are separate distribution steps.

For a desktop build with a separately launched coach, build without the staged
runtime and use a **Development Build** with Unity HTTP set to **Allowed in
Development Builds**. The coach listens only on `127.0.0.1:8765`.
