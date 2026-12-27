# livefetch

An animated fastfetch with a live hardware dashboard in the terminal: a spinning logo, CPU, GPU, memory, temperatures, fans, battery, storage, network and top processes.

![livefetch running in kitty](screenshot.png)

## Requirements

- Linux
- A truecolor terminal (developed on kitty), ideally full screen
- Python 3 and fastfetch
- Optional: `pciutils` for GPU names, `nvidia-smi` for NVIDIA readings

```bash
sudo pacman -S python fastfetch pciutils    # Arch
sudo dnf install python3 fastfetch pciutils # Fedora
sudo apt install python3 fastfetch pciutils # newer Debian and Ubuntu
```

## Install and run

```bash
install -Dm755 livefetch.py ~/.local/bin/livefetch
~/.local/bin/livefetch
```

Press `q` to quit.

## Limitations

- The animated logo is always the Arch logo.
- Developed for one Arch laptop with Intel and NVIDIA graphics. Other distros and hardware are untested.
- Fan speed and some sensors appear only if the kernel reports them.

Errors are logged to `~/.cache/livefetch.log`.
