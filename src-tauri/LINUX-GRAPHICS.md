# Linux graphics check (issue #12)

Tauri draws the interface with WebKitGTK on Linux, which has known
rendering faults with some NVIDIA drivers: a blank or white window, flicker,
or a web process spinning a CPU core. See Tauri's
[Linux graphics page](https://v2.tauri.app/develop/debug/linux-graphics/).
This check needs a real machine with an NVIDIA card; a virtual machine or a
cloud runner does not count, because they draw in software.

## What the shell does already

When NVIDIA's own driver is loaded (`/proc/driver/nvidia/version` exists),
the shell sets `WEBKIT_DISABLE_DMABUF_RENDERER=1` before the window opens,
the cure most often reported. Setting that variable yourself, to anything,
overrides it: run once with `WEBKIT_DISABLE_DMABUF_RENDERER=0` to test
without the workaround.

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
3. Check the window draws the Tally interface: the Data, Analyse and
   Report list on the left, sharp text, and "Engine ready" at the bottom
   left. A white, black or empty window is a failure.
4. Click round the three workspaces and the Light and Dark buttons.
5. Resize the window quickly and drag it between screens.
6. Watch `top` for a `WebKitWebProcess` using a whole core while idle.
7. If anything fails, run again with each of these, one at a time, and note
   which cures it:
   - `WEBKIT_DISABLE_DMABUF_RENDERER=1`
   - `WEBKIT_DISABLE_COMPOSITING_MODE=1`
   - `__NV_DISABLE_EXPLICIT_SYNC=1` (Wayland only)

## Deciding

- All pass with `WEBKIT_DISABLE_DMABUF_RENDERER=0`: keep Tauri, remove
  the workaround, close #12.
- All pass only with the workaround: keep Tauri and the workaround, close #12.
- Fails, and another variable cures it on every NVIDIA machine: the shell
  sets that one too, and we keep Tauri.
- Fails with no cure: open an issue to move to Electron, as the plan allows.

Record the results, with driver versions, on issue #12.
