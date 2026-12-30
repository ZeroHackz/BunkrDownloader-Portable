# Bunkr Downloader Portable GUI

This project is a fork of the original [BunkrDownloader by Lysagxra](https://github.com/Lysagxra/BunkrDownloader). Huge thanks to her for creating and maintaining the powerful core of this application!

This version focuses on providing an user-friendly **Graphical User Interface (GUI)** and includes other features to make downloading as simple as possible. It was originally built for Windows, and now also runs — CLI and GUI — on **Linux** (see the [Linux section](#-linux-usage) below).

### Screenshots
*Download tab: paste a URL or load a batch file, watch live progress in the log.*

![Download tab](screenshots/screenshot-download-tab.png)

*Settings tab: save folder, concurrent downloads, retries, filters, and advanced toggles.*

![Settings tab](screenshots/screenshot-settings-tab.png)

## ✨ Features

This fork keeps the original downloader core and adds a desktop GUI plus portable builds for Windows and Linux.

- Include and exclude filename filters
- Parallel album downloads with resume support
- Paste, browse, and open folder buttons in the GUI
- Settings for save folder, connections, retries, rate limit, and more
- Detailed CLI window with Rich progress bars

## 💻 How to Use

1. Grab the latest `BunkrDownloaderPortableGUI.exe` from [Releases](https://github.com/ZeroHackz/BunkrDownloader-Portable/releases).
2. Run it.
3. Pick a mode:
   - **Single URL**: paste a link and click **Download**.
   - **Batch from file**: choose a `.txt` file with one URL per line, then click **Download**.

On Windows you can also use the `.msi` installer.

## 🛠️ Development

### Windows

```bat
git clone https://github.com/ZeroHackz/BunkrDownloader-Portable.git
cd BunkrDownloader-Portable
setup_launcher.bat
build.bat
```

The exe will be in `dist\BunkrDownloaderPortableGUI.exe`.

### Linux

Requires Python 3.10+ and Tk. Install your distro's Tk package if needed.

```bash
./setup_launcher.sh
./launch_gui.sh
./launch_cli.sh <url>
```

To build the portable AppImage:

```bash
./build.sh

./dist/BunkrDownloader-x86_64.AppImage
./dist/BunkrDownloader-x86_64.AppImage --cli <url>
```

The AppImage includes both the GUI and CLI.

## CLI Usage

The original CLI is still available. See the [upstream README](https://github.com/Lysagxra/BunkrDownloader/blob/main/README.md) for usage and flags.

## Logging

Errors and URLs that fail are written to `session.log`. Check it first when a download does not work.

## ⚖️ Disclaimer

See [DISCLAIMER.md](DISCLAIMER.md) for the standalone version.

- **No Affiliation**: This is an independent fork of BunkrDownloader by
  Lysagxra. It is not affiliated with or endorsed by Bunkr or its operators.
- **Intended Use**: This tool is for personal, lawful use. Only download
  content you have permission to access and save.
- **Content Responsibility**: The author does not host or distribute any
  third-party media. You are responsible for the content you download and how
  you use it.
- **Use at Your Own Risk**: Software is provided "as is", without warranty of
  any kind. You are responsible for following your local laws and the terms of
  service of any site you use.
