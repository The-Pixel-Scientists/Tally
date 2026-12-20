# Linux graphics check (issue #12)

Tauri draws the interface with WebKitGTK on Linux, which has known
rendering faults with some NVIDIA drivers: a blank or white window, flicker,
or a web process spinning a CPU core. See Tauri's
[Linux graphics page](https://v2.tauri.app/develop/debug/linux-graphics/).
This check needs a real machine with an NVIDIA card; a virtual machine or a
cloud runner does not count, because they draw in software.

## Machines

Test each that you can reach, and note the driver version (`nvidia-smi`):

1. NVIDIA proprietary driver, Wayland session
2. NVIDIA proprietary driver, X11 session
3. NVIDIA card with the open `nouveau` driver
4. One machine with Intel or AMD graphics, as the control

Ubuntu 24.04 LTS and Fedora's current release cover most users.

## Steps

1. Build the AppImage from the shell's pull request, or take it from the
   CI artifacts once those exist: `cd src-tauri && cargo tauri build -b appimage`.
2. Start it from a terminal so the log shows.
3. Check the window draws, text is sharp, and the buttons respond.
4. Press "Run a 30 second job", then "Cancel it". The engine line should go
   to `restarting` and back to `ready` within a few seconds.
5. Resize the window quickly and drag it between screens.
6. Watch `top` for a `WebKitWebProcess` using a whole core while idle.
7. If anything fails, run again with each of these, one at a time, and note
   which cures it:
   - `WEBKIT_DISABLE_DMABUF_RENDERER=1`
   - `WEBKIT_DISABLE_COMPOSITING_MODE=1`
   - `__NV_DISABLE_EXPLICIT_SYNC=1` (Wayland only)

## Deciding

- All pass: keep Tauri; close #12.
- Fails, and one variable cures it on every NVIDIA machine: the shell sets
  that variable itself when it finds an NVIDIA driver, and we keep Tauri.
- Fails with no cure: open an issue to move to Electron, as the plan allows.

Record the results, with driver versions, on issue #12.
