# Krill and matching Dali foundation

This directory contains generic dependency qualification only. It contains no
Grand Prix Circuit bytes or borrowed game patches. The loader and compressor
sources are preserved in `third_party/krill-r194/loader-v194.zip`, SHA-256
`c273980bb81eb5b16e6163869cec147fc76e27bdba6d03e8a3438b8251aa00f1`.
The extracted 571 upstream files are checked byte-for-byte against that archive
before and after every build.

Krill r194 is the [author's public release](https://csdb.dk/release/?id=226124).
The two [author-published 2024 fixes](https://csdb.dk/release/?id=226124&show=goof)
for block caching and adjacent-track stepping are applied only to generated
work copies. The exact before/after strings are retained in every manifest.
The original upstream README contains the license and attribution requirement:
a release using this loader must credit Krill in its official release package.
Third-party decompressor and tool notices remain in their original source trees.

The compressor is the exact **Dali v0.3 bundled with Krill r194**, using the
bundled ZX0 decoder. Dali 0.3.5 output must not be substituted. The compiler
renames `main` in salvador.c in the same way as the upstream objcopy recipe;
no compressor source code is patched. PE insertion timestamps are disabled
for reproducible builds.

Build from the project root:

```powershell
python tools/build_loader.py
python tools/build_loader.py --out build/loader/low-profile --resident 0x040a
```

Addresses, zero page, fallback and under-I/O support are selectable arguments.
The default standalone profile uses resident $C000-$C3E0, installer
$1000-$2B8F, and zero page $E0-$F4 (21 bytes). The same 993-byte resident at
$040A occupies $040A-$07EA. This placement fits the game's original loader
workspace after its IRQ kernel, but **game integration still needs its own
validation**. Installer memory is disposable after successful installation.
The exact bounds and addresses of every exported API are in `manifest.json`.

The enabled features are raw file load, load and depack, memory decompression,
load relocation, end-address tracking, NTSC timing support and KERNAL fallback.
`--no-fallback` reduces the runtime footprint. `--under-io` enables loading
into RAM behind $D000-$DFFF and requires compatible IRQ banking. The bundled
ZX0 implementation explicitly rejects `MEM_DECOMP_TO_API`; a memory decode
must use the stream's original destination. Loading with relocation is a
separate API capability.

The original public API is in `third_party/krill-r194/upstream/loader/include/loader.inc`:

* `install`: KERNAL ROM must be visible. It clears I and may use KERNAL scratch.
  Returns C clear/A=0 for native success. Device selection comes from the
  ordinary KERNAL active-device state. Errors must be handled, including the
  documented fallback statuses if fallback is enabled.
* `loadraw` and `loadcompd`: X/Y point to a zero-terminated filename. With
  `LOAD_TO_API=1`, C clear uses the file's stored address. C set means an
  absolute raw destination or a relative packed destination offset in the
  respective exported zero-page address variables. Returns C/A status.
* `memdecomp`: X/Y point to the stream in RAM after its disk load-address word.
  The stream itself contains the original decompression destination.

The caller must preserve live game state in loader zero page and any reused
workspace. Preserve $01 and IRQ/NMI vectors appropriately. Native loading is
interruptible; KERNAL fallback has materially different constraints: KERNAL
routines can execute CLI, use CIA1 timer A and ordinary KERNAL scratch, and
delay IRQ handling. Uninterrupted digi playback during fallback is therefore
a separate qualification requirement. A stopped loader is not a background
task; the game owns the machine while it is idle.

Standalone proof uses synthetic data only:

```powershell
python src/loader/qualify_loader.py --out build/loader/native-pal8-01 --vice C:/C64/Tools/GTK3VICE-3.10-win64/bin/x64sc.exe
python src/loader/qualify_loader.py --out build/loader/native-ntsc9-01 --vice C:/C64/Tools/GTK3VICE-3.10-win64/bin/x64sc.exe --ntsc --device 9
```

Each case cold-boots BASIC, loads the fixture through ordinary DOS, installs
the candidate native 1541 driver, verifies 1024 raw bytes and 8192 streamed
Dali bytes, then verifies the same 8192 bytes using the integrated memory
decoder. Destination RAM is deliberately corrupted before each load. Device 9
has an attached passive device 8. The proof records tool/image hashes, verifies
the fixture D64 is unchanged, and closes only its own hidden VICE process.
These are emulator fixture results, not game acceptance, fallback qualification,
SD2IEC hardware qualification or physical PAL/NTSC/SID certification.
