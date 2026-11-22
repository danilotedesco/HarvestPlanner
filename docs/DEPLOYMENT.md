# Running and sharing the app — Sweet Potato Harvest Planner v0.17.0

The app runs on your own computer and needs no internet connection, no Earth Engine account and no keys. Nothing has
been published online. Do not host it online without the author's approval (see the last section).

## 1. Run it on a Mac

1. Install Python 3.11 or newer from https://www.python.org/downloads/macos/. v0.17.0 was tested with Python 3.13 on
   Linux; macOS and Python 3.11/3.12 were not tested.
2. Unzip `sweetpotato_progressive_harvest_v0.17.0.zip`. In Terminal, go to the folder:
   ```bash
   cd ~/Downloads/sweetpotato_progressive_harvest
   ```
3. Create a private Python environment and install the packages (once; needs internet):
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install --upgrade pip
   python -m pip install -r requirements-tested.txt      # the exact versions tested for v0.17.0
   ```
   (`requirements.txt` allows newer versions; use it if an exact version is not available for your Mac.)
4. Start the app:
   ```bash
   streamlit run app.py
   ```
   The browser opens at http://localhost:8501. Stop it with Ctrl+C in Terminal.
5. Next time: `cd` to the folder, `source .venv/bin/activate`, `streamlit run app.py`. No internet needed.

Optional check before a presentation: `python -m pytest -q` (about 4 minutes; all tests should pass).

## 2. Open it on an iPhone on the same network

The iPhone uses the app running on your Mac, through Safari.

1. Connect the Mac and the iPhone to the same private network. Your own Wi-Fi works. For a field visit, the most private
   option is to join the Mac to the iPhone's **Personal Hotspot**.
2. Start the app so that other devices on that network can reach it:
   ```bash
   streamlit run app.py --server.address 0.0.0.0 --server.port 8501
   ```
3. Find the Mac's address: System Settings › Wi-Fi › Details (IP address), or in Terminal `ipconfig getifaddr en0`.
4. On the iPhone, open Safari at `http://<that address>:8501`, for example `http://192.168.1.23:8501`.
5. If macOS asks whether Python may accept incoming connections, choose **Allow** (only while you need it).

**Security for this local sharing**
- There is **no login**: anyone on the same network who knows the address can open the app and see the 2018 research
  data in it.
- The connection is plain HTTP (not encrypted). Use it only on a network you trust: your own Wi-Fi or your Personal
  Hotspot, **never public or conference Wi-Fi**.
- Stop the app (Ctrl+C) when the demonstration ends.
- The app does not save your settings or any data; downloads (PDF, KML, ZIP) go wherever the browser saves them.

**On the iPhone**
- The sidebar starts closed; open it with the arrow at the top left. The red **Next** button goes from page to page.
- Tap a map for details. Wide tables scroll sideways.
- **Download PDF** opens the report in Safari's PDF viewer. Use the Share button to save it to Files or send it.

Phone support was checked in Chrome's phone emulation (375 × 812, 390 × 844 and 430 × 932), not on a physical iPhone.
Before showing it on a phone, please run this 5-minute check on your own iPhone:
1. Open the app.
2. Go through all 11 pages with Next.
3. Switch to Area 2.
4. Move the Vegetation image slider.
5. Download both PDFs.

## 3. Hosting it online (not done; needs your approval)

Hosting makes the app, and the research data inside it, reachable over the internet. Options, from least to most work:

| Option | How it works | Points to consider |
| --- | --- | --- |
| Streamlit Community Cloud | Deploys from a GitHub repository. An app from a private repository is private by default; viewers are invited by email and must sign in. Only one private app is allowed at a time. ([docs](https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app)) | Needs a GitHub repository with the data. Keep the repository and the app private. A public app is open to anyone. |
| Private network (for example a VPN such as Tailscale) | The app stays on your Mac; only devices you add to your private network can reach it. | Nothing is public, but the Mac must be on during the demonstration. |
| Your own server or cloud VM | Run the app behind a web server with HTTPS and a login (an identity provider or a password proxy). | The most control, and the most maintenance: updates, backups, access rules. |

Before any online hosting, decide:
- who may see the 2018 field data and coordinates;
- whether the data may leave your computer;
- whether your institution (for example UGA) must approve it.

The app needs no secrets; never add passwords or keys to the code or the repository.
