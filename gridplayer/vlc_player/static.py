from gridplayer.params import env

# Asked for a device before PulseAudio's output is up, VLC says it has it, and the output
# then opens on the default one and says that instead. Not seen on Windows.
VLC_OUTPUT_DROPS_DEVICES = env.IS_LINUX


class NotPausedError(Exception):
    """Exception risen when video didn't pause at the beginning"""
