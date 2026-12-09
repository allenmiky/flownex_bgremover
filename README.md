<p align="center">
  <img src="packaging/flownex.png" width="110" alt="Flownex icon">
</p>

<h1 align="center">Flownex Background Remover</h1>

<p align="center">
  Free, open-source, fully offline background remover for Windows and Linux.<br>
  Drag &amp; drop photos, remove the background, save a transparent PNG.<br>
  No watermark. No sign-up. No limits.
</p>

---

## Features

- **Offline** — after the one-time model download, nothing leaves your computer.
- **Batch** — drop many photos or a whole folder at once.
- **Fast and high-quality modes** — `u2netp` for speed, `u2net` for quality, `birefnet-general-lite` for the best hair edges (slow on CPU).
- **Before/after preview** with a transparency checkerboard.
- **PNG or WebP** output, with optional edge cleanup or alpha matting.
- **Free forever** — MIT licence, no watermark, no image limits.

---

## Download

Get the latest version from the [Releases page](https://github.com/YOURNAME/flownex-bgremover/releases).

| Platform | File | Notes |
|---|---|---|
| Windows 10/11 (64-bit) | `Flownex-vX.Y.Z-windows-x64.zip` | Extract, then run `Flownex.exe` |
| Linux (64-bit) | `Flownex-vX.Y.Z-x86_64.AppImage` | `chmod +x` once, then double-click |

### Windows

1. Download the `.zip` and **extract it** (right-click → Extract All). Do not run it from inside the zip.
2. Open the `Flownex` folder and double-click **`Flownex.exe`**.
3. Windows SmartScreen may warn because the app is new and unsigned:
   click **More info → Run anyway**.

> Why a zip and not a single `.exe`? A single-file build of ~500 MB unpacks itself
> on every launch, which takes 30–60 s on older CPUs. The folder version starts fast.

### Linux (AppImage)

```bash
chmod +x Flownex-*.AppImage   # once
./Flownex-*.AppImage          # or double-click it in your file manager
```

**FUSE note (Ubuntu 22.04+/newer distros):** AppImages need `libfuse2`.

```bash
# Debian/Ubuntu
sudo apt install libfuse2
# Fedora
sudo dnf install fuse-libs
# Arch / CachyOS
sudo pacman -S fuse2
```

If you cannot (or do not want to) install FUSE, run it without FUSE:

```bash
./Flownex-*.AppImage --appimage-extract-and-run
```

**Wayland (KDE Plasma, GNOME):** the AppImage ships both the Wayland and X11
(xcb) Qt plugins, so it works on both. If the window fails to appear on Wayland,
force XWayland:

```bash
QT_QPA_PLATFORM=xcb ./Flownex-*.AppImage
```

If X11 is missing a library, install `libxcb-cursor0` (Debian/Ubuntu) or
`xcb-util-cursor` (Arch).

---

## First run and offline use

On the first removal, Flownex downloads **one model** (~5 MB for `u2netp`) into:

- Linux: `~/.rembg/models/<model>/`
- Windows: `C:\Users\<you>\.rembg\models\<model>\`

After that the app works with no internet. To prepare a fully offline machine,
copy the `models` folder to the same place on the other computer, or download it
manually:

```bash
mkdir -p ~/.rembg/models/u2net
curl -L -o ~/.rembg/models/u2net/u2net.onnx \
  https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx
```

Model files (official rembg release assets). The app uses friendly names; the
technical name only appears if you turn it on in **Settings**:

| Name in the app | Model | Size | Use |
|---|---|---|---|
| **Quick** | `u2netp` | 4.6 MB | fastest, default |
| **Detailed** | `u2net` | 176 MB | better edges |
| **People** | `u2net_human_seg` | 176 MB | people and portraits |
| **Hair & fur** | `birefnet-general-lite` | 214 MB | difficult hair/fur, slow on CPU |

Only the model you pick is downloaded, and the app asks before the first
download. The 928 MB `birefnet-general` is not offered on purpose: on a 2-core
CPU it takes minutes per photo.

---

## How to use

1. Drag photos (or a folder) onto the window.
2. Pick a model with the dropdown — **Quick** is the default, **Hair & fur** is
   the best for difficult hair. Press the **i** button next to it for that
   model's speed, download size and technical name.
3. **Edge refinement** is a row of buttons: *Normal* is right for almost
   everything, *Crisp edges* also removes small mask specks, *Soft hair (slow)*
   is the gentlest on hair. Background colour is always cleaned off soft edges,
   so blue/green fringes around hair are removed automatically.
4. Choose the output folder and PNG/WebP.
5. The first time you use a model, a window shows what it does, its download
   size and **Download / Cancel** buttons. **Settings** (gear, top right) can
   show the technical model names, switch to a square-corner look, delete
   downloaded models, and open the model folder. It remembers your choices.
6. Click **Remove background**. A batch can be stopped with **Cancel** (it
   finishes the current image first); failures are listed at the end.
7. Results are saved as `<name>_nobg.png`. The preview is one image with a
   draggable line: left of the line is the original, right of it is the cutout
   on a checkerboard. Drag the line (or use the arrow keys) to compare, and
   double-click to put it back in the middle.
   **Open output folder** takes you straight to the files.

---

## Speed on a slow CPU (measured)

Tested on an Intel **i5-2450M** (2 cores / 4 threads, 2011, AVX but **no AVX2**),
Linux, CPU-only:

| Model | Time per image |
|---|---|
| `u2netp` | ~1.5 s (+1.8 s edge clean-up = ~3 s) |
| `u2net` | ~2.3 s (+1.8 s = ~4 s) |
| `u2net` + alpha matting | ~5.8 s |
| `birefnet-general-lite` | 30–50 s |

Edge clean-up (`decontaminate`) runs on every photo and is what removes the
background colour left behind on soft edges. Measured on the hair portrait:
`u2net` alone kept a big blue patch of sky inside the strands, `u2net` +
clean-up reduced it a lot. It costs ~1–2 s per image.

Hair test (AI portrait with spiky hair, 1254×1254): `u2net`, even with
`post_process_mask` or alpha matting, left a blue halo on the strands, while
`birefnet-general-lite` removed it and kept the fine strands. So for the
hardest hair use **Best hair (slow)** — worth it for one portrait, not for a
45-photo batch.

Limitation: `u2net` builds its mask at 320×320 pixels, so hair thinner than
that cannot be recovered by any post-processing. Only a bigger model
(`birefnet-general-lite` at 1024) helps there.

---

## Development

```bash
python3.13 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt      # rembg[cpu]
python remove_bg.py photo.jpg        # stage 1: one image
python compare_models.py photos/ --models u2netp u2net   # stage 2
python bench_quality.py photos/      # compare edge-refinement options
pip install -r requirements-build.txt
python app.py                        # stage 3: GUI
```

`compare_models.py` writes `output/<model>/…png`, one side-by-side sheet per
image in `output/compare/`, and timings in `output/timings.csv`.

### Build a release locally

Windows (run on Windows):

```bat
pyinstaller --noconfirm --clean Flownex.spec
```

The app is in `dist\Flownex\`.

Linux AppImage:

```bash
sudo pacman -S squashfs-tools   # once (fuse2 optional)
bash packaging/build_appimage.sh
```

### How the AppImage is made

1. PyInstaller builds `dist/Flownex/` (Python + Qt + rembg bundled).
2. `packaging/build_appimage.sh` copies it into `AppDir/usr/bin/flownex/`,
   adds `AppRun`, `flownex.desktop` and the icon.
3. `appimagetool` packs `AppDir` into a single `.AppImage`.

```
AppDir/
├── AppRun                    # starts usr/bin/flownex/Flownex
├── flownex.desktop
├── flownex.png
└── usr/
    ├── bin/flownex/          # PyInstaller output
    └── share/
        ├── applications/flownex.desktop
        └── icons/hicolor/256x256/apps/flownex.png
```

The CI job builds on **ubuntu-22.04** on purpose: an AppImage can only use the
glibc of the machine that built it (or older). Ubuntu 22.04 has glibc 2.35, so
one binary runs on Ubuntu 22.04+, Debian 12+, Fedora 36+, Arch and CachyOS.
Building on a newer runner would silently break older distros.

Test the AppImage on your own machine before releasing:

```bash
chmod +x Flownex-*.AppImage
./Flownex-*.AppImage                       # normal start
QT_QPA_PLATFORM=xcb ./Flownex-*.AppImage   # Wayland fallback
./Flownex-*.AppImage --appimage-extract-and-run   # no FUSE installed
```

---

## Releasing

The workflow `.github/workflows/release.yml` is **manual only** — it does not run
on push or on tags. Open **Actions → Release → Run workflow**, type the version
(`0.1.0`) and optionally tick *pre-release*. That one run builds the Windows
installer and the Linux AppImage, then publishes the GitHub Release with the files
attached. No extra step.

No Windows machine is needed — the Windows build runs on `windows-latest`.

---

## Bundling models or downloading them?

**Default: download on first use.** Reasons:

- `u2netp` is 4.6 MB, trivial compared to the app.
- `u2net` + `u2net_human_seg` + `birefnet-general-lite` would add **~560 MB** to
  every download — terrible for users on slow or metered connections.
- Keeping weights out of the app also keeps their licences separate.

If you want a fully offline installer later, publish a separate
`flownex-models.zip` release asset and tell users to unpack it into `~/.rembg/`.
That keeps the AppImage at roughly **200–300 MB** instead of >1.5 GB.

---

## Old CPUs and other warnings

- **AVX is required.** onnxruntime's official x86-64 wheels need AVX. Your
  i5-2450M (Sandy Bridge, 2011) has it, so it works. CPUs older than ~2011
  (Core 2 Duo, early Atom) will crash with `Illegal instruction`.
- **AVX2 is not required** — the default CPU weights are fp32 and run fine
  without it. Avoid fp16 model variants: this CPU also lacks F16C.
- `birefnet-general-lite` ("Best hair") is slow on 2–4 threads: ~30–50 s per photo.
- First launch is slower: Python compiles bytecode and onnxruntime initialises.
- Windows Defender may scan a 500 MB unsigned `.exe` on first run; this is normal.
- AppImage needs `libfuse2` (or `--appimage-extract-and-run`) on newer distros.

---

## Licences

- **Flownex code:** MIT — see [LICENSE](LICENSE).
- **rembg:** MIT (used as a library, not modified).
- **Models:** check each model's own licence before redistributing it.

| Model | Upstream | Licence |
|---|---|---|
| `u2net`, `u2netp` | [U²-Net](https://github.com/xuebinqin/U-2-Net) | Apache-2.0 |
| `u2net_human_seg` | rembg release weights | verify upstream before bundling |
| `birefnet-general-lite` | [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) | MIT |
| `isnet-*` (not shipped) | [DIS](https://github.com/xuebinqin/DIS) | verify before use |

The model files are **downloaded at runtime**, not included in this repository,
so the MIT licence here covers the app code only.

---

## اردو میں مختصر ہدایات

**فلوینکس بیک گراؤنڈ ریموور** ایک مفت اور مکمل طور پر آف لائن ایپ ہے جو تصویر
کا بیک گراؤنڈ ہٹا کر شفاف PNG بناتی ہے۔ کوئی واٹر مارک نہیں، کوئی حد نہیں۔

**ونڈوز:** ریلیز صفحے سے `windows-x64.zip` ڈاؤن لوڈ کریں، ایکسٹریکٹ کریں اور
`Flownex.exe` چلائیں۔ اگر SmartScreen انتباہ دے تو **More info → Run anyway**
پر کلک کریں۔

**لینکس:** `.AppImage` فائل ڈاؤن لوڈ کر کے ایک بار `chmod +x` چلائیں، پھر
ڈبل کلک کریں۔ اگر FUSE نہ ہو تو:

```bash
./Flownex-*.AppImage --appimage-extract-and-run
```

**پہلی بار:** ایپ ایک چھوٹا ماڈل (تقریباً 5 MB) ڈاؤن لوڈ کرتی ہے، اس کے بعد
انٹرنیٹ کی ضرورت نہیں۔ تصاویر ایپ پر ڈریگ اینڈ ڈراپ کریں، ماڈل منتخب کریں
اور **Remove background** دبائیں۔ نتیجہ `<نام>_nobg.png` کے نام سے محفوظ ہوتا ہے۔

---

## Credits

Built on [rembg](https://github.com/danielgatis/rembg) by Daniel Gatis, with
models from the U²-Net and BiRefNet projects. Thanks to everyone who keeps
these open-source tools free.
