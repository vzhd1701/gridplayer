# Surviving a GPU reset: what was found

Tried 2026-12-20 on Windows, from the MPV plan's 10.8. What a reset of the graphics driver does to each output, why,
what the setting "Reload videos after a graphics driver crash" does about it, and what was left on purpose.

## How often

At a guess:

- A GPU reset: Windows restarts the driver when something hangs the GPU for 2 s, nearly always a game or another
  GPU-heavy app. On a healthy PC none or one or two a year; more with overclocks, failing cards, buggy laptop drivers.
- A driver update while the app runs: ones you install yourself, you close apps first. Windows Update sometimes puts in
  a display driver quietly, perhaps once or twice a year.
- Not a cause: sleep, plugging monitors, remote desktop. Windows keeps GPU memory across those.

## What a forced reset does

RTX 3060 + AMD iGPU, the screen on the AMD, 4 videos playing, one `dxcap -forcetdr` (it resets the AMD):

| Output | Videos on the NVIDIA | Whole app on the AMD |
|---|---|---|
| MPV Copy | Nothing seen | 3 of 4 videos stop; new ones never start; Reload All leaves every cell failed. Needs a restart |
| MPV Shared | The app closes (2 of 2) | The app freezes |
| MPV Direct | Open videos blank for good, sound and time go on; new ones fine; Reload All fixes it | The same |
| VLC Hardware | Open videos black; new ones fine; Reload All fixes it | The same, and their time stops too |

- **Shared on the NVIDIA:** an access violation in NVIDIA's Direct3D driver (`nvwgf2umx.dll`), on a thread its OpenGL
  driver (`nvoglv64.dll`) made itself, presenting to a screen another GPU drives. Nothing of ours on that thread: the
  app can't catch it. Gaming laptops draw the same way (the iGPU drives the screen).
- **Copy and Shared on the AMD:** `mpv_render_context_update` faults in AMD's OpenGL driver (ctypes makes it an
  `OSError`), the render thread then hangs freeing it, and new render contexts are refused.
- **Direct:** mpv's d3d11 output never makes a new device. It logs "Couldn't get swapchain image" and `0x887a0005`
  (device removed) for every frame, about 1,700 lines in 30 s.
- **VLC Hardware:** VLC 3's Direct3D 11 output doesn't make a new device either.
- A real reset can be milder than a forced one. A user's AMD reset (2026-12) left the app playing, output unknown.
- Not tried: Linux (Mesa should replace a lost context by itself), macOS.
- Neither mpv nor VLC recovers by itself either; browsers do.

## The setting

"Reload videos after a graphics driver crash": Experimental, Windows only, off by default, shown only with Direct or
VLC Hardware (`player/managers/gpu_reset.py`, `utils/system/win32_gpu_reset.py`).

- A small Direct3D 11 device on each GPU in use, and one thread asleep on their device-removed events
  (`ID3D11Device4::RegisterDeviceRemovedEvent`): nothing polls. The event fires with mpv's first device error.
- 5 s after one, Reload All. 15 s later, once more if cells fail that didn't before the reset.
- The devices are made again after the reload. If no GPU can be watched yet (the driver still coming back), it tries
  again every 5 s for a minute.
- Nothing runs while it's off.
- Forced resets with it on: Direct and VLC Hardware came back, with the videos on the NVIDIA and with the whole app on
  the AMD. VLC on the AMD took about 25 s, as long as Reload All by hand: its players are slow to let go.

Which GPUs are watched: the one the app draws on (DXGI's first adapter) and those that drive a screen. Watching every
GPU would keep a laptop's sleeping discrete GPU awake.

- **DXGI says every screen is on the app's GPU.** On a machine with two GPUs, `EnumOutputs` lists all the screens under
  the GPU the app prefers (Windows' per-app GPU preference), not under the one wired to them. What really drives a
  screen is in `QueryDisplayConfig`: the adapter LUID of each active path.

## Left on purpose

- **Copy and Shared on the AMD.** It would take GL contexts made with reset notification
  (`WGL_ARB_create_context_robustness`), `glGetGraphicsResetStatus` asked every round, and a new render thread on a
  reset; and first finding why new render contexts were refused even after Reload All. A few hundred lines, run only on
  a real reset, for something most users see about once a year. Direct, Windows' default, is covered by the setting.
- **Shared on the NVIDIA.** The crash is in NVIDIA's own driver thread, where the app can't catch it.
- **Off by default.** Nothing should run for users who don't need it. It can be turned on by default later, if it
  proves itself.

## How to test

`dxcap -forcetdr` (Windows' optional Graphics Tools) forces a reset of the GPU driving the screen.

- It needs an administrator, blanks the screens for a second and kills any game running.
- Keep the player window on top: after the reset another window can come over it and look like a frozen picture.
- A forced reset logs no "display driver recovered" event (4101).
- To run the app on the iGPU of a machine that prefers the NVIDIA for `python.exe`, use a copy of `python.exe` with no
  GPU preference.
- Judge the picture a while after the reload: right after it, mpv's new windows haven't drawn yet. Give Direct 20 s
  from the reset and VLC 30 s.
